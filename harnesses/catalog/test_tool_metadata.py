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
        self.assertTrue(any(tool["platforms"] is None and tool["requires"] is None for tool in expected))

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
