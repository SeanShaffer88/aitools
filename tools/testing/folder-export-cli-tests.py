"""Synthetic CLI integration tests. Set FOLDER_DUMP_SCRIPT to the app path."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

APP = None

class FolderDumpTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="folder-dump-test-")
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name)
        self.source = self.base / "source"
        self.source.mkdir()
        self.report = self.base / "report.txt"

    def run_dump(self, *options, expected=0, output=None):
        result = subprocess.run(
            [sys.executable, str(APP), str(self.source), "-o", str(output or self.report), *options],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def put(self, relative, text, encoding="utf-8"):
        p = self.source / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding=encoding)
        return p

    def test_content_encodings_and_relative_names(self):
        self.put("sub/report.txt", "non-ASCII: caf\u00e9")
        self.put("wide.txt", "UTF-16 marker \u2603", "utf-16")
        self.run_dump()
        text = self.report.read_text(encoding="utf-8")
        self.assertIn("sub", text)
        self.assertIn("report.txt", text)
        self.assertIn("non-ASCII: caf\u00e9", text)
        self.assertIn("UTF-16 marker \u2603", text)
        self.assertNotIn(str(self.base), text)

    def test_private_names_do_not_appear(self):
        for name in (".git/history.txt", ".env.local", ".ssh/identity.txt"):
            self.put(name, "Synthetic secret sentinel")
        self.put("normal.txt", "public text")
        self.run_dump()
        text = self.report.read_text(encoding="utf-8")
        self.assertIn("public text", text)
        for hidden in (".git", ".env.local", ".ssh", "Synthetic secret sentinel"):
            self.assertNotIn(hidden, text)

    def test_binary_and_large_files_are_skipped(self):
        (self.source / "binary.txt").write_bytes(b"\0\xff\x01\x80")
        self.put("large.txt", "large sentinel" * 100)
        self.run_dump("--max-file-bytes", "128")
        text = self.report.read_text(encoding="utf-8")
        self.assertIn("binary.txt", text)
        self.assertIn("large.txt", text)
        self.assertNotIn("large sentinel", text)
        self.assertGreaterEqual(text.lower().count("skip"), 2)

    def test_tree_only_markdown(self):
        self.put("visible.txt", "unlisted content sentinel")
        output = self.base / "report.md"
        self.run_dump("--tree-only", output=output)
        text = output.read_text(encoding="utf-8")
        self.assertIn("visible.txt", text)
        self.assertNotIn("unlisted content sentinel", text)

    def test_refuses_existing_and_internal_output(self):
        self.report.write_bytes(b"existing report sentinel")
        self.run_dump(expected=1)
        self.assertEqual(self.report.read_bytes(), b"existing report sentinel")
        inside = self.source / "report.txt"
        self.run_dump(expected=1, output=inside)
        self.assertFalse(inside.exists())

    def test_bounds_output(self):
        self.put("verbose.txt", "some output\n" * 2000)
        self.run_dump("--max-output-bytes", "1024")
        data = self.report.read_bytes()
        self.assertLessEqual(len(data), 1024)
        self.assertIn("limit reached", data.decode("utf-8").lower())

    def test_bounds_entries(self):
        for i in range(12):
            self.put(f"item{i:02d}.txt", "text")
        self.run_dump("--max-entries", "3")
        text = self.report.read_text(encoding="utf-8")
        self.assertIn("limit reached", text.lower())
        self.assertLessEqual(sum(f"item{i:02d}.txt" in text for i in range(12)), 3)

    def test_links_do_not_expose_external_content(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "outside.txt").write_text("external sentinel", encoding="utf-8")
        link = self.source / "linked"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"Directory symbolic link unavailable: {error}")
        self.run_dump()
        text = self.report.read_text(encoding="utf-8")
        self.assertNotIn("outside.txt", text)
        self.assertNotIn("external sentinel", text)

    @unittest.skipUnless(os.name == "nt", "Windows junction fixture")
    def test_junction_does_not_expose_external_content(self):
        outside = self.base / "junction-target"
        outside.mkdir()
        (outside / "private.txt").write_text("junction-only sentinel", encoding="utf-8")
        link = self.source / "junction"
        command = ("$ErrorActionPreference='Stop'; "
                   "New-Item -ItemType Junction -Path $env:DUMP_TEST_LINK "
                   "-Target $env:DUMP_TEST_TARGET | Out-Null")
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-Command", command],
            env=dict(os.environ, DUMP_TEST_LINK=str(link), DUMP_TEST_TARGET=str(outside)),
            capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        try:
            self.run_dump()
            text = self.report.read_text(encoding="utf-8")
            self.assertNotIn("private.txt", text)
            self.assertNotIn("junction-only sentinel", text)
        finally:
            # On Windows rmdir removes the owned junction, not the target.
            link.rmdir()

    def test_cli_argument_validation(self):
        self.run_dump("--max-entries", "not-a-number", expected=2)
        self.assertFalse(self.report.exists())

if __name__ == "__main__":
    if any(option in sys.argv[1:] for option in ("-h", "--help")):
        print("Set FOLDER_DUMP_SCRIPT to a trusted target Python script before running tests.")
        unittest.main()
    target = os.environ.get("FOLDER_DUMP_SCRIPT")
    if not target:
        sys.exit("Set FOLDER_DUMP_SCRIPT to a trusted target Python script.")
    APP = Path(target).expanduser().resolve()
    if not APP.is_file() or APP.suffix.lower() != ".py":
        sys.exit("FOLDER_DUMP_SCRIPT must identify an existing Python file.")
    unittest.main()
