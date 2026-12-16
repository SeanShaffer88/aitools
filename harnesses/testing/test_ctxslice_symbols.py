"""Synthetic tests for the ctxslice source index."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "testing"))
from ctxslice_symbols import index_source


class IndexTests(unittest.TestCase):
    def test_python_ast(self):
        text = ("from collections import (\n    deque as Queue,\n)\n"
                "@decorator\nasync def run(x: Queue) -> int:\n"
                "    return await helper(x)\n\n"
                "class Worker(Base):\n    def call(self):\n        return run(self.data)\n")
        decls, imports = index_source("task.py", text)
        self.assertEqual([x["name"] for x in decls], ["run", "Worker", "call"])
        self.assertEqual(decls[0]["start_line"], 4)
        self.assertEqual(decls[0]["end_line"], 6)
        self.assertIn("async def run", decls[0]["signature"])
        self.assertIn("helper", decls[0]["refs"])
        self.assertEqual(imports, [{"start_line": 1, "end_line": 3, "names": ["Queue"]}])

    def test_rust_braces_comments_raw_strings_and_reference(self):
        text = (
            "use crate::{Helper, other as alias};\n"
            "/* outer /* fn fake() {} */ end */\n"
            "#[inline]\n"
            "pub async fn run<'a>(x: &'a Helper) {\n"
            '    let text = r##"fn fake() { /* */ }"##;\n'
            "    let ch = '}'; // fn fake2() {}\n"
            "    alias(x);\n"
            "}\n"
            "pub struct Helper { n: usize }\n"
            "macro_rules! fixtures { () => { fn fake3() {} }; }\n"
        )
        decls, imports = index_source("task.rs", text)
        self.assertEqual([x["name"] for x in decls], ["run", "Helper"])
        self.assertEqual((decls[0]["start_line"], decls[0]["end_line"]), (3, 8))
        self.assertIn("Helper", decls[0]["refs"])
        self.assertIn("alias", decls[0]["refs"])
        self.assertIn("Helper", imports[0]["names"])

    def test_rust_types_and_impls(self):
        src = ("pub trait Runner {\n    fn run(&self) -> Result<(), Error>;\n}\n"
               "enum Error { Busy }\n"
               "impl Runner for State { fn run(&self) -> Result<(), Error> { Ok(()) } }\n")
        decls, _ = index_source("worker.rs", src)
        self.assertEqual([x["name"] for x in decls], ["Runner", "run", "Error", "run"])
        self.assertEqual(decls[-1]["end_line"], 5)

    def test_unknown_and_broken_source(self):
        self.assertEqual(index_source("unsupported.c", "int main() {}"), ([], []))
        self.assertEqual(index_source("broken.py", "def bad("), ([], []))
        self.assertEqual(index_source("broken.rs", "fn bad() {"), ([], []))


if __name__ == "__main__":
    unittest.main()
