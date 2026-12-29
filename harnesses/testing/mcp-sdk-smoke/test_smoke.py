"""Pure receipt-shape and admission regression tests; no SDK dependency."""
import contextlib
import io
import json
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
import tempfile
import sys
from unittest.mock import patch

m = runpy.run_path(str(Path(__file__).with_name("smoke.py")))


def response(text='{"id":"synthetic"}', structured=None, error=False):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)],
                           structuredContent=structured, isError=error)


class Smoke(unittest.TestCase):
    def test_text_only_and_structured(self):
        self.assertEqual(m["parse_result"](response(), structured=False), {"id": "synthetic"})
        self.assertEqual(m["parse_result"](response(structured={"id": "synthetic"}), structured=True),
                         {"id": "synthetic"})

    def test_missing_and_mismatched_structured_result(self):
        for data in (None, {"id": "different"}):
            with self.subTest(data=data), self.assertRaises(m["CheckFailed"]):
                m["parse_result"](response(structured=data), structured=True)

    def test_wrong_content_shape(self):
        for result in (SimpleNamespace(content=[], isError=False),
                       SimpleNamespace(content=[SimpleNamespace(type="image")], isError=False)):
            with self.subTest(result=result), self.assertRaises(m["CheckFailed"]):
                m["parse_result"](result, structured=False)

    def test_error_status_must_match(self):
        with self.assertRaises(m["CheckFailed"]):
            m["parse_result"](response(error=True), structured=False)
        self.assertEqual(m["parse_result"](response(error=True), structured=False, error=True),
                         {"id": "synthetic"})

    def test_json_requires_object(self):
        with self.assertRaises(m["CheckFailed"]):
            m["parse_result"](response(text="[]"), structured=False)
        with self.assertRaises(json.JSONDecodeError):
            m["parse_result"](response(text="not json"), structured=False)

    def test_duplicate_nonfinite_and_type_mismatch_are_not_a_pass(self):
        for raw in ('{"id":1,"id":2}', '{"id":NaN}', '{"id":Infinity}', '{"id":1e999}'):
            with self.subTest(raw=raw), self.assertRaises(m["CheckFailed"]):
                m["parse_result"](response(text=raw), structured=False)
        for raw, structured in (('{"id":true}', {"id": 1}), ('{"id":1}', {"id": 1.0})):
            with self.subTest(raw=raw), self.assertRaises(m["CheckFailed"]):
                m["parse_result"](response(text=raw, structured=structured), structured=True)

    def test_explicit_scratch_core_refuses_nonlocal_before_ancestor_probe(self):
        core = m["filetype_core"]()
        g = m["scratch_parent"].__globals__
        with patch.dict(g, {"filetype_core": lambda: core}), \
                patch.object(core, "local_fixed_drive", side_effect=core.Refused("LOCAL_FIXED_DRIVE_REQUIRED")) as drive, \
                patch.object(core.ARCHIVE, "ancestors") as probe:
            with self.assertRaisesRegex(m["CheckFailed"], "scratch_parent_not_fixed_local_drive"):
                m["scratch_parent"](str(m["ROOT"]))
            drive.assert_called_once()
            probe.assert_not_called()
        with patch.dict(g, {"filetype_core": lambda: core}), \
                patch.object(core, "local_fixed_drive") as drive, \
                patch.object(core.ARCHIVE, "ancestors") as probe:
            for path in (r"\\synthetic.invalid\share\scratch", r"\\?\C:\synthetic"):
                with self.subTest(path=path), self.assertRaises(m["CheckFailed"]):
                    m["scratch_parent"](path)
            drive.assert_not_called()
            probe.assert_not_called()

    def test_owned_empty_child_removes_only_verified_empty_directory(self):
        core = m["filetype_core"]()
        parent = Path(tempfile.mkdtemp(prefix="sdk-smoke-test-")).resolve()
        try:
            with m["owned_empty_child"](parent, core) as child:
                self.assertTrue(child.is_dir())
            self.assertFalse(child.exists())
            self.assertEqual(list(parent.iterdir()), [])
        finally:
            parent.rmdir()

    def test_unexpected_contents_and_ambiguous_identity_are_preserved(self):
        core = m["filetype_core"]()
        parent = Path(tempfile.mkdtemp(prefix="sdk-smoke-test-")).resolve()
        try:
            with self.assertRaisesRegex(m["CheckFailed"], "scratch_cleanup_refused"):
                with m["owned_empty_child"](parent, core) as child:
                    marker = child / "synthetic.txt"
                    marker.write_bytes(b"never recursively delete")
            self.assertEqual(marker.read_bytes(), b"never recursively delete")
            marker.unlink()
            child.rmdir()
            cm = m["owned_empty_child"](parent, core)
            child = cm.__enter__()
            with patch.object(core, "identity_check", side_effect=core.Refused("DIRECTORY_CHANGED")):
                with self.assertRaisesRegex(m["CheckFailed"], "scratch_cleanup_refused"):
                    cm.__exit__(None, None, None)
            self.assertTrue(child.is_dir())
            child.rmdir()
        finally:
            for p in parent.iterdir():
                if p.is_dir() and not list(p.iterdir()):
                    p.rmdir()
            parent.rmdir()

    def test_admission_refuses_relative_home_and_repo(self):
        for path in (".", str(Path.home()), str(m["ROOT"])):
            with self.subTest(path=path), self.assertRaises(m["CheckFailed"]):
                m["scratch_parent"](path)

    def test_missing_sdk_is_not_a_pass(self):
        stream = io.StringIO()
        with patch("importlib.metadata.version", side_effect=m["importlib"].metadata.PackageNotFoundError), \
                contextlib.redirect_stdout(stream):
            self.assertEqual(m["main"]([]), 2)
        self.assertEqual(json.loads(stream.getvalue()), {"status": "not-run", "reason": "mcp_sdk_unavailable"})

    def test_toolbox_unavailable_parent_is_not_run_before_creation(self):
        g = m["main"].__globals__
        stream = io.StringIO()
        with patch("importlib.metadata.version", return_value="synthetic"), \
                patch.dict(sys.modules, {"mcp": SimpleNamespace()}), \
                patch.dict(g, {"toolbox_parent": lambda _: (_ for _ in ()).throw(m["CheckFailed"]("toolbox_scratch_unavailable"))}), \
                patch("tempfile.mkdtemp") as create, contextlib.redirect_stdout(stream):
            self.assertEqual(m["main"]([]), 2)
        create.assert_not_called()
        self.assertEqual(json.loads(stream.getvalue()), {"status":"not-run","reason":"toolbox_scratch_unavailable"})

    def test_wrapped_error_does_not_expose_raw_details(self):
        nested = ExceptionGroup("private detail", [RuntimeError("private path")])
        self.assertEqual(m["failure_label"](nested), "RuntimeError")
        fixed = ExceptionGroup("private detail", [m["CheckFailed"]("unexpected_tool_status")])
        self.assertEqual(m["failure_label"](fixed), "unexpected_tool_status")


if __name__ == "__main__":
    unittest.main()
