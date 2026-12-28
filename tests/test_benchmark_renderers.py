import shutil
import struct
import tempfile
import unittest
from pathlib import Path

from tools.benchmark_renderers import CAPTURES, read_run, report


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.gl = self.root / "opengl"
        self.gl.mkdir()
        (self.gl / "run.log").write_text("Renderer: OpenGL\n")
        for i in CAPTURES:
            header = struct.pack("<2sI12xii", b"BM", 26, 1280, -720)
            (self.gl / f"frame-{i}.bmp").write_bytes(header)
        frames = ["frame,phase,capture,submit_ms,render_ms,gpu_ms"]
        poses = []
        for i in range(121, 446):
            phase = "race" if i <= 350 else "rewind" if i <= 430 else "resume"
            frames.append(f"{i},{phase},{int(i in CAPTURES)},1.5,2.0,")
            clock = (701 - i if phase == "rewind" else i - 80 if phase == "resume" else i) * 40
            poses.append(f"{i},{int(phase == 'rewind')},{clock}" + ",0" * 25)
        (self.gl / "frames.csv").write_text("\n".join(frames))
        (self.gl / "poses.csv").write_text("\n".join(poses))

    def change(self, name, before, after):
        file = self.gl / name
        original = file.read_text()
        self.assertIn(before, original)
        file.write_text(original.replace(before, after, 1))

    def test_complete_run(self):
        self.assertEqual(len(read_run(self.gl, "1280x720")[1]), 325)

    def test_missing_capture(self):
        self.change("frames.csv", "150,race,1", "150,race,0")
        with self.assertRaisesRegex(ValueError, "capture flag"):
            read_run(self.gl, "1280x720")

    def test_truncated_capture(self):
        (self.gl / "frame-350.bmp").write_bytes(b"BM")
        with self.assertRaisesRegex(ValueError, "Invalid screenshot at 350"):
            read_run(self.gl, "1280x720")

    def test_invalid_timing(self):
        self.change("frames.csv", "1.5,2.0,", "2.5,2.0,")
        with self.assertRaisesRegex(ValueError, "Invalid frame timing"):
            read_run(self.gl, "1280x720")

    def test_wrong_resolution(self):
        with self.assertRaisesRegex(ValueError, "captured"):
            read_run(self.gl, "1920x1080")

    def test_wrong_backend(self):
        self.change("run.log", "OpenGL", "Software")
        with self.assertRaisesRegex(ValueError, "renderer"):
            read_run(self.gl, "1280x720")

    def test_invalid_pose(self):
        self.change("poses.csv", "121,0,4840,0", "121,0,4840,nan")
        with self.assertRaisesRegex(ValueError, "transform"):
            read_run(self.gl, "1280x720")

    def test_no_rewind(self):
        self.change("poses.csv", "429,1,10880", "429,1,10920")
        with self.assertRaisesRegex(ValueError, "did not rewind"):
            read_run(self.gl, "1280x720")

    def test_resume_clock(self):
        self.change("poses.csv", "431,0,14040", "431,0,17240")
        with self.assertRaisesRegex(ValueError, "simulation step"):
            read_run(self.gl, "1280x720")

    def test_different_camera(self):
        cpu = self.root / "software"
        shutil.copytree(self.gl, cpu)
        (cpu / "run.log").write_text("Renderer: Software\n")
        self.change("poses.csv", "321,0,12840,0", "321,0,12840,1")
        with self.assertRaisesRegex(ValueError, "Camera transform component 0 differs at frame 321"):
            report(self.root, "1280x720")
