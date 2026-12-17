"""Synthetic data: contract checks for reviewed tool metadata and the compact index."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
GENERATOR = runpy.run_path(str(ROOT / "tools/utils/generate-manifest.py"))
TOOL = "tools/testing/ctxslice.py"


class ToolCatalogTests(unittest.TestCase):
    def test_manifest_and_compact_parity(self):
        expected = GENERATOR["scan"]()
        manifest = json.loads((ROOT / "tools/manifest.json").read_text(encoding="utf-8"))
        compact = json.loads((ROOT / "docs/AI-CATALOG.min.json").read_text(encoding="utf-8"))
        self.assertEqual(expected, manifest["tools"])
        self.assertEqual(GENERATOR["compact_catalog"](expected), compact)
        self.assertIn("windows", next(tool for tool in expected if tool["path"] == TOOL)["platforms"])
        missing = [
            tool["path"] for tool in expected
            if any(tool[field] is None for field in ("summary", "platforms", "requires"))
        ]
        self.assertEqual([], missing, "Review the source and add catalog metadata for each new tool.")

    def test_lookup_preserves_unknowns_in_a_synthetic_row(self):
        # A consumer may receive an older catalog. Do not guess its requirements.
        row = {"path": TOOL, "category": "testing", "summary": None, "platforms": None, "requires": None}
        compact = GENERATOR["compact_catalog"]([row])
        self.assertIn("unknown", compact["note"])
        self.assertEqual([[TOOL, "testing", None, None, None]], compact["tools"])

    def test_special_routes_have_their_limits(self):
        tools = {tool["path"]: tool for tool in GENERATOR["scan"]()}
        self.assertEqual(["linux"], tools["tools/windows/build-win-x64.sh"]["platforms"])
        self.assertEqual(["windows"], tools["tools/windows/build-win-x64.ps1"]["platforms"])
        self.assertIn("not a standalone command", tools["tools/testing/ctxslice_symbols.py"]["summary"])
        self.assertIn("Deprecated", tools["tools/portableapps/paf-pack.sh"]["summary"])
        self.assertIn("7z", tools["tools/portableapps/paf-pack.sh"]["requires"])

    def test_metadata_rejects_invented_paths_platforms_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "metadata.json"
            valid = {"summary": "Synthetic probe", "platforms": ["windows"], "requires": ["python"]}
            for raw in (
                json.dumps({"tools/typo.py": valid}),
                json.dumps({TOOL: dict(valid, platforms=["win"]) }),
                json.dumps({TOOL: dict(valid, requires=["python", "python"]) }),
                '{"duplicate":null,"duplicate":null}',
            ):
                with self.subTest(raw=raw):
                    source.write_text(raw, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        GENERATOR["read_metadata"](source, {TOOL})

if __name__ == "__main__":
    unittest.main()
