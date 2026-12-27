"""Interactive textured car viewer using the native depth buffer."""
import ctypes as ct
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
        palette = palette_for(game / "DATA")
        cars = catalog(game / "DATA", edition)
        super().__init__(parent)
        self.title(f"Model Viewer  /  {edition}")
        self.geometry("1040x680")
        self.minsize(760, 440)
        self.render, self.palette = render, palette
        self.cars = cars
        self.paths = list(cars)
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
        self.visible = [p for p in self.paths if term in p.name.lower()]
        self.files.delete(0, "end")
        if self.visible:
            self.files.insert("end", *(p.stem for p in self.visible))
            index = next((i for i, p in enumerate(self.visible) if p.stem in ("BLKEAGLE", "NEWEAGLE")), 0)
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
            vertices, faces = load_car(path, self.cars[path], self.palette, names)
            self.points = centered(vertices)
            self.faces = faces
            self.triangles = (Triangle * len(faces))()
            for tri, (_, uv, colour, texture) in zip(self.triangles, faces):
                tri.colour[:] = colour
                for point, pair in zip(tri.p, uv):
                    point[3:] = pair
        except (OSError, ValueError, KeyError, IndexError, struct.error) as error:
            self.info.config(text=f"{path.name} - {error}")
            return
        self.title_label.config(text=path.stem)
        self.info.config(text=f"{len(vertices):,} vertices     {len(faces):,} triangles")
        self.replacements = {}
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
            if texture:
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
