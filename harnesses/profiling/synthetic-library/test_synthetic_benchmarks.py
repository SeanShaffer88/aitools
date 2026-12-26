#!/usr/bin/env python3
"""Small deterministic smoke tests; timings are never assertions."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=pathlib.Path(__file__).resolve().parent

def run(args, *, timeout=15, env=None):
    return subprocess.run(args,capture_output=True,text=True,timeout=timeout,env=env)

@unittest.skipUnless(sys.platform.startswith("linux"),"Linux-only benchmark")
class Benchmarks(unittest.TestCase):
    def test_catalog_tiny_bounds_cleanup_and_optimized_refusal(self):
        script=str(ROOT/"synthetic_catalog_bench.py")
        with tempfile.TemporaryDirectory(prefix="synthetic-catalog-smoke-") as td:
            env={**os.environ,"TMPDIR":td}
            for count in (256,1):
                args=[] if count==256 else ["--records",str(count),"--trials","1"]
                result=run([sys.executable,"-I","-B",script,*args],env=env)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertIn(f"records={count}",result.stdout)
                self.assertIn("all_invariants_passed=true",result.stdout)
                self.assertEqual(list(pathlib.Path(td).iterdir()),[])
            for flag,invalid in (("--records","0"),("--records","50001"),("--records","-1"),
                                 ("--records","bad"),("--records","1_0"),("--trials","10"),
                                 ("--trials","0"),("--unknown","1")):
                result=run([sys.executable,"-I","-B",script,flag,invalid],env=env)
                self.assertEqual(result.returncode,2)
                self.assertNotIn("all_invariants_passed=true",result.stdout)
            result=run([sys.executable,"-I","-B","-O",script,"--trials","1"],env=env)
            self.assertEqual(result.returncode,1)
            self.assertNotIn("all_invariants_passed=true",result.stdout)
            self.assertEqual(list(pathlib.Path(td).iterdir()),[])

    def test_descriptor_tiny_checksum_bounds(self):
        compiler=shutil.which("g++")
        self.assertIsNotNone(compiler,"Linux g++ C++20 compiler required; use only documented --skip-cpp runner option")
        with tempfile.TemporaryDirectory(prefix="synthetic-bench-test-") as td:
            executable=str(pathlib.Path(td)/"descriptor-bench")
            built=run([compiler,"-std=c++20","-O2","-Wall","-Wextra","-Wpedantic","-Werror",
                       str(ROOT/"synthetic_descriptor_bench.cpp"),"-o",executable],timeout=60)
            self.assertEqual(built.returncode,0,built.stderr)
            for count in (256,1):
                args=[] if count==256 else ["--records",str(count),"--trials","1"]
                result=run([executable,*args])
                self.assertEqual(result.returncode,0,result.stderr)
                lines=result.stdout.splitlines()
                self.assertIn(f"records={count}",lines[0])
                hashes=[line.split(",")[-1] for line in lines if line.startswith("1,")]
                self.assertEqual(len(hashes),4)
                self.assertEqual(len(set(hashes)),1)
                expected=1469598103934665603
                for i in range(count):
                    for offset,length in ((0,64),(128,128),(448,64)):
                        for j in range(offset,offset+length):
                            expected^=(i*29+j*17+(i>>8))&255
                            expected=(expected*1099511628211)&((1<<64)-1)
                self.assertEqual(hashes,[str(expected)]*4)
                self.assertNotIn("truncate_probe",result.stdout)
            for args in (["--records","0"],["--records","50001"],["--records","-1"],["--records","bad"],
                         ["--trials","0"],["--trials","6"],["--records","1","--records","2"],
                         ["--unknown","1"]):
                self.assertEqual(run([executable,*args]).returncode,2)
            self.assertEqual(run([executable,"--help"]).returncode,0)

if __name__=="__main__":
    unittest.main()
