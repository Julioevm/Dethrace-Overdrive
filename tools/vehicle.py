"""Read-only BRender vehicle inspector for the launcher."""
import math
from pathlib import Path
import re
import struct

if __package__:
    from .decode_datatxt import Codec1, Codec2
else:
    from decode_datatxt import Codec1, Codec2


def chunks(path):
    data = path.read_bytes()
    offset = 0
    # Original BRender files sometimes omit name bytes from chunk sizes.
    names = {3: 11, 4: 48, 28: 0, 30: 0, 31: 0, 35: 2, 36: 0, 38: 0}
    while offset < len(data):
        kind, size = struct.unpack_from(">II", data, offset)
        start = offset + 8
        offset = start + size
        if kind in names:
            offset = data.index(0, start + names[kind]) + 1
        elif kind == 22:
            count, = struct.unpack_from(">I", data, start)
            offset = start + 4
            for _ in range(count):
                offset = data.index(0, offset) + 1
        if offset > len(data):
            raise ValueError(f"Truncated chunk in {path.name}")
        yield kind, data[start:offset]


def read_models(path):
    vertices = faces = ()
    for kind, body in chunks(path):
        if kind == 54:
            name = body[2:-1].upper()
            vertices = faces = uv = indices = ()
            materials = [b""]
        elif kind in (23, 24, 53):
            count, = struct.unpack_from(">I", body)
            rows = list(struct.iter_unpack({23: ">fff", 24: ">ff", 53: ">HHH3x"}[kind], body[4:]))
            if count != len(rows):
                raise ValueError("Invalid record count")
            if kind == 23:
                vertices = rows
            elif kind == 24:
                if any(not math.isfinite(x) for pair in rows for x in pair):
                    raise ValueError("Invalid UV coordinates")
                uv = rows
            else:
                faces = rows
        elif kind == 22:
            materials.extend(body[4:-1].upper().split(b"\0"))
        elif kind == 26:
            indices = [i for i, in struct.iter_unpack(">H", body[8:])]
        elif kind == 0 and vertices and faces:
            if any(max(f) >= len(vertices) for f in faces):
                raise ValueError("Invalid vertex index")
            yield name, (vertices, uv, [(face, materials[indices[i]] if indices else b"")
                                        for i, face in enumerate(faces)])


def instances(path):
    # ACT is a stack of nested actors. ADD_CHILD closes the innermost child.
    stack = []
    for kind, body in chunks(path):
        if kind == 35:
            stack.append([None, b"", stack[-1][2] if stack else b""])
        elif kind == 43:
            stack[-1][0] = struct.unpack(">12f", body)
        elif kind == 36:
            stack[-1][1] = body[:-1].upper()
        elif kind == 38:
            stack[-1][2] = body[:-1].upper()
        elif kind in (42, 0) and stack:
            _, name, material = stack[-1]
            if name:
                yield name, material, [node[0] for node in reversed(stack) if node[0]]
            stack.pop()


def transform(point, matrices):
    for m in matrices:
        x, y, z = point
        point = tuple(x*m[i] + y*m[i+3] + z*m[i+6] + m[i+9] for i in range(3))
    return point


def car_assets(path, edition):
    codec = Codec2() if edition == "Splat Pack" else Codec1()
    entries = []
    for line in path.read_bytes().splitlines():
        if line.startswith(b"@"):
            line = codec.decode_line(line[1:])
        value = line.split(b"//")[0].decode("latin1").strip().upper()
        if value:
            entries.append(value)
        match = re.match(r"0[ ,\t]+([\w&%!-]+\.ACT)", value)
        if match:
            # The grid image line precedes three texture sets, shade tables,
            # three material sets and the shared model list.
            start = max(i for i, s in enumerate(entries) if ".PIX" in s and "," in s)
            groups = []
            cursor = start + 1
            for _ in range(8):
                count = int(entries[cursor].split()[0])
                cursor += 1
                groups.append([s.split()[0] for s in entries[cursor:cursor+count]])
                cursor += count
            return match[1], groups[2], groups[6], groups[7]
    raise ValueError("No exterior actor")


def textures(path):
    pending = []
    for kind, body in chunks(path):
        if kind == 3:
            stride, width, height = struct.unpack_from(">HHH", body, 1)
            pending.append((body[11:-1].upper(), stride, width, height, body[0]))
        elif kind == 33:
            name, stride, width, height, kind = pending.pop()
            if kind == 7:  # embedded palette
                continue
            if kind != 3 or stride != width or not width or not height or len(body) < 8 + width*height:
                raise ValueError("Invalid indexed texture")
            yield name, (width, height, body[8:])


def palette_for(data):
    palette = next((b[8:] for k, b in chunks(data / "REG/PALETTES/DRRENDER.PAL") if k == 33), b"")
    if len(palette) != 1024:
        raise ValueError("Invalid game palette")
    return palette


def catalog(data, edition):
    cars = {}
    for path in sorted((data / "CARS").glob("*.TXT")):
        try:
            assets = car_assets(path, edition)
        except (ValueError, IndexError):
            continue
        if all(Path(name).name == name and (data / folder / name).is_file() for folder, names in zip(
                ("ACTORS", "PIXELMAP", "MATERIAL", "MODELS"), ([assets[0]], *assets[1:]))
               for name in names):
            cars[path] = assets
    return cars


def load_car(path, assets, palette, texture_names=None):
    data = path.parent.parent
    actor, pix, mat, dat = assets

    def asset(folder, name):
        if name in (".", "..") or Path(name).name != name or "/" in name or "\\" in name:
            raise ValueError("Invalid asset name")
        return data / folder / name

    maps, materials, models = {}, {}, {}
    for file in pix:
        maps.update(textures(asset("PIXELMAP", file)))
    if texture_names is not None:
        texture_names.update((tex, name) for name, tex in maps.items())
    for file in mat:
        for kind, body in chunks(asset("MATERIAL", file)):
            if kind == 4:
                name = body[48:-1].upper()
                index = min(255, body[46] + round(body[47] * .55))
                materials[name] = (palette[4*index+1:4*index+4], None)
            elif kind == 28:
                materials[name] = (materials[name][0], maps.get(body[:-1].upper()))
    for file in dat:
        models.update(read_models(asset("MODELS", file)))
    points, triangles = [], []
    for name, default, matrices in instances(asset("ACTORS", actor)):
        vertices, uv, faces = models[name]
        base = len(points)
        points.extend(transform(p, matrices) for p in vertices)
        for face, material in faces:
            colour, texture = materials.get(material or default, (b"\x80\x80\x80", None))
            triangles.append((tuple(base+i for i in face),
                              [uv[i] if i < len(uv) else (0, 0) for i in face], colour, texture))
    if not all(math.isfinite(x) for p in points for x in p):
        raise ValueError("Invalid coordinates")
    if not triangles:
        raise ValueError("Empty actor")
    return points, triangles
