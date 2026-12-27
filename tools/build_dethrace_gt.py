"""Author the bundled Dethrace GT and export every runtime form.

Run from the repository root with:

    blender --background --python tools/build_dethrace_gt.py

The script writes the editable Blender source, a GLB for the Python model
viewer, a C header compiled into Test Drive, and a documentation render.
All vehicle coordinates use centimetre-like game units: X is left/right,
Y is up, and -Z is the nose.
"""
from collections import Counter
import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "assets" / "vehicles"
HEADER = ROOT / "src" / "DETHRACE" / "generated" / "dethrace_gt.h"
PREVIEW = ROOT / "docs" / "vehicles" / "dethrace_gt.png"

# Colour roles let the C renderer tint the player's bodywork without losing
# the dark trim, glass, tyres or lights.
COLOUR = 0
PAINT = 1
TAIL_LAMP = 2

MATERIALS = {
    "Paint": ("#ffb02c", PAINT, .34, .42),
    "Trim": ("#20283b", COLOUR, .12, .58),
    "Glass": ("#1b3b53", COLOUR, .45, .16),
    "Tyre": ("#111722", COLOUR, .02, .82),
    "Rim": ("#c7d3dd", COLOUR, .72, .3),
    "RimDark": ("#3e4d62", COLOUR, .35, .46),
    "Headlight": ("#fff1c9", COLOUR, .05, .24),
    "TailLight": ("#ef3b48", TAIL_LAMP, .12, .3),
    "Stripe": ("#f6ecd6", COLOUR, .15, .42),
    "Plate": ("#eef0e8", COLOUR, .08, .5),
    "Exhaust": ("#8491a0", COLOUR, .65, .34),
}

WHEEL_RADIUS = .32
WHEEL_HALF_WIDTH = .12
WHEEL_SEGMENTS = 8
HUB_X, HUB_Z = .82, 1.37


def rgb(hex_colour):
    text = hex_colour.lstrip("#")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def linear(channel):
    value = channel / 255
    return value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4


def to_blender(point):
    x, y, z = point
    return x, -z, y


class MeshBuilder:
    """Indexed triangles whose winding always faces the given outward hint."""

    def __init__(self):
        self.vertices = []
        self.faces = []
        self.materials = []
        self.lookup = {}
        self.mesh = None

    def vertex(self, point):
        key = tuple(round(value, 5) + 0.0 for value in point)
        if key not in self.lookup:
            self.lookup[key] = len(self.vertices)
            self.vertices.append(key)
        return self.lookup[key]

    def triangle(self, points, material, outward):
        a, b, c = (Vector(point) for point in points)
        normal = (b - a).cross(c - a)
        if normal.length < 1e-7:
            raise ValueError(f"Degenerate {material} triangle: {points}")
        if normal.dot(Vector(outward)) < 0:
            b, c = c, b
        self.faces.append(tuple(self.vertex(point) for point in (a, b, c)))
        self.materials.append(material)

    def fan(self, points, material, outward):
        for b, c in zip(points[1:], points[2:]):
            self.triangle((points[0], b, c), material, outward)

    def strip(self, first, second, material, outward):
        """Join two edge chains; outward may depend on the triangle centre."""
        i = j = 0
        while i + 1 < len(first) or j + 1 < len(second):
            advance_first = j + 1 == len(second) or (
                i + 1 < len(first)
                and math.dist(first[i + 1], second[j]) <= math.dist(first[i], second[j + 1]))
            if advance_first:
                points = (first[i], first[i + 1], second[j])
                i += 1
            else:
                points = (first[i], second[j + 1], second[j])
                j += 1
            hint = outward
            if callable(outward):
                hint = outward(sum((Vector(point) for point in points), Vector()) / 3)
            self.triangle(points, material, hint)

    def hexahedron(self, corners, material, skip=""):
        """Corners vary in x, then y, then z. Skip faces buried in the body."""
        centre = sum((Vector(corner) for corner in corners), Vector()) / 8
        for name, face in (
            ("-x", (0, 2, 6, 4)), ("+x", (1, 3, 7, 5)),
            ("-y", (0, 1, 5, 4)), ("+y", (2, 3, 7, 6)),
            ("-z", (0, 1, 3, 2)), ("+z", (4, 5, 7, 6)),
        ):
            if name not in skip.split():
                points = [corners[index] for index in face]
                middle = sum((Vector(point) for point in points), Vector()) / 4
                self.fan(points, material, middle - centre)

    def box(self, minimum, maximum, material, skip=""):
        self.hexahedron([
            tuple((minimum, maximum)[index >> axis & 1][axis] for axis in range(3))
            for index in range(8)
        ], material, skip)

    def require_closed(self):
        """Every edge must be shared by two faces with opposite winding."""
        edges = Counter(edge for a, b, c in self.faces for edge in ((a, b), (b, c), (c, a)))
        bad = [edge for edge, count in edges.items() if count != 1 or edges[edge[::-1]] != 1]
        if bad:
            details = [tuple(self.vertices[index] for index in edge) for edge in bad[:6]]
            raise SystemExit(f"Dethrace GT shell has {len(bad)} open or flipped edges: {details}")

    def mapped_faces(self):
        for face, key in zip(self.faces, self.materials):
            points = [self.vertices[i] for i in face]
            uv = panel_uv(key, points)
            yield face, key, uv

    def add_to_blender(self, name, parent=None, location=(0, 0, 0)):
        if self.mesh is None:
            # Wheels on the same side share one mesh, and so one GLB mesh.
            self.mesh = bpy.data.meshes.new(name)
            self.mesh.from_pydata([to_blender(point) for point in self.vertices], [], self.faces)
            layer = self.mesh.uv_layers.new(name="UVMap")
            used = []
            for polygon, (_, key, uv) in zip(self.mesh.polygons, self.mapped_faces()):
                slot = key + "_HD" if uv else key
                if slot not in used:
                    used.append(slot)
                    self.mesh.materials.append(BLENDER_MATERIALS[slot])
                polygon.material_index = used.index(slot)
                if uv:
                    for loop, (u, v) in zip(polygon.loop_indices, uv):
                        layer.data[loop].uv = (u, 1 - v)
                polygon.use_smooth = False
            self.mesh.update()
        obj = bpy.data.objects.new(name, self.mesh)
        VEHICLE_COLLECTION.objects.link(obj)
        obj.location = to_blender(location)
        obj["triangles"] = len(self.faces)
        if parent:
            obj.parent = parent
        return obj


def material(name, colour, metallic, roughness):
    mat = bpy.data.materials.new(name)
    sRGB = rgb(colour)
    linear_rgba = (*[linear(channel) for channel in sRGB], 1.0)
    mat.diffuse_color = linear_rgba
    # Exported as doubleSided: false; every face is wound outward.
    mat.use_backface_culling = True
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = linear_rgba
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    return mat


def mix(a, b, t):
    return tuple(p + (q - p) * t for p, q in zip(a, b))


def mirror(points, sign):
    return [(x * sign, y, z) for x, y, z in points]


# Shared body dimensions. The flanks are planar, so x depends only on height.
FLOOR, SILL, ARCH_TOP = .20, .30, .69
WELL_INNER = .50
# Rings from the floor to the bonnet/boot edge: height, corner x, corner |z|.
# Bands between them are lip, bumper, shadow gap and lamp panel.
FRONT_RINGS = [(FLOOR, .64, 2.14), (SILL, .67, 2.12), (.47, .67, 2.11), (.505, .65, 2.06), (.68, .61, 1.99)]
REAR_RINGS = [(FLOOR, .64, 2.05), (SILL, .68, 2.10), (.50, .68, 2.12), (.54, .66, 2.07), (.82, .62, 2.03)]
BAND_MATERIALS = ("Trim", "Paint", "Trim", "Paint")
BELT = [(.76, -1.61), (.80, -.62), (.83, 1.0), (.81, 1.61)]


def flank(y):
    return .92 - .1 * (y - SILL) if y > SILL else .92 - .2 * (SILL - y)


def arch_offset(y):
    """Distance along z from the hub to the wheel-arch edge at a height."""
    if y <= SILL:
        return .44 - .02 * (y - FLOOR) / (SILL - FLOOR)
    return .42 - .18 * (y - SILL) / (ARCH_TOP - SILL)


def cabin(y):
    return .66 - .26 * (y - .87)


def panel_uv(key, points):
    """Pack the original and additional sheets side by side without resampling."""
    uv = original_uv(key, points)
    if uv:
        return [(u * .5, v) for u, v in uv]
    return [(.5 + u * .5, v) for u, v in detail_uv(key, points)]


def original_uv(key, points):
    """Project in local car space. Atlas coordinates start at the top left."""
    xs, ys, zs = zip(*points)
    if key in ("Rim", "RimDark") or (key == "Tyre" and min(xs) == max(xs)):
        return [(.75 + .242 * z / WHEEL_RADIUS, .75 - .242 * y / WHEEL_RADIUS)
                for x, y, z in points]
    if key == "Paint":
        if all(abs(x) > .82 and abs(z) <= 1.13 for x, y, z in points):
            return [(.25 + .214 * z, .01 + .43 * (.83 - y) / .53) for x, y, z in points]
        if max(zs) <= -.62 and min(ys) >= .68 and max(map(abs, xs)) <= .66:
            return [(.75 + .368 * x, .01 + .48 * (-z - .62) / 1.37) for x, y, z in points]
        # Central bumper and grille bands. The raised light decals use their
        # own crops so the brake override can still light them independently.
        if min(xs) < -.6 and max(xs) > .6 and max(ys) <= .82:
            if max(zs) < -1.9:
                return [(.25 - .36 * x, .547 + .108 * (.68 - y) / .175 if y >= .505 else .679 + .06 * (.47 - y) / .17) for x, y, z in points]
            if min(zs) > 1.9:
                return [(.25 + .36 * x, .764 + .161 * (.82 - y) / .28 if y >= .54 else .931 + .063 * (.50 - y) / .20) for x, y, z in points]
    if key == "TailLight" and min(xs) < 0 < max(xs):
        return [(.095 + .24 * x, .819 if y == max(ys) else .85) for x, y, z in points]
    if key == "Plate":
        return [(.25 + .45 * x, .837 if y == max(ys) else .89) for x, y, z in points]
    if key in ("Headlight", "TailLight") and min(xs) * max(xs) > 0:
        front = key == "Headlight"
        left, right, top, bottom = (.044, .135, .581, .635) if front else (.034, .16, .813, .916)
        # Corner tips extend past the flat lamp face. Give the wrap its own
        # slice so clamping all three corners to the same U cannot smear it.
        if min(map(abs, xs)) > .5:
            return [(right - .035 if abs(x) == max(map(abs, xs)) else right,
                     top + (bottom - top) * (max(ys) - y) / (max(ys) - min(ys))) for x, y, z in points]
        return [(left + (right - left) * min(1, (abs(x) - (.30 if front else .27)) / .34),
                 top + (bottom - top) * (max(ys) - y) / (max(ys) - min(ys))) for x, y, z in points]
    return None


def detail_uv(key, points):
    """Project the remaining surfaces onto the second sheet in local space."""
    xs, ys, zs = zip(*points)
    if key == "Glass":
        side = min(xs) * max(xs) > 0
        return [(.25 + .295 * (z - .19) if side else .25 + .37 * x,
                 .505 + .485 * (1.25 - y) / (.38 if side or z < 0 else .36))
                for x, y, z in points]
    if key == "Stripe":
        # Reuse the weathered ivory swatch across all raised stripe segments.
        return [(.25 + .29 * x, .025 + .45 * (z + 2) / 4.04) for x, y, z in points]
    if key == "Paint":
        if min(ys) == 1.25:
            return [(.25 + .437 * x, .006 + .488 * (z + .05) / .65) for x, y, z in points]
        if min(zs) >= 1 and max(ys) <= .89 and min(xs) < 0 < max(xs):
            widths = {1: cabin(.89), 1.61: .65, 2.03: .62}
            return [(.75 + .243 * x / widths[z],
                     .006 + .488 * (z - 1) / 1.03) for x, y, z in points]
        if min(zs) >= 1.82 and min(ys) >= .96:
            # Hazard bands on the blade; steel end plates.
            if min(xs) < 0 < max(xs):
                return [(.75 + .34 * x, .665 + .10 * ((z - 1.84) / .23 if min(ys) == max(ys)
                         else (1.035 - y) / .05)) for x, y, z in points]
            return metal_uv(points, .78, .874)
        if max(ys) > 1.2:  # Narrow pillars over the side windows
            return [(.56 + .10 * z, .782 + .09 * (1.26 - y) / .4) for x, y, z in points]
        if min(ys) >= .75 and max(map(abs, zs)) <= 1.61 and min(map(abs, xs)) < .7:
            # Shoulder above the door, following the belt line.
            return [(.75 + .15 * z, .51 + .14 * (abs(x) - .64) / .24) for x, y, z in points]
        # Wrap gold armour around each arch and bumper corner.
        return [(.511 + .476 * (abs(z) - .62) / 1.52, .505 + .145 * (.89 - y) / .59)
                for x, y, z in points]
    if key == "Exhaust" or (key == "Trim" and min(ys) >= .82):
        return metal_uv(points, .78, .874)
    return metal_uv(points, .887, .992)


def metal_uv(points, top, bottom):
    """Use the broadest projection for small metal faces and dark trim."""
    a, b, c = map(Vector, points)
    normal = (b - a).cross(c - a)
    axis = max(range(3), key=lambda i: abs(normal[i]))
    u, v = ((2, 1), (0, 2), (0, 1))[axis]
    us, vs = [p[u] for p in points], [p[v] for p in points]
    return [(.507 + .486 * (x - min(us)) / (max(us) - min(us)),
             top + (bottom - top) * (max(vs) - y) / (max(vs) - min(vs))) for x, y in zip(us, vs)]


def build_body():
    body = MeshBuilder()
    up, down = (0, 1, 0), (0, -1, 0)
    ends = ((-1, FRONT_RINGS), (1, REAR_RINGS))

    def edge(y, end, inboard=False):
        """A point on the wheel-arch edge, facing the bumper or the door."""
        offset = arch_offset(y) * (-1 if inboard else 1)
        return flank(y), y, end * (HUB_Z + offset)

    belt = [(flank(y), y, z) for y, z in BELT]
    deck = [(.64, .80, -1.61), (cabin(.87), .87, -.62), (cabin(.89), .89, 1.0), (.65, .89, 1.61)]
    corners = {end: [(x, y, end * z) for y, x, z in rings] for end, rings in ends}

    # Bumpers wrap from arch to arch and share every edge with the wings,
    # bonnet, boot and floor. Nothing is attached as a separate box.
    for end, rings in ends:
        corner = corners[end]
        side = [edge(ring[0], end) for ring in rings[:4]]
        for level, name in enumerate(BAND_MATERIALS):
            low, high = corner[level], corner[level + 1]
            body.fan([*mirror((low,), -1), low, high, *mirror((high,), -1)], name, (0, 0, end))
            for sign in (-1, 1):
                if level < 3:
                    points = [low, side[level], side[level + 1], high]
                else:
                    points = [high, low, side[3], edge(ARCH_TOP, end), belt[0 if end < 0 else 3]]
                body.fan(mirror(points, sign), name, (sign, 0, end))

    # Flanks, shoulders, wheel wells.
    for sign in (-1, 1):
        door = [edge(ARCH_TOP, -1), edge(ARCH_TOP, -1, True), edge(SILL, -1, True),
                edge(SILL, 1, True), edge(ARCH_TOP, 1, True), edge(ARCH_TOP, 1)]
        body.fan(mirror(door[1:5], sign), "Paint", (sign, 0, 0))
        body.strip(mirror([door[0], door[1], door[4], door[5]], sign), mirror(belt, sign), "Paint", (sign, 0, 0))
        body.fan(mirror([edge(FLOOR, -1, True), edge(FLOOR, 1, True),
                         edge(SILL, 1, True), edge(SILL, -1, True)], sign), "Trim", (sign, 0, 0))
        body.strip(mirror(belt, sign), mirror(deck, sign), "Paint", up)
        for end, rings in ends:
            body.triangle(mirror([corners[end][4], belt[0 if end < 0 else 3],
                                  deck[0 if end < 0 else 3]], sign), "Paint", up)
            outer = [edge(ring[0], end) for ring in rings[:4]]
            outer += [edge(ARCH_TOP, end), edge(ARCH_TOP, end, True),
                      edge(SILL, end, True), edge(FLOOR, end, True)]
            inner = [(WELL_INNER, y, z) for _, y, z in (outer[0], outer[4], outer[5], outer[7])]
            hub = Vector((sign * HUB_X, WHEEL_RADIUS, end * HUB_Z))
            body.strip(mirror(outer, sign), mirror(inner, sign), "Trim", lambda centre: hub - centre)
            body.fan(mirror(inner, sign), "Trim", (sign, 0, 0))

    # Bonnet and boot, split at the wheel centres.
    for first, second in ((corners[-1][4], deck[0]), (deck[0], deck[1]),
                          (deck[2], deck[3]), (deck[3], corners[1][4])):
        body.fan([*mirror((first,), -1), first, second, *mirror((second,), -1)], "Paint", up)

    # The canopy grows directly out of the deck edge.
    roof = [(cabin(1.25), 1.25, -.05), (cabin(1.25), 1.25, .60)]
    for first, second, name, outward in (
        (deck[1], roof[0], "Glass", (0, 1, -1)), (roof[0], roof[1], "Paint", up),
        (roof[1], deck[2], "Glass", (0, 1, 1)),
    ):
        body.fan([*mirror((first,), -1), first, second, *mirror((second,), -1)], name, outward)
    window = [deck[1], deck[2], roof[1], roof[0]]
    for sign in (-1, 1):
        body.fan(mirror(window, sign), "Glass", (sign, 0, 0))

    # Flat floor, notched around the wheel wells.
    def floor_row(end, inboard):
        x, _, z = edge(FLOOR, end, inboard)
        return [(side, FLOOR, z) for side in (-x, -WELL_INNER, WELL_INNER, x)]

    for end in (-1, 1):
        outside, inside = floor_row(end, False), floor_row(end, True)
        body.strip([*mirror(corners[end][:1], -1), corners[end][0]], outside, "Trim", down)
        body.fan([outside[1], outside[2], inside[2], inside[1]], "Trim", down)
    body.strip(floor_row(-1, True), floor_row(1, True), "Trim", down)
    body.require_closed()

    # Everything below sits on the closed shell or is seated into it.
    def decal(points, name, outward, offset=.006):
        lift = Vector(outward).normalized() * offset
        body.fan([tuple(Vector(point) + lift) for point in points], name, outward)

    def panel(end, level, x, low, high, name):
        """A centred rectangle on one of the end bands."""
        bottom, top = corners[end][level:level + 2]
        rows = [mix(bottom, top, t) for t in (low, high)]
        normal = (0, end * (bottom[2] - top[2]), top[1] - bottom[1])
        decal([(-x, *rows[0][1:]), (x, *rows[0][1:]), (x, *rows[1][1:]), (-x, *rows[1][1:])],
              name, (0, normal[1], end * normal[2]))

    # Lamps follow the lamp panel and wrap around its corner.
    for end, name, inner_x, low, high in ((-1, "Headlight", .30, .22, .80), (1, "TailLight", .27, .30, .72)):
        bottom, top = corners[end][3:]
        side = edge(bottom[1], end)
        lower, upper = mix(bottom, top, low), mix(bottom, top, high)
        tip = mix(mix(bottom, top, (low + high) / 2), side, .45)
        for sign in (-1, 1):
            front = Vector((0, .3, end)).normalized()
            chamfer = (Vector(top) - Vector(bottom)).cross(Vector(side) - Vector(bottom)).normalized()
            if chamfer.x < 0:
                chamfer.negate()
            chamfer.x *= sign
            lift = (front + chamfer).normalized()
            decal(mirror([(inner_x, *lower[1:]), lower, upper, (inner_x, *upper[1:])], sign), name, lift, .008)
            decal(mirror([lower, tip, upper], sign), name, lift, .008)

    panel(-1, 1, .40, .18, .80, "Trim")
    panel(1, 3, .20, .80, .91, "TailLight")
    panel(1, 3, .13, .20, .56, "Plate")

    # Continuous racing stripe over the bonnet, roof and boot.
    for first, second in ((corners[-1][4], deck[0]), (deck[0], deck[1]), roof,
                          (deck[2], deck[3]), (deck[3], corners[1][4])):
        decal([(-.13, *first[1:]), (.13, *first[1:]), (.13, *second[1:]), (-.13, *second[1:])], "Stripe", up)

    # Painted A, B and C pillars lie in the plane of the side glass.
    for a, b, c, d in ((0, .05, .11, 0), (.55, .59, .60, .51), (.94, 1, 1, .88)):
        pillar = [mix(window[0], window[1], a), mix(window[0], window[1], b),
                  mix(window[3], window[2], c), mix(window[3], window[2], d)]
        for sign in (-1, 1):
            decal(mirror(pillar, sign), "Paint", (sign, .26, 0))

    # Rear wing. Its uprights are seated in the boot and blade.
    body.box((-.715, .985, 1.84), (.715, 1.035, 2.07), "Paint", "-x +x")
    for sign in (-1, 1):
        x0, x1 = sorted((sign * .715, sign * .755))
        body.box((x0, .96, 1.82), (x1, 1.075, 2.09), "Paint")
        x0, x1 = sorted((sign * .50, sign * .55))
        body.box((x0, .82, 1.88), (x1, .99, 1.95), "Trim", "-y +y")
        x0, x1 = sorted((sign * .34, sign * .46))
        body.box((x0, .222, 1.98), (x1, .282, 2.15), "Exhaust", "-z")
        # Mirrors taper into the door glass just behind the A pillar.
        stalk = [(.63, y, z) for z in (-.38, -.31) for y in (.92, .95)]
        pod = [(.90, y, z) for z in (-.43, -.29) for y in (.91, .975)]
        corners_x = [point for pair in zip(stalk, pod) for point in pair]
        body.hexahedron(mirror(corners_x, sign), "Trim", "-x")
    return body


def build_wheel(outer_sign):
    wheel = MeshBuilder()
    outer = outer_sign * WHEEL_HALF_WIDTH
    inner = -outer
    axis = outer_sign
    r = WHEEL_RADIUS
    rim = .19

    def point(x, angle, radius):
        return x, radius * math.cos(angle), radius * math.sin(angle)

    for segment in range(WHEEL_SEGMENTS):
        a = segment * 2 * math.pi / WHEEL_SEGMENTS
        b = (segment + 1) * 2 * math.pi / WHEEL_SEGMENTS
        wheel.fan([point(inner, a, r), point(inner, b, r), point(outer, b, r), point(outer, a, r)],
                  "Tyre", point(0, (a + b) / 2, 1))
        wheel.triangle([(inner, 0, 0), point(inner, b, r), point(inner, a, r)], "Tyre", (-axis, 0, 0))
        wheel.triangle([(outer, 0, 0), point(outer, a, r), point(outer, b, r)], "Tyre", (axis, 0, 0))
        # A slightly proud hub disc makes the rotating wheel legible.
        hub = outer + axis * .006
        wheel.triangle([(hub, 0, 0), point(hub, a, rim), point(hub, b, rim)], "Rim", (axis, 0, 0))
    # One asymmetric marker on each rim shows the wheel's rotation.
    hub = outer + axis * .012
    wheel.fan([
        (hub, -.028, .045), (hub, .028, .045),
        (hub, .045, .155), (hub, -.045, .155),
    ], "RimDark", (axis, 0, 0))
    return wheel


def write_header(parts, triangle_count):
    lines = [
        "// Generated by tools/build_dethrace_gt.py. Do not edit by hand.",
        "#ifndef DETHRACE_GT_H",
        "#define DETHRACE_GT_H",
        "#include <stdint.h>",
        "",
        f"#define DETHRACE_GT_TRIANGLE_COUNT {triangle_count}",
        "#define DETHRACE_GT_WHEEL_COUNT 4",
        f"#define DETHRACE_GT_WHEEL_RADIUS {WHEEL_RADIUS:.5f}f",
        "",
        "typedef struct {",
        "    float p[3][3];",
        "    uint8_t colour[3];",
        "    uint8_t role;",
        "    uint8_t part;",
        "    float uv[3][2];",
        "} DethraceGtTriangle;",
        "",
        "static const DethraceGtTriangle gDethraceGtTriangles[DETHRACE_GT_TRIANGLE_COUNT] = {",
    ]
    for part, builder in parts:
        for face, material, uv in builder.mapped_faces():
            colour, _, _, _ = MATERIALS[material]
            role = MATERIALS[material][1]
            red, green, blue = rgb(colour)
            points = ", ".join(
                f"{{ {builder.vertices[index][0]:.5f}f, {builder.vertices[index][1]:.5f}f, {builder.vertices[index][2]:.5f}f }}"
                for index in face
            )
            coords = ", ".join(f"{{ {u:.6f}f, {v:.6f}f }}" for u, v in uv) if uv else "{ 0 }"
            lines.append(f"    {{ {{ {points} }}, {{ {red}, {green}, {blue} }}, {role}, {part}, {{ {coords} }} }},")
    lines += ["};", "", "#endif", ""]
    HEADER.parent.mkdir(parents=True, exist_ok=True)
    HEADER.write_text("\n".join(lines), encoding="utf-8")


def make_studio():
    scene = bpy.context.scene
    studio = bpy.data.collections.new("Studio")
    scene.collection.children.link(studio)

    floor = bpy.data.meshes.new("Studio floor")
    floor.from_pydata([(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [], [(0, 1, 2, 3)])
    floor_obj = bpy.data.objects.new("Studio floor", floor)
    studio.objects.link(floor_obj)
    floor_mat = material("Studio Floor", "#152437", .05, .58)
    floor.materials.append(floor_mat)

    def aim(obj, point):
        obj.rotation_euler = (Vector(point) - obj.location).to_track_quat("-Z", "Y").to_euler()

    camera_data = bpy.data.cameras.new("Studio Camera")
    camera = bpy.data.objects.new("Studio Camera", camera_data)
    studio.objects.link(camera)
    camera.location = (5.0, 5.7, 3.0)
    camera_data.lens = 58
    aim(camera, (0, 0, .62))
    scene.camera = camera

    for name, location, energy, size, colour in (
        ("Key", (4.5, 3.8, 6.0), 1150, 4.5, (1.0, .88, .72)),
        ("Fill", (-5.0, 1.8, 3.4), 800, 5.0, (.48, .72, 1.0)),
        ("Rim", (-1.5, -5.5, 4.5), 1200, 3.5, (1.0, .52, .32)),
    ):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = energy
        data.shape = "DISK"
        data.size = size
        data.color = colour
        light = bpy.data.objects.new(name, data)
        studio.objects.link(light)
        light.location = location
        aim(light, (0, 0, .55))

    world = bpy.data.worlds.new("Studio World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.018, .035, .065, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .38
    scene.world = world
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except TypeError:
        scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 960
    scene.render.resolution_y = 600
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(PREVIEW)
    scene.view_settings.look = "AgX - Medium High Contrast"

    # A second, hidden object is unnecessary: the GLB export selects only the
    # vehicle hierarchy, leaving this studio in the editable .blend.
    return studio


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for collection in list(bpy.data.collections):
        if collection.name != "Collection":
            bpy.data.collections.remove(collection)
    global VEHICLE_COLLECTION, BLENDER_MATERIALS
    VEHICLE_COLLECTION = bpy.data.collections.get("Collection") or bpy.data.collections.new("Vehicle")
    if VEHICLE_COLLECTION.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(VEHICLE_COLLECTION)
    VEHICLE_COLLECTION.name = "Vehicle"
    BLENDER_MATERIALS = {
        name: material(name, values[0], values[2], values[3]) for name, values in MATERIALS.items()
    }

    sheets = [bpy.data.images.load(str(ASSET_DIR / filename))
              for filename in ("dethrace_gt_hd.png", "dethrace_gt_panels.png")]
    width, height = sheets[0].size
    if tuple(sheets[1].size) != (width, height):
        raise ValueError("Both GT texture sheets must have the same dimensions")
    atlas = bpy.data.images.new("Dethrace GT", width * 2, height, alpha=False)
    pixels = np.empty((height, width * 2, 4), dtype=np.float32)
    tile = np.empty((height, width, 4), dtype=np.float32)
    for i, sheet in enumerate(sheets):
        sheet.pixels.foreach_get(tile.ravel())
        pixels[:, i * width:(i + 1) * width] = tile
        bpy.data.images.remove(sheet)
    atlas.pixels.foreach_set(pixels.ravel())
    atlas.update()
    atlas.pack()
    # SDL 3.2 supports BMP natively. Keep the GLB's embedded PNG intact.
    export = bpy.data.scenes.new("BMP export")
    export.view_settings.view_transform = "Standard"
    export.render.image_settings.file_format = "BMP"
    atlas.save_render(str(ASSET_DIR / "dethrace_gt_hd.bmp"), scene=export)
    bpy.data.scenes.remove(export)
    for name in MATERIALS:
        mat = BLENDER_MATERIALS[name].copy()
        mat.name = name + "_HD"
        mat["fallback"] = list(rgb(MATERIALS[name][0]))
        nodes = mat.node_tree.nodes
        image = nodes.new("ShaderNodeTexImage")
        image.image = atlas
        mat.node_tree.links.new(image.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
        BLENDER_MATERIALS[mat.name] = mat

    body_builder = build_body()
    body = body_builder.add_to_blender("Body")
    body["parts"] = "Body, canopy, aero, lights and trim"
    parts = [(0, body_builder)]
    wheels = {sign: build_wheel(sign) for sign in (-1, 1)}
    for name, part, x, z in (
        ("Wheel_FL", 1, -HUB_X, -HUB_Z),
        ("Wheel_FR", 2, HUB_X, -HUB_Z),
        ("Wheel_RL", 3, -HUB_X, HUB_Z),
        ("Wheel_RR", 4, HUB_X, HUB_Z),
    ):
        builder = wheels[-1 if x < 0 else 1]
        builder.add_to_blender(name, parent=body, location=(x, WHEEL_RADIUS, z))
        parts.append((part, builder))

    triangle_count = sum(len(builder.faces) for _, builder in parts)
    if triangle_count >= 500:
        raise SystemExit(f"Dethrace GT has {triangle_count} triangles; the budget is under 500")
    body["triangles"] = triangle_count

    studio = make_studio()
    bpy.context.preferences.filepaths.save_version = 0
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW.parent.mkdir(parents=True, exist_ok=True)
    write_header(parts, triangle_count)

    # Save the authored scene, then export just the vehicle to GLB.
    blend_path = ASSET_DIR / "dethrace_gt.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.object.select_all(action="DESELECT")
    for obj in [body] + list(body.children):
        obj.select_set(True)
    bpy.context.view_layer.objects.active = body
    glb_path = ASSET_DIR / "dethrace_gt.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
        export_texcoords=True,
        export_extras=True,
        export_animations=False,
        export_cameras=False,
        export_lights=False,
    )
    bpy.ops.render.render(write_still=True)
    print(f"Dethrace GT: {triangle_count} triangles")
    print(f"  {blend_path.relative_to(ROOT)}")
    print(f"  {glb_path.relative_to(ROOT)}")
    print(f"  {HEADER.relative_to(ROOT)}")
    print(f"  {PREVIEW.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
