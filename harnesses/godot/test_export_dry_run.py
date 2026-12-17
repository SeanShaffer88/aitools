"""Verify Godot Bash export dry-runs do not create output paths or run Godot."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.name == "posix", "Bash export tools are exercised on POSIX")
class ExportDryRun(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        (self.project / "project.godot").write_text("config_version=5\n", encoding="utf-8")
        (self.project / "export_presets.cfg").write_text(
            '[preset.0]\nname="Android"\nplatform="Android"\n', encoding="utf-8"
        )
        self.godot = self.root / "godot"
        self.godot.write_text("#!/bin/sh\necho SHOULD_NOT_RUN >&2\nexit 99\n", encoding="utf-8")
        self.godot.chmod(0o755)

    def run_tool(self, tool, output):
        return subprocess.run(
            ["bash", str(ROOT / "tools/godot" / tool), "--project", str(self.project),
             "--out" if tool == "export-all-presets.sh" else "--output", str(output),
             "--godot", str(self.godot), "--dry-run"],
            cwd=self.root, capture_output=True, text=True, timeout=10, check=False,
        )

    def test_single_android_export_dry_run_does_not_create_output_dir(self):
        output = self.root / "not-created" / "game.apk"
        result = self.run_tool("export-android.sh", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[dry-run]", result.stdout)
        self.assertFalse(output.parent.exists())
        self.assertNotIn("SHOULD_NOT_RUN", result.stderr)

    def test_all_presets_dry_run_does_not_create_output_dir(self):
        output = self.root / "exports"
        result = self.run_tool("export-all-presets.sh", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[dry-run]", result.stdout)
        self.assertFalse(output.exists())
        self.assertNotIn("SHOULD_NOT_RUN", result.stderr)


@unittest.skipUnless(os.name == "nt" and shutil.which("pwsh"), "PowerShell dry-run is Windows-only")
class PowerShellExportDryRun(unittest.TestCase):
    def test_android_export_whatif_does_not_create_output_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "project"
            project.mkdir()
            (project / "project.godot").write_text("config_version=5\n", encoding="utf-8")
            fake_godot = root / "fake-godot.cmd"
            fake_godot.write_text("@echo off\r\necho SHOULD_NOT_RUN\r\nexit /b 99\r\n", encoding="ascii")
            output = root / "not-created" / "game.apk"
            script = ROOT / "tools/godot/export-android.ps1"
            result = subprocess.run(
                ["pwsh", "-NoProfile", "-File", str(script), "-ProjectDir", str(project),
                 "-Output", str(output), "-Godot", str(fake_godot), "-WhatIf"],
                cwd=root, capture_output=True, text=True, timeout=15, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("What if:", result.stdout)
            self.assertFalse(output.parent.exists())
            self.assertNotIn("SHOULD_NOT_RUN", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
