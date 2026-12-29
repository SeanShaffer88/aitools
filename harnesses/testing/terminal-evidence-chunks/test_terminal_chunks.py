"""Synthetic only; no guest, actual logs, application or network."""
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_chunks import (MAX_BYTES, MAX_TRANSCRIPT, encode, leaf, read_held,
                             recover, recover_file, safe_root, sha)

NAME = "sample.bin"
RAW = b"synthetic\x00\xff\r\n" * 19
PIN = sha(RAW)


class ProtocolTests(unittest.TestCase):
    def test_roundtrip_and_boundary(self):
        for raw in (b"x", b"xy", RAW, bytes(range(256))*32):
            text = encode(raw, NAME, sha(raw))
            self.assertEqual(recover(text.encode("ascii"), NAME, sha(raw)), raw)
            self.assertEqual(recover(text.replace("\n", "\r\n").encode(), NAME, sha(raw)), raw)
            self.assertEqual(recover(text.rstrip("\n").encode(), NAME, sha(raw)), raw)

    def test_order_count_and_truncation(self):
        lines = encode(RAW, NAME, PIN).splitlines()
        for changed in (lines[:5]+lines[6:], lines[:6]+lines[5:],
                        lines[:5]+[lines[6], lines[5]]+lines[7:],
                        lines[:5]+[lines[5][:-1]]+lines[6:],
                        lines[:-1], lines+[""], ["unexpected"]+lines):
            with self.subTest(changed=changed[:2]):
                with self.assertRaises(ValueError):
                    recover(("\n".join(changed)+"\n").encode(), NAME, PIN)

    def test_wrong_hash_name_size_and_padding(self):
        text = encode(RAW, NAME, PIN)
        for name, pin, candidate in (
            ("wrong.bin", PIN, text), (NAME, sha(b"not same"), text),
            (NAME, PIN, text.replace("EVIDENCE_BYTES ", "EVIDENCE_BYTES 0")),
            (NAME, PIN, text.replace("EVIDENCE_B64 ", "EVIDENCE_B64 0")),
            (NAME, PIN, text.replace("EVIDENCE_END", "EVIDENCE_STOP")),
            (NAME, PIN, text.replace("\n", "\r", 1)),
            (NAME, PIN, text.replace("\n", "\r\n", 1)),
            (NAME, PIN, text.replace("C001/", "C000/")),
        ):
            with self.assertRaises(ValueError):
                recover(candidate.encode(), name, pin)
        one=encode(b"x", NAME, sha(b"x"))
        with self.assertRaises(ValueError):
            recover(one.replace("eA==", "eB==").encode(), NAME, sha(b"x"))

    def test_caps_and_filename_escapes(self):
        for name in ("../x", "x/y", "x\\y", "c:x", "aux.txt", "com1.bin",
                     ".hidden", "name.", "UPPER", "", "a"*65):
            with self.assertRaises(ValueError):
                leaf(name)
        for raw in (b"", b"x"*(MAX_BYTES+1)):
            with self.assertRaises(ValueError):
                encode(raw, NAME, sha(raw))
        for raw in (b"\xff", b"x"*(MAX_TRANSCRIPT+1), b""):
            with self.assertRaises(ValueError):
                recover(raw, NAME, PIN)

    def test_pin_independent_and_nonzero(self):
        for pin in ("0"*64, "f"*64, "short"):
            with self.assertRaises(ValueError):
                encode(RAW, NAME, pin)


class LocalTests(unittest.TestCase):
    def test_root_guards_refuse_before_remote_probe(self):
        for root in ("relative", r"\\server\share", r"\\?\C:\other", Path.cwd().anchor):
            with self.assertRaises(ValueError):
                safe_root(root)
    def test_recover_creates_only_exact_leaf_no_overwrite(self):
        with tempfile.TemporaryDirectory() as work:
            root=safe_root(work)
            transcript=root/"terminal.txt"
            content=encode(RAW, NAME, PIN).encode()
            transcript.write_bytes(content)
            recover_file(root, transcript.name, NAME, PIN)
            self.assertEqual((root/NAME).read_bytes(), RAW)
            self.assertEqual(transcript.read_bytes(), content)
            with self.assertRaises(FileExistsError):
                recover_file(root, transcript.name, NAME, PIN)
            self.assertEqual((root/NAME).read_bytes(), RAW)

    def test_refusals_never_write(self):
        with tempfile.TemporaryDirectory() as work:
            root=safe_root(work)
            (root/"terminal.txt").write_bytes(b"malformed")
            with self.assertRaises(ValueError):
                recover_file(root, "terminal.txt", NAME, PIN)
            with self.assertRaises(ValueError):
                recover_file(root, "terminal.txt", "terminal.txt", PIN)
            self.assertEqual(list(root.iterdir()), [root/"terminal.txt"])

    def test_hardlink_refusal(self):
        with tempfile.TemporaryDirectory() as work:
            root=safe_root(work)
            original=root/"original.bin"
            original.write_bytes(RAW)
            hard=root/"hard.bin"
            os.link(original, hard)
            with self.assertRaises(ValueError):
                read_held(root, hard.name, MAX_BYTES)
    def test_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as work:
            root=safe_root(work)
            original=root/"original.bin"
            original.write_bytes(RAW)
            link=root/"link.bin"
            try:
                link.symlink_to(original)
            except OSError:
                self.skipTest("Symbolic-link creation is unavailable.")
            with self.assertRaises(ValueError):
                read_held(root, link.name, MAX_BYTES)

    @unittest.skipUnless(os.name == "nt", "Windows exporter only")
    def test_windows_exporter_matches_python_protocol(self):
        powershell=shutil.which("powershell.exe")
        if not powershell:
            self.skipTest("Windows PowerShell unavailable.")
        runner=Path(__file__).with_name("Show-SyntheticEvidence.ps1")
        with tempfile.TemporaryDirectory() as work:
            root=safe_root(work)
            # Hosted TEMP can have a valid DOS alias or noncanonical spelling.
            # Resolve only this already admitted ordinary synthetic folder,
            # recheck scope, and verify it is still the originally owned root.
            canonical=safe_root(str(root.resolve(strict=True)))
            self.assertTrue(root.samefile(canonical))
            (canonical/NAME).write_bytes(RAW)
            # Process-local policy for this exact checked-in inert fixture only;
            # no persistent policy change or fallback if policy still refuses.
            args=[powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                  "-File", str(runner),
                  "-Root", str(canonical), "-Name", NAME, "-Sha256", PIN, "-Synthetic"]
            good=subprocess.run(args, capture_output=True, timeout=10)
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertEqual(recover(good.stdout, NAME, PIN), RAW)
            args[args.index("-Sha256")+1]="f"*64
            bad=subprocess.run(args, capture_output=True, timeout=10)
            self.assertNotEqual(bad.returncode, 0)
            self.assertNotIn(b"EVIDENCE_FILE ", bad.stdout)

    def test_cli_refuses_without_scope_and_uses_independent_pin(self):
        runner=Path(__file__).with_name("terminal_chunks.py")
        with tempfile.TemporaryDirectory() as work:
            root=safe_root(work)
            (root/NAME).write_bytes(RAW)
            args=[sys.executable, "-I", "-B", str(runner), "emit", "--root", work,
                  "--name", NAME, "--sha256", PIN]
            refused=subprocess.run(args, capture_output=True, timeout=5)
            self.assertNotEqual(refused.returncode, 0)
            success=subprocess.run(args+["--synthetic"], capture_output=True, timeout=5)
            self.assertEqual(success.returncode, 0, success.stderr)
            self.assertEqual(recover(success.stdout, NAME, PIN), RAW)
            receive=root/"receiver"
            receive.mkdir()
            (receive/"terminal.txt").write_bytes(success.stdout)
            restore=[sys.executable, "-I", "-B", str(runner), "recover", "--root", str(receive),
                     "--transcript", "terminal.txt", "--name", NAME, "--sha256", PIN, "--synthetic"]
            recovered=subprocess.run(restore, capture_output=True, timeout=5)
            self.assertEqual(recovered.returncode, 0, recovered.stderr)
            self.assertEqual((receive/NAME).read_bytes(), RAW)
            self.assertNotEqual(subprocess.run(restore, capture_output=True, timeout=5).returncode, 0)
            self.assertEqual((receive/NAME).read_bytes(), RAW)


if __name__ == "__main__":
    unittest.main()
