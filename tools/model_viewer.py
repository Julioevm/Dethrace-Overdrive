"""Interactive textured car viewer using the native depth buffer."""
import ctypes as ct
import io
import json
import math
from pathlib import Path
import struct
import sys
import tkinter as tk
from tkinter import ttk

if __package__:
    from .vehicle import catalog, load_car, palette_for
else:
    from vehicle import catalog, load_car, palette_for


GLB_NAME = "dethrace_gt.glb"


def bundled_model(directory):
    here = Path(__file__).resolve().parent
    for folder in (here, Path(directory), here.parent / "assets/vehicles",
                   Path(directory).parent.parent / "assets/vehicles"):
        candidate = folder / GLB_NAME
        if candidate.is_file():
            return candidate.resolve()
    return None


def _srgb(channel):
    channel = min(1, max(0, channel))
    value = channel * 12.92 if channel <= .0031308 else 1.055 * channel ** (1 / 2.4) - .055
    return round(255 * value)


def _multiply(a, b):
    return [[sum(a[row][k] * b[k][column] for k in range(4)) for column in range(4)]
            for row in range(4)]


def _local_matrix(node):
    if "matrix" in node:
        matrix = node["matrix"]
        return [[matrix[column * 4 + row] for column in range(4)] for row in range(4)]
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = node.get("scale", (1, 1, 1))
    tx, ty, tz = node.get("translation", (0, 0, 0))
    return [
        [(1 - 2 * (y * y + z * z)) * sx, 2 * (x * y - z * w) * sy, 2 * (x * z + y * w) * sz, tx],
        [2 * (x * y + z * w) * sx, (1 - 2 * (x * x + z * z)) * sy, 2 * (y * z - x * w) * sz, ty],
        [2 * (x * z - y * w) * sx, 2 * (y * z + x * w) * sy, (1 - 2 * (x * x + y * y)) * sz, tz],
        [0, 0, 0, 1],
    ]


def read_glb(path):
    """Read the textured triangle GLB produced by build_dethrace_gt.py."""
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError("Not a binary glTF file")
    version, length = struct.unpack_from("<II", data, 4)
    if version != 2 or length != len(data):
        raise ValueError("Unsupported GLB header")
    chunks = {}
    offset = 12
    while offset + 8 <= len(data):
        size, kind = struct.unpack_from("<I4s", data, offset)
        offset += 8
        if offset + size > len(data):
            raise ValueError("Truncated GLB chunk")
        chunks[kind] = data[offset:offset + size]
        offset += size
    if b"JSON" not in chunks or b"BIN\0" not in chunks:
        raise ValueError("GLB is missing JSON or binary data")
    document = json.loads(chunks[b"JSON"].decode("utf8"))
    binary = chunks[b"BIN\0"]

    formats = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2),
               5125: ("I", 4), 5126: ("f", 4)}
    widths = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def accessor(index):
        item = document["accessors"][index]
        view = document["bufferViews"][item["bufferView"]]
        if view.get("buffer", 0) != 0:
            raise ValueError("Only the embedded GLB buffer is supported")
        code, size = formats[item["componentType"]]
        count = widths[item["type"]]
        stride = view.get("byteStride", size * count)
        start = view.get("byteOffset", 0) + item.get("byteOffset", 0)
        if count == 1:
            return [struct.unpack_from("<" + code, binary, start + stride * i)[0]
                    for i in range(item["count"])]
        return [struct.unpack_from("<" + code * count, binary, start + stride * i)
                for i in range(item["count"])]

    images = {}

    def primitive_material(primitive):
        material = document["materials"][primitive["material"]] if "material" in primitive else {}
        pbr = material.get("pbrMetallicRoughness", {})
        factor = pbr.get("baseColorFactor", (1, 1, 1, 1))
        colour = tuple(material.get("extras", {}).get("fallback", [_srgb(c) for c in factor[:3]]))
        if "baseColorTexture" not in pbr:
            return colour, None
        index = document["textures"][pbr["baseColorTexture"]["index"]]["source"]
        if index not in images:
            try:
                from PIL import Image
            except ImportError:
                return colour, None
            view = document["bufferViews"][document["images"][index]["bufferView"]]
            start = view.get("byteOffset", 0)
            with Image.open(io.BytesIO(binary[start:start + view["byteLength"]])) as image:
                images[index] = (*image.size, image.convert("RGBA").tobytes())
        return colour, images[index]

    points, triangles = [], []
    nodes = document.get("nodes", [])

    def visit(index, parent):
        node = nodes[index]
        world = _multiply(parent, _local_matrix(node))
        if "mesh" in node:
            for primitive in document["meshes"][node["mesh"]]["primitives"]:
                if primitive.get("mode", 4) != 4:
                    continue
                positions = accessor(primitive["attributes"]["POSITION"])
                indices = accessor(primitive["indices"]) if "indices" in primitive else list(range(len(positions)))
                colour, texture = primitive_material(primitive)
                uv = accessor(primitive["attributes"]["TEXCOORD_0"]) if texture else None
                for start in range(0, len(indices), 3):
                    if start + 2 >= len(indices):
                        raise ValueError("Triangle index count is not a multiple of three")
                    base = len(points)
                    for vertex in indices[start:start + 3]:
                        x, y, z = positions[vertex]
                        points.append(tuple(world[row][0] * x + world[row][1] * y + world[row][2] * z
                                            + world[row][3] for row in range(3)))
                    pairs = [uv[i] for i in indices[start:start + 3]] if uv else [(0, 0)] * 3
                    triangles.append(((base, base + 1, base + 2), pairs, colour, texture))
        for child in node.get("children", ()):
            visit(child, world)

    identity = [[float(i == j) for j in range(4)] for i in range(4)]
    scenes = document.get("scenes", [])
    roots = scenes[document.get("scene", 0)].get("nodes", ()) if scenes else range(len(nodes))
    for root in roots:
        visit(root, identity)
    if not triangles:
        raise ValueError("GLB has no triangles")
    return points, triangles


class Triangle(ct.Structure):
    _fields_ = [("p", (ct.c_float * 5) * 3), ("width", ct.c_int), ("height", ct.c_int),
                ("pixels", ct.c_char_p), ("colour", ct.c_ubyte * 3), ("rgba", ct.c_ubyte)]


def hd_maps(folder, names):
    if not folder.is_dir():
        return {}
    from PIL import Image
    result = {}
    for texture, name in names.items():
        stem = name.decode("latin1").split(".")[0]
        if not stem or any(c in stem for c in "/\\:"):
            continue
        path = folder / (stem + ".png")
        if path.is_file():
            with Image.open(path) as image:
                if image.size != (texture[0]*4, texture[1]*4):
                    raise ValueError(f"Expected 4x resolution for {path.name}")
                result[texture] = (*image.size, image.convert("RGBA").tobytes())
    return result


def renderer(directory):
    suffix = {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")
    filename = "viewer_render" + suffix
    here = Path(__file__).resolve().parent
    for folder in (here, directory, here.parent / "build/Release", here.parent / "build"):
        if (folder / filename).is_file():
            render = ct.CDLL(str((folder / filename).resolve())).render
            render.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.POINTER(Triangle),
                               ct.c_int, ct.c_char_p, ct.c_int]
            render.directory = folder.resolve()
            return render
    raise OSError("Build the dethrace_launcher target to install " + filename)


def centered(vertices):
    center = [(min(axis) + max(axis)) / 2 for axis in zip(*vertices)]
    points = [(x-center[0], y-center[1], z-center[2]) for x, y, z in vertices]
    radius = max(math.hypot(*p) for p in points) or 1
    return [(x/radius, y/radius, z/radius) for x, y, z in points]


class ModelViewer(tk.Toplevel):
    def __init__(self, parent, game, edition, directory):
        render = renderer(directory)
        palette = palette_for(game / "DATA") if game else bytes(1024)
        cars = catalog(game / "DATA", edition) if game else {}
        bundled = bundled_model(directory)
        if not cars and not bundled:
            raise ValueError("No game cars or bundled " + GLB_NAME + " found")
        super().__init__(parent)
        self.title(f"Model Viewer  /  {edition if cars else 'Dethrace GT'}")
        self.geometry("1040x680")
        self.minsize(760, 440)
        self.render, self.palette = render, palette
        self.cars = cars
        self.bundled = bundled
        self.labels = {bundled: "Dethrace GT"} if bundled else {}
        self.paths = ([bundled] if bundled else []) + list(cars)
        self.points = self.faces = ()
        side = ttk.Frame(self, padding=14)
        side.pack(side="left", fill="y")
        ttk.Label(side, text="FIND VEHICLE").pack(anchor="w")
        self.query = tk.StringVar(self)
        search = ttk.Entry(side, textvariable=self.query)
        search.pack(fill="x", pady=8)
        search.focus_set()
        scroll = ttk.Scrollbar(side)
        scroll.pack(side="right", fill="y")
        self.files = tk.Listbox(side, width=28, bg="#171616", fg="#fff4df",
                                selectbackground="#ffca22", selectforeground="black",
                                exportselection=False, yscrollcommand=scroll.set)
        self.files.pack(fill="both", expand=True)
        scroll.config(command=self.files.yview)
        self.files.bind("<<ListboxSelect>>", self.load_file)
        self.query.trace_add("write", self.filter_files)
        main = ttk.Frame(self, padding=12)
        main.pack(fill="both", expand=True)
        bar = ttk.Frame(main)
        bar.pack(fill="x", pady=(0, 10))
        self.title_label = ttk.Label(bar, foreground="#ffca22")
        self.title_label.pack(side="left", fill="x", expand=True)
        self.pack_dir = render.directory / "texture-packs" / "HD" / edition
        self.hd = tk.BooleanVar(self)
        self.hd_button = ttk.Checkbutton(bar, text="HD 4×", variable=self.hd,
                                        command=self.change_textures)
        self.hd_button.pack(side="left")
        self.wire = tk.BooleanVar(self)
        ttk.Checkbutton(bar, text="Wireframe", variable=self.wire,
                        command=self.draw).pack(side="left", padx=12)
        for label, action in [("−", lambda: self.zoom(.8)), ("+", lambda: self.zoom(1.25)),
                              ("Reset", self.reset)]:
            ttk.Button(bar, text=label, width=6, command=action).pack(side="left")
        self.info = ttk.Label(main)
        self.info.pack(side="bottom", anchor="w", pady=6)
        ttk.Label(main, text="Drag to rotate    •    Right or Shift-drag to pan    •    Scroll to zoom    •    Double-click to reset").pack(side="bottom")
        self.canvas = tk.Canvas(main, bg="#171819", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, pady=(0, 10))
        self.canvas.bind("<Configure>", self.draw)
        self.canvas.bind("<Double-1>", self.reset)
        self.canvas.bind("<MouseWheel>", lambda e: self.zoom(1.12 if e.delta > 0 else 1/1.12))
        self.canvas.bind("<Button-4>", lambda e: self.zoom(1.12))
        self.canvas.bind("<Button-5>", lambda e: self.zoom(1/1.12))
        for button in (1, 3):
            self.canvas.bind(f"<Button-{button}>", self.begin_drag)
            self.canvas.bind(f"<B{button}-Motion>", self.drag)
        self.reset()
        self.filter_files()

    def filter_files(self, *_):
        term = self.query.get().lower()
        self.visible = [p for p in self.paths if term in self.labels.get(p, p.stem).lower()]
        self.files.delete(0, "end")
        if self.visible:
            self.files.insert("end", *(self.labels.get(p, p.stem) for p in self.visible))
            index = next((i for i, p in enumerate(self.visible) if p == self.bundled),
                         next((i for i, p in enumerate(self.visible) if p.stem in ("BLKEAGLE", "NEWEAGLE")), 0))
            self.files.selection_set(index)
            self.files.activate(index)
            self.files.see(index)
        self.load_file()

    def load_file(self, event=None):
        self.hd_button.state(["disabled"])
        self.hd.set(False)
        self.title_label.config(text="")
        self.points = self.faces = ()
        self.canvas.delete("all")
        selection = self.files.curselection()
        if not selection:
            self.info.config(text="No matching vehicles")
            return
        path = self.visible[selection[0]]
        try:
            names = {}
            if path == self.bundled:
                vertices, faces = read_glb(path)
            else:
                vertices, faces = load_car(path, self.cars[path], self.palette, names)
            self.points = centered(vertices)
            self.faces = faces
            self.triangles = (Triangle * len(faces))()
            for tri, (_, uv, colour, texture) in zip(self.triangles, faces):
                tri.colour[:] = colour
                for point, pair in zip(tri.p, uv):
                    point[3:] = pair
        except (OSError, ValueError, KeyError, IndexError, struct.error, json.JSONDecodeError) as error:
            self.info.config(text=f"{self.labels.get(path, path.name)} - {error}")
            return
        self.title_label.config(text=self.labels.get(path, path.stem))
        self.info.config(text=f"{len(vertices):,} vertices     {len(faces):,} triangles")
        self.replacements = {}
        self.is_gt = path == self.bundled
        self.hd_button.configure(text="HD" if self.is_gt else "HD 4×")
        if self.is_gt:
            if any(face[3] for face in faces):
                self.hd_button.state(["!disabled"])
                self.hd.set(True)
            else:
                self.info.config(text="Flat colours - install Pillow for GT textures")
        else:
            try:
                self.replacements = hd_maps(self.pack_dir / path.stem, names)
            except (ImportError, OSError, ValueError) as error:
                self.info.config(text=f"HD textures unavailable - {error}")
        if self.replacements:
            self.hd_button.state(["!disabled"])
        self.apply_textures()
        self.reset()

    def apply_textures(self):
        maps = self.replacements if self.hd.get() else {}
        for tri, (_, _, _, texture) in zip(self.triangles, self.faces):
            if self.is_gt and texture:
                tri.rgba = True
                tri.width, tri.height, tri.pixels = texture if self.hd.get() else (0, 0, None)
            elif texture:
                tri.rgba = texture in maps
                tri.width, tri.height, tri.pixels = maps.get(texture, texture)

    def change_textures(self):
        self.apply_textures()
        self.draw()

    def reset(self, event=None):
        self.yaw, self.pitch = 2.35, .29
        self.dx = self.dy = 0
        self.scale = 1.12
        self.draw()

    def begin_drag(self, event):
        self.last = event.x, event.y
        self.pan = event.num == 3 or event.state & 1

    def drag(self, event):
        x, y = event.x - self.last[0], event.y - self.last[1]
        self.last = event.x, event.y
        if self.pan:
            self.dx += x
            self.dy += y
        else:
            self.yaw += x * .01
            self.pitch += y * .01
        self.draw()

    def zoom(self, factor):
        self.scale = min(50, max(.05, self.scale * factor))
        self.draw()

    def draw(self, event=None):
        canvas = self.canvas
        canvas.delete("all")
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if not self.points or w < 2 or h < 2:
            return
        scale = .47 * min(w, h) * self.scale
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        view = []
        for x, y, z in self.points:
            x, z = cy*x + sy*z, cy*z - sy*x
            y, z = cp*y - sp*z, cp*z + sp*y
            view.append((w/2 + self.dx + scale*x, h/2 + self.dy - scale*y, scale*z))
        for tri, (face, _, _, _) in zip(self.triangles, self.faces):
            for point, index in zip(tri.p, face):
                point[:3] = view[index]
        rgb = ct.create_string_buffer(w*h*3)
        if self.render(rgb, w, h, self.triangles, len(self.faces), self.palette, self.wire.get()):
            header = f"P6 {w} {h} 255\n".encode()
            self.image = tk.PhotoImage(master=self, data=header + rgb.raw, format="PPM")
            canvas.create_image(0, 0, image=self.image, anchor="nw")
