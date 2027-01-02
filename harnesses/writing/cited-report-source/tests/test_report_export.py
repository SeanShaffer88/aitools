# SPDX-License-Identifier: MIT
import os
import ast
import json
import html
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import report_export as r


def specimen():
    return {"schema_version": 1, "title": "Research & Development — Synthetic Handoff",
            "author": "María Example", "date": "2027-01-01", "visibility": "private",
            "reviewer": "Synthetic reviewer", "review_state": "reviewed",
            "sources": [{"id": "fixture", "title": "Synthetic Evidence Record for Private Build Completion, "
                         "Artifact Copy Integrity, Runtime Verification and Public Release Admission",
                         "author": "Example & Co.", "date": "2027-01-01",
                         "locator": {"kind": "local_ref", "value": "receipt:F-001"},
                         "page": "section 2", "footnote": "A synthetic record, not a real project.",
                         "visibility": "private", "evidence_status": "synthetic", "evidence_sha256": r.sha(b"fixture")}],
            "claims": [{"id": "capture", "heading": "Verified copy (synthetic)",
                        "text": r"Copy evidence: 100% & x_y #1 $5 {safe} ^ ~ <tag> | \input{bad.tex}",
                        "source_ids": ["fixture"], "footnote": "Runtime and release were not verified.",
                        "visibility": "private", "evidence_status": "synthetic"}]}


def raw(value):
    return r.json_bytes(value)


class ExportTests(unittest.TestCase):
    def test_deterministic_unicode_escaping_tex_and_footnotes(self):
        data = raw(specimen())
        _, a = r.render(data)
        _, b = r.render(data)
        self.assertEqual(a, b)
        md, tex = a["report.md"].decode(), a["report.tex"].decode()
        self.assertIn("María Example", tex)
        self.assertIn("Research &amp; Development", md)
        self.assertIn("Research \\& Development", tex)
        self.assertIn(r"\textbackslash{}input\{bad.tex\}", tex)
        self.assertNotIn(r"\input{bad.tex}", tex)
        self.assertIn(r"100\% \& x\_y \#1 \$5 \{safe\}", tex)
        self.assertIn(r"\cite{ref001}", tex)
        self.assertIn(r"\bibitem{ref001}", tex)
        self.assertIn(r"\footnote{Runtime and release were not verified.}", tex)
        self.assertIn("[^ref001]:", md)
        self.assertIn("[^claim001]:", md)
        self.assertIn("Runtime Verification and Public Release Admission", tex)
        self.assertIn("&lt;tag&gt;", md)
        binds = json.loads(a["bindings.json"])
        self.assertEqual(binds["input_sha256"], r.sha(data))
        self.assertEqual(binds["claims"][0]["citation_keys"], ["ref001"])
        self.assertEqual(binds["sources"][0]["evidence_sha256"], r.sha(b"fixture"))

    def test_markdown_boundary_whitespace_and_extension_delimiters(self):
        value = "    $value$ ~~plain~~  "
        escaped = r.md(value)
        self.assertEqual(
            escaped,
            "&#32;&#32;&#32;&#32;&#36;value&#36; &#126;&#126;plain&#126;&#126;&#32;&#32;",
        )
        self.assertEqual(html.unescape(escaped), value)
        self.assertFalse(escaped.startswith(" "))
        self.assertFalse(escaped.endswith(" "))
        self.assertNotIn("$", escaped)
        self.assertNotIn("~~", escaped)
        self.assertEqual(r.md("inner  space"), "inner  space")
        self.assertEqual(r.md("   "), "&#32;&#32;&#32;")
        self.assertEqual(r.md("\u00a0word\u2002"), "&#160;word&#8194;")
        # Real report fields at beginning/end of Markdown lines stay literal text.
        report = specimen()
        report["claims"][0]["text"] = value
        report["claims"][0]["heading"] = "    ~~heading~~ "
        report["claims"][0]["footnote"] = "  $note$ "
        _, rendered = r.render(raw(report))
        md_source = rendered["report.md"].decode()
        self.assertIn(escaped + " [^ref001]", md_source)
        self.assertIn("## &#32;&#32;&#32;&#32;&#126;&#126;heading&#126;&#126;&#32;", md_source)
        self.assertIn("[^claim001]: &#32;&#32;&#36;note&#36;&#32;", md_source)
        self.assertNotIn("~~heading~~", md_source)
        self.assertNotIn("$note$", md_source)

    def test_required_nullable_digest_and_locator_scope(self):
        value = specimen()
        value["sources"][0]["evidence_sha256"] = None
        self.assertIsNone(r.validate(raw(value))["sources"][0]["evidence_sha256"])
        value["sources"][0].pop("evidence_sha256")
        with self.assertRaises(r.Reject):
            r.validate(raw(value))
        value = specimen()
        value["sources"][0]["evidence_status"] = "verified"
        value["sources"][0]["evidence_sha256"] = None
        with self.assertRaises(r.Reject):
            r.validate(raw(value))
        # Path/fragment are not credential detection. They are reviewed inert text.
        loc = {"kind": "https", "value": "https://example.org/reviewed-path#reviewed-fragment"}
        self.assertEqual(r.locator(loc, "public"), loc)
        with self.assertRaisesRegex(r.Reject, "userinfo or query"):
            r.locator({"kind": "https", "value": "https://example.org/?value=1"}, "public")

    def test_missing_citation_wrong_case_and_duplicate(self):
        for refs in [[], ["unknown"], ["Fixture"], ["fixture", "fixture"]]:
            value = specimen(); value["claims"][0]["source_ids"] = refs
            with self.subTest(refs=refs), self.assertRaises(r.Reject):
                r.render(raw(value))

    def test_visibility_private_leak_and_verified_claim(self):
        for mutate in [lambda v: v.update(visibility="unknown"),
                       lambda v: v.update(visibility="public"),
                       lambda v: v["claims"][0].update(visibility="public"),
                       lambda v: v["sources"][0].update(visibility="unknown"),
                       lambda v: v["claims"][0].update(evidence_status="verified")]:
            value = specimen(); mutate(value)
            with self.assertRaises(r.Reject): r.validate(raw(value))

    def test_strict_input_and_locator(self):
        val = specimen(); val["sources"][0]["unknown"] = 1
        with self.assertRaises(r.Reject): r.validate(raw(val))
        with self.assertRaises(r.Reject): r.validate(b'{"schema_version":1,"schema_version":1}')
        for uri in ["C:/private-data", "https://u:p@example.com", "https://example.org/?secret=token"]:
            val = specimen(); val["sources"][0]["locator"] = {"kind": "https" if uri.startswith("https") else "local_ref", "value": uri}
            with self.assertRaises(r.Reject): r.validate(raw(val))
        val = specimen(); val["claims"][0]["text"] = "bidi\u202e"
        with self.assertRaises(r.Reject): r.validate(raw(val))

    @unittest.skipUnless(os.name == "nt", "Windows fixed-volume export qualification only")
    def test_exact_output_hash_input_pin_existing_destination(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); data = raw(specimen()); source = root / "input.json"; source.write_bytes(data)
            out = root / "out"
            with self.assertRaises(r.Reject): r.export(source, r.sha(b"wrong"), out)
            self.assertFalse(out.exists())
            receipt, pin = r.export(source, r.sha(data), out)
            self.assertEqual(receipt["state"], "SOURCE_READY"); self.assertEqual(receipt["pdf"]["state"], "NOT_SUPPORTED")
            self.assertEqual(pin["sha256"], r.sha((out / "receipt.json").read_bytes()))
            for entry in receipt["outputs"]:
                actual = (out / entry["path"]).read_bytes()
                self.assertEqual(entry["sha256"], r.sha(actual)); self.assertEqual(entry["size_bytes"], len(actual))
            with self.assertRaises(FileExistsError): r.export(source, r.sha(data), out)
            self.assertEqual(source.read_bytes(), data)


    def test_public_synthetic_source_and_no_execution_imports(self):
        value = specimen()
        value["visibility"] = "public"
        value["claims"][0]["visibility"] = "public"
        value["sources"][0]["visibility"] = "public"
        value["sources"][0]["locator"] = {"kind": "https", "value": "https://example.org/synthetic-record"}
        _, outputs = r.render(raw(value))
        self.assertEqual(set(outputs), {"report.md", "report.tex", "bindings.json"})
        self.assertIn(r"example\.org", outputs["report.md"].decode())
        # The source-only utility must not contain a compiler or networking execution import.
        tree = ast.parse(Path(r.__file__).read_text(encoding="utf-8"))
        imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        imported |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        self.assertTrue({"subprocess", "socket", "urllib.request", "zipfile", "http.client"}.isdisjoint(imported))
        self.assertFalse(hasattr(r, "bounded_compile"))

    @unittest.skipUnless(os.name == "nt", "Windows fixed-volume export qualification only")
    def test_hardlink_input_and_fixed_output_name(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "input.json"
            data = raw(specimen())
            source.write_bytes(data)
            alias = root / "alias.json"
            os.link(source, alias)
            with self.assertRaises(r.Reject):
                r.export(source, r.sha(data), root / "out")
            self.assertFalse((root / "out").exists())
            approved_out = root / "new"
            r.create_output(approved_out)
            with self.assertRaises(r.Reject):
                r.write_new(approved_out, "other.txt", b"unexpected")
            self.assertEqual(list(approved_out.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "non-Windows refusal checked only outside Windows")
    def test_non_windows_filesystem_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "input.json"
            data = raw(specimen())
            source.write_bytes(data)
            with self.assertRaises(r.Reject):
                r.export(source, r.sha(data), root / "out")
            self.assertFalse((root / "out").exists())

if __name__ == "__main__":
    unittest.main(verbosity=2)
