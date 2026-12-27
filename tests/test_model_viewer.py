import struct
import tempfile
import unittest
from pathlib import Path

import ctypes as ct

from tools.model_viewer import centered, renderer, Triangle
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
