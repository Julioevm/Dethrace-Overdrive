import json
import re
import struct
import tempfile
import unittest
from pathlib import Path

import ctypes as ct

from tools.model_viewer import bundled_model, centered, read_glb, renderer, Triangle
from tools.vehicle import car_assets, instances, read_models, transform


def chunk(kind, payload=b""):
    return struct.pack(">II", kind, len(payload)) + payload


class ModelViewerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.game = Path(temp.name)
        self.path = self.game / "DATA/ARTREG/MODELS/test.dat"
        self.path.parent.mkdir(parents=True)
        self.mesh = (chunk(54, b"\0\3test\0")
                     + chunk(23, struct.pack(">I9f", 3, 0, 0, 0, 1, 0, 0, 0, 1, 0))
                     + chunk(53, struct.pack(">IHHH3x", 1, 0, 1, 2)))

    def test_multiple_meshes_and_short_material_length(self):
        materials = struct.pack(">III", 22, 6, 1) + b"paint.mat\0"
        self.path.write_bytes(self.mesh + materials + chunk(0) + self.mesh + chunk(0))
        first, second = read_models(self.path)
        self.assertEqual(first, second)
        self.assertEqual(first[0], b"TEST")
        self.assertEqual(first[1][2], [((0, 1, 2), b"")])
        self.assertEqual(first[1][0][1], (1, 0, 0))

    def test_invalid_index(self):
        self.path.write_bytes(self.mesh[:-5] + b"\0\3" + bytes(3) + chunk(0))
        with self.assertRaisesRegex(ValueError, "vertex index"):
            list(read_models(self.path))

    def test_center_and_fit(self):
        self.assertEqual(centered([(2, 4, 6), (6, 4, 6)]), [(-1, 0, 0), (1, 0, 0)])

    def test_bundled_dethrace_gt(self):
        root = Path(__file__).resolve().parents[1]
        path = bundled_model(root / "build")
        self.assertIsNotNone(path)
        points, faces = read_glb(path)
        self.assertEqual(len(faces), 468)
        self.assertLess(len(faces), 500)
        self.assertEqual(len({face[2] for face in faces}), 11)
        self.assertTrue(all(len(face[0]) == 3 for face in faces))
        try:
            import PIL
        except ImportError:
            self.assertTrue(all(face[3] is None for face in faces))
        else:
            textured = [face for face in faces if face[3]]
            self.assertEqual(len(textured), len(faces))
            for _, (a, b, c), _, _ in textured:
                area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
                self.assertGreater(abs(area), 1e-10)
            self.assertEqual(len({id(face[3]) for face in textured}), 1)
            self.assertTrue(all(0 < c < 1 for _, uv, _, _ in textured for pair in uv for c in pair))
        for axis, (low, high) in enumerate(zip((-.96, 0, -2.16), (.96, 1.27, 2.16))):
            self.assertGreaterEqual(min(point[axis] for point in points), low)
            self.assertLessEqual(max(point[axis] for point in points), high)
        header = (root / "src/DETHRACE/generated/dethrace_gt.h").read_text()
        self.assertIn("#define DETHRACE_GT_TRIANGLE_COUNT 468", header)

    def test_gt_runtime_uvs_match_glb(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow required to decode embedded GT atlas")
        root = Path(__file__).resolve().parents[1]
        assets = root / "assets/vehicles"
        _, faces = read_glb(assets / "dethrace_gt.glb")
        atlas = next(texture for _, _, _, texture in faces if texture)
        packed = Image.frombytes("RGBA", atlas[:2], atlas[2]).convert("RGB")
        for i, name in enumerate(("dethrace_gt_hd.png", "dethrace_gt_panels.png")):
            with Image.open(assets / name) as sheet:
                w, h = sheet.size
                self.assertEqual((w * 2, h), packed.size)
                region = packed.crop((i * w, 0, (i + 1) * w, h))
                self.assertTrue(region.tobytes() == sheet.convert("RGB").tobytes(), name)
        with Image.open(assets / "dethrace_gt_hd.bmp") as bmp:
            self.assertEqual(bmp.format, "BMP")
            self.assertEqual(bmp.size, atlas[:2])

        # glTF groups triangles by material, while the header retains build order.
        header = (root / "src/DETHRACE/generated/dethrace_gt.h").read_text()
        runtime = []
        for line in header.splitlines():
            values = re.findall(r"(-?\d+\.\d+)f", line)
            if len(values) == 15:
                runtime.append(tuple(map(float, values[9:])))
        viewer = [tuple(c for pair in uv for c in pair) for _, uv, _, texture in faces if texture]
        self.assertEqual(len(viewer), len(runtime))
        for expected, actual in zip(sorted(viewer), sorted(runtime)):
            for a, b in zip(expected, actual):
                self.assertAlmostEqual(a, b, delta=1e-6)

    def test_dethrace_gt_faces_outward(self):
        path = bundled_model(Path(__file__).resolve().parents[1] / "build")
        data = path.read_bytes()
        size, = struct.unpack_from("<I", data, 12)
        document = json.loads(data[20:20 + size])
        self.assertFalse(any(item.get("doubleSided") for item in document["materials"]))
        self.assertEqual(len(document["meshes"]), 3)
        points, faces = read_glb(path)

        # Look straight at each side: the nearest face must not be culled.
        for axis, sign in ((2, -1), (2, 1), (0, -1), (0, 1), (1, 1)):
            u, v = (axis + 1) % 3, (axis + 2) % 3
            hits = 0
            for i in range(-19, 20):
                for j in range(-19, 20):
                    target = [0, 0, 0]
                    target[u] = i * .1037 + .0011
                    target[v] = j * .1037 + .0017
                    nearest = None
                    for face, *_ in faces:
                        a, b, c = (points[index] for index in face)
                        area = ((b[u] - a[u]) * (c[v] - a[v]) - (b[v] - a[v]) * (c[u] - a[u]))
                        if abs(area) < 1e-9:
                            continue
                        s = ((target[u] - a[u]) * (c[v] - a[v]) - (target[v] - a[v]) * (c[u] - a[u])) / area
                        t = ((b[u] - a[u]) * (target[v] - a[v]) - (b[v] - a[v]) * (target[u] - a[u])) / area
                        if s < 0 or t < 0 or s + t > 1:
                            continue
                        depth = sign * (a[axis] + s * (b[axis] - a[axis]) + t * (c[axis] - a[axis]))
                        if nearest is None or depth > nearest[0]:
                            nearest = depth, area * sign
                    if nearest:
                        hits += 1
                        self.assertGreater(nearest[1], 0, (axis, sign, target))
            self.assertGreater(hits, 50)

    def test_nested_actor(self):
        def actor(x):
            matrix = struct.pack(">12f", 1, 0, 0, 0, 1, 0, 0, 0, 1, x, 0, 0)
            return chunk(35, b"\1\4node\0") + chunk(43, matrix) + chunk(37)
        self.path.write_bytes(actor(4) + actor(3) + chunk(36, b"wheel\0") + chunk(42) + chunk(0))
        (name, _, matrices), = instances(self.path)
        self.assertEqual(name, b"WHEEL")
        self.assertEqual(transform((1, 0, 0), matrices), (8, 0, 0))

    def test_high_detail_exterior(self):
        self.path.write_text("grid.pix,grid.pix\n1\nlow.pix\n1\nmid.pix\n1\nhigh.pix\n0\n"
                             "0\n0\n1\ncar.mat\n1\ncar.dat\n3\n8,far.act\n0,car.act\n-1,hood.act\n")
        self.assertEqual(car_assets(self.path, "Carmageddon"),
                         ("CAR.ACT", ["HIGH.PIX"], ["CAR.MAT"], ["CAR.DAT"]))

    def test_texture_depth(self):
        try:
            render = renderer(Path("build"))
        except OSError as error:
            self.skipTest(str(error))
        triangles = (Triangle * 2)()
        for i, t in enumerate(triangles):
            for point, (x, y) in zip(t.p, [(0, 0), (4, 0), (0, 4)]):
                point[:3] = x, y, 1-i
            t.width = t.height = 1
            t.pixels = bytes([i+1])
        rgb = ct.create_string_buffer(48)
        palette = bytes(4) + bytes([0, 255, 0, 0, 0, 0, 255, 0]) + bytes(1012)
        self.assertTrue(render(rgb, 4, 4, triangles, 2, palette, 0))
        self.assertGreater(rgb.raw[0], 200)
        self.assertEqual(rgb.raw[1], 0)

        # An HD cutout reveals the indexed triangle underneath.
        triangles[0].rgba = 1
        for alpha, channel in [(0, 1), (255, 2)]:
            triangles[0].pixels = bytes([0, 0, 255, alpha])
            self.assertTrue(render(rgb, 4, 4, triangles, 2, palette, 0))
            self.assertGreater(rgb.raw[channel], 200)
