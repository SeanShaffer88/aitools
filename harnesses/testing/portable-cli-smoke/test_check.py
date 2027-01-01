"""Synthetic tests of the harness boundary, not product compatibility."""
import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location("portable_cli_smoke",Path(__file__).with_name("check.py"))
check=importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class Contract(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_missing_and_invalid_pin(self):
        with self.assertRaises(check.Held):
            check.executable("duckdb",self.root/"missing.exe","not-a-hash")
        with self.assertRaises(FileNotFoundError):
            check.executable("duckdb",self.root/"missing.exe",check.REVIEWED["duckdb"][1])

    def test_wrong_pin_and_relative_path(self):
        p=self.root/"test.exe"
        p.write_bytes(b"not executable")
        if os.name!="nt":
            p.chmod(0o700)
        with self.assertRaises(check.Held):
            check.executable("duckdb",p,check.REVIEWED["duckdb"][1])
        with self.assertRaises(check.Held):
            check.executable("duckdb",Path("test.exe"),check.REVIEWED["duckdb"][1])

    def test_unreviewed_matching_binary_refused_before_scratch(self):
        p=self.root/"unrelated.exe"
        p.write_bytes(b"arbitrary bytes")
        scratch=self.root/"scratch"
        with self.assertRaises(check.Held):
            check.executable("fq",p,hashlib.sha256(p.read_bytes()).hexdigest())
        with self.assertRaises(check.Held):
            check.qualify("fq",p,hashlib.sha256(p.read_bytes()).hexdigest(),scratch)
        self.assertFalse(scratch.exists())

    def test_snapshot_enumeration_error_refused(self):
        def fail_walk(_root, *, followlinks, onerror):
            self.assertFalse(followlinks)
            onerror(OSError("synthetic enumeration denial"))
            return iter(())
        with patch.object(check.os,"walk",side_effect=fail_walk):
            with self.assertRaises(check.Held):
                check.snapshot(self.root)

    def test_existing_scratch_and_relative_scratch(self):
        with self.assertRaises(check.Held):
            check.fresh_scratch(self.root)
        with self.assertRaises(check.Held):
            check.fresh_scratch(Path("relative"))
        with self.assertRaises(check.Held):
            check.fresh_scratch(self.root/".."/"outside")
        self.assertEqual(list(self.root.iterdir()),[])

    def test_hardlink_refused(self):
        p=self.root/"item.exe"
        p.write_bytes(b"fixture")
        try:
            os.link(p,self.root/"alias.exe")
        except OSError:
            self.skipTest("hardlinks unavailable")
        with self.assertRaises(check.Held):
            check.digest(p)

    def test_link_refused(self):
        p=self.root/"target"
        p.write_bytes(b"fixture")
        q=self.root/"link"
        try:
            q.symlink_to(p)
        except OSError:
            self.skipTest("symlink creation unavailable")
        with self.assertRaises(check.Held):
            check.digest(q)

    def test_png_independent_crc(self):
        good,errors=check.png_metadata(check.rgba_png())
        bad,corrupt=check.png_metadata(check.rgba_png(True))
        self.assertEqual(errors,[])
        self.assertEqual(corrupt,["IDAT"])
        self.assertEqual((good["width"],good["height"]),(1,1))
        self.assertNotEqual(good["chunks"][1]["crc"],bad["chunks"][1]["crc"])
        with self.assertRaises(check.Held):
            check.png_metadata(check.rgba_png()[:-1])

    def test_process_boundary(self):
        # Known Python interpreter, inert fixed commands, no arbitrary caller args.
        env=check.private_env(self.root)
        code,out,err,_=check.run_fixed(Path(sys.executable),["-c","print('fixed')"],cwd=self.root,env=env,deadline=5,cap=1024)
        self.assertEqual((code,out.strip(),err),(0,b"fixed",b""))
        with self.assertRaises(check.Held):
            check.run_fixed(Path(sys.executable),["-c","print('x'*4096)"],cwd=self.root,env=env,deadline=5,cap=1024)
        with self.assertRaises(check.Held):
            check.run_fixed(Path(sys.executable),["-c","import time;time.sleep(2)"],cwd=self.root,env=env,deadline=.1,cap=1024)

    def test_unknown_tool_refused_before_scratch(self):
        path=self.root/"scratch"
        with self.assertRaises(check.Held):
            check.qualify("unsupported",self.root/"missing","0"*64,path)
        self.assertFalse(path.exists())


if __name__=="__main__":
    unittest.main()