"""Headless tests for the managed launch entry point (no original assets needed)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import launcher


class RecompLauncherTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.source = self.root / "Own game with spaces"
        self.data = self.root / "Managed data"
        self.install = self.root / "Installed package"
        self.install.mkdir()
        self.binary = launcher.game_executable(self.install)
        self.binary.touch()
        (self.source / "DATA/RACES").mkdir(parents=True)
        (self.source / "DATA/GENERAL.TXT").write_text("synthetic marker")
        (self.source / "MUSIC").mkdir()
        (self.source / "MUSIC/Track02.ogg").write_bytes(b"synthetic marker")
        (self.source / "unrelated.txt").write_text("not game data")
        (self.source / "SAVEGAME").mkdir()
        (self.source / "SAVEGAME/SAVE0").write_bytes(b"original save")

    def test_import_keeps_original_and_progress(self):
        target = launcher.recomp_campaign(self.source, self.data)
        self.assertEqual(target.parent, self.data)
        self.assertEqual((target / "DATA/GENERAL.TXT").read_text(), "synthetic marker")
        self.assertTrue((target / "MUSIC/Track02.ogg").is_file())
        self.assertFalse((target / "unrelated.txt").exists())
        self.assertTrue((target / "SAVEGAME").is_dir())
        self.assertFalse((target / "SAVEGAME/SAVE0").exists())
        (target / "SAVEGAME/SAVE0").write_bytes(b"managed save")
        (target / "DATA/GENERAL.TXT").write_text("changed in managed copy")
        self.assertEqual(launcher.recomp_campaign(self.source, self.data), target)
        self.assertEqual((target / "SAVEGAME/SAVE0").read_bytes(), b"managed save")
        self.assertEqual((self.source / "DATA/GENERAL.TXT").read_text(), "synthetic marker")
        self.assertEqual((self.source / "SAVEGAME/SAVE0").read_bytes(), b"original save")

    def test_repair_existing_campaign_missing_save_directory(self):
        target = launcher.recomp_campaign(self.source, self.data)
        (target / "SAVEGAME").rmdir()  # Simulate the v0.12.3 import layout.
        self.assertEqual(launcher.recomp_campaign(self.source, self.data), target)
        (target / "SAVEGAME/SAVE1").write_bytes(b"new save")
        self.assertEqual(launcher.recomp_campaign(self.source, self.data), target)
        self.assertEqual((target / "SAVEGAME/SAVE1").read_bytes(), b"new save")
        self.assertEqual((self.source / "SAVEGAME/SAVE0").read_bytes(), b"original save")
        self.assertFalse((self.source / "SAVEGAME/SAVE1").exists())

    @unittest.skipIf(sys.platform == "win32", "symlink creation may require Windows privileges")
    def test_reject_save_directory_link(self):
        target = launcher.recomp_campaign(self.source, self.data)
        (target / "SAVEGAME").rmdir()
        (target / "SAVEGAME").symlink_to(self.source / "SAVEGAME", target_is_directory=True)
        with self.assertRaises(ValueError):
            launcher.recomp_campaign(self.source, self.data)
        self.assertEqual((self.source / "SAVEGAME/SAVE0").read_bytes(), b"original save")

    def test_splat_and_invalid_input(self):
        base = launcher.recomp_campaign(self.source, self.data)
        (self.source / "DATA/RACES/CASTLE.TXT").touch()
        splat = launcher.recomp_campaign(self.source, self.data)
        self.assertNotEqual(base, splat)
        with self.assertRaises(ValueError):
            launcher.recomp_campaign(self.root / "not a game", self.data)
        with self.assertRaises(ValueError):
            launcher.recomp_campaign(self.source, self.source / "managed")

    def test_failed_import_is_not_reused(self):
        with patch.object(launcher.shutil, "copytree", side_effect=OSError("copy failed")):
            with self.assertRaises(OSError):
                launcher.recomp_campaign(self.source, self.data)
        self.assertEqual(list(self.data.iterdir()), [])
        self.assertTrue(launcher.recomp_campaign(self.source, self.data).is_dir())

    def test_managed_config_and_campaign_start(self):
        with patch.dict(os.environ, {"RECOMPLAUNCHER_DATA": str(self.data)}), \
                patch.object(launcher.subprocess, "call", return_value=7) as run:
            self.assertEqual(launcher.config_path(), self.data / "dethrace.ini")
            result = launcher.recomp_play(self.install, [f"--recomp-game={self.source}"])
            self.assertEqual(result, 7)
            staged = launcher.recomp_campaign(self.source, self.data)
            run.assert_called_once_with([str(self.binary), "--dir", str(staged)], cwd=self.install)

    def test_asset_free_start_and_missing_environment(self):
        with patch.dict(os.environ, {"RECOMPLAUNCHER_DATA": str(self.data)}), \
                patch.object(launcher.subprocess, "call", return_value=0) as run:
            self.assertEqual(launcher.recomp_play(self.install, ["--test"]), 0)
            run.assert_called_once_with([str(self.binary), "--circuit", "--map", "oval", "--test"],
                                        cwd=self.install)
        with patch.dict(os.environ, {"RECOMPLAUNCHER_DATA": ""}):
            self.assertNotEqual(launcher.config_path(), self.data / "dethrace.ini")
            with self.assertRaises(ValueError):
                launcher.recomp_play(self.install, [])

    @unittest.skipIf(sys.platform == "win32", "Unix stub executable for the CLI process test")
    def test_actual_launcher_cli_with_stub(self):
        script = self.install / "launcher.py"
        shutil.copyfile(Path(launcher.__file__), script)
        self.binary.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "Path(os.environ['RECOMPLAUNCHER_DATA'], 'argv.json').write_text(json.dumps(sys.argv[1:]))\n"
            "sys.exit(9)\n"
        )
        self.binary.chmod(0o755)
        self.data.mkdir()
        completed = subprocess.run(
            [sys.executable, str(script), "--recomp-play", f"--recomp-game={self.source}"],
            env={**os.environ, "RECOMPLAUNCHER_DATA": str(self.data)}, timeout=10,
        )
        self.assertEqual(completed.returncode, 9)
        args = json.loads((self.data / "argv.json").read_text())
        self.assertEqual(args, ["--dir", str(launcher.recomp_campaign(self.source, self.data))])

    def test_frozen_linux_child_restores_library_path(self):
        with patch.object(launcher.sys, "platform", "linux"), \
                patch.object(launcher.sys, "frozen", True, create=True), \
                patch.dict(os.environ, {"LD_LIBRARY_PATH": "/private/pyinstaller", "LD_LIBRARY_PATH_ORIG": "/user/lib"}):
            self.assertEqual(launcher.game_process_options()["env"]["LD_LIBRARY_PATH"], "/user/lib")
            self.assertEqual(os.environ["LD_LIBRARY_PATH"], "/private/pyinstaller")
            with patch.dict(os.environ, clear=True, values={"LD_LIBRARY_PATH": "/private/pyinstaller"}):
                self.assertNotIn("LD_LIBRARY_PATH", launcher.game_process_options()["env"])

    def test_manifest_points_to_packaged_entry_point(self):
        manifest = json.loads((Path(__file__).resolve().parents[1] / "recomplauncher.json").read_text())
        self.assertEqual(manifest["repo"], "Julioevm/Dethrace-Overdrive")
        self.assertEqual(manifest["start"]["program"], ["dethrace-launcher.exe", "dethrace-launcher"])
        self.assertEqual(manifest["start"]["args"], ["--recomp-play", "--recomp-game={input:game}"])
        self.assertEqual(manifest["config"][0]["file"][0]["path"], "{data}/dethrace.ini")
