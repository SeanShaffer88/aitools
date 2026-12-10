#!/usr/bin/env python3
"""Exercise the STE draft command with temporary, original prose fixtures."""

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools" / "writing" / "ste-draft.py"
BOM = b"\xef\xbb\xbf"


class SteDraftCli(unittest.TestCase):
    def setUp(self) -> None:
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)
        self.source = self.root / "some prose.md"
        self.rules = self.root / "reviewed phrases.json"
        self.candidate = self.root / "candidate.md"
        self.put_rules([("in order to", "to"), ("utilize", "use")])

    def put_rules(self, pairs: list[tuple[str, str]]) -> None:
        self.rules.write_text(
            json.dumps([{"original": old, "replacement": new} for old, new in pairs]), encoding="utf-8"
        )

    def cli(self, *options: str | Path, code: int = 0) -> dict:
        process = subprocess.run(
            [sys.executable, str(TOOL), str(self.source), "--rules", str(self.rules), *map(str, options)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(process.returncode, code, (process.stdout, process.stderr))
        self.assertEqual(process.stderr, "")
        result = json.loads(process.stdout)
        self.assertIs(result["standard_checked"], False)
        return result

    def assert_draft(self, original: str, remaining: str, count: int) -> dict:
        self.source.write_bytes(original.encode("utf-8"))
        result = self.cli("--candidate", self.candidate)
        self.assertEqual(len(result["changes"]), count)
        self.assertEqual(self.source.read_bytes(), original.encode("utf-8"))
        self.assertEqual(self.candidate.read_bytes(), remaining.encode("utf-8"))
        return result

    def test_preview_has_stable_match_positions_and_never_writes(self) -> None:
        raw = b"Use this switch in order to continue.\r\n"
        self.source.write_bytes(raw)
        before = set(self.root.iterdir())
        result = self.cli()
        self.assertEqual(result, self.cli("--dry-run"))
        self.assertEqual(result["status"], "preview")
        self.assertIsNone(result["candidate"])
        self.assertEqual(
            result["changes"], [{"line": 1, "column": 17, "original": "in order to", "replacement": "to"}]
        )
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertEqual(self.source.read_bytes(), raw)

    def test_candidate_preserves_bom_and_mixed_line_endings(self) -> None:
        original = BOM + "Use the café switch in order to start.\r\nThen utilize the key.\nDone.".encode()
        self.source.write_bytes(original)
        result = self.cli("--candidate", self.candidate)
        self.assertEqual(result["status"], "candidate_written")
        self.assertEqual(len(result["changes"]), 2)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(
            self.candidate.read_bytes(), BOM + "Use the café switch to start.\r\nThen use the key.\nDone.".encode()
        )

    def test_longest_phrase_first_and_no_cascade(self) -> None:
        self.put_rules([("in order to", "to"), ("in order to use", "use"), ("use", "apply")])
        self.assert_draft("Do this in order to use the tool.\nUse and use.\n", "Do this use the tool.\nUse and apply.\n", 2)

    def test_word_boundaries_and_exact_case(self) -> None:
        self.assert_draft("utilize utilized UTILIZE pre-utilize utilize.\n", "use utilized UTILIZE pre-utilize use.\n", 2)

    def test_front_matter_and_both_code_fences(self) -> None:
        tick = chr(96)
        fence = tick * 3
        original = (
            "---\r\ntitle: utilize\r\n...\r\n"
            f"{fence}text\nutilize\n{fence}\n"
            "> ~~~~ text\n> utilize\n> ~~~\n> utilize\n> ~~~~\n"
            "    utilize\nThen utilize the switch.\n"
        )
        self.assert_draft(original, original.replace("Then utilize", "Then use"), 1)

    def test_nested_delimiter_cannot_close_a_protected_block(self) -> None:
        fence = chr(96) * 3
        original = (
            "---\nexample: |\n  ---\n  utilize\n---\n"
            f"{fence}\n- {fence}\nutilize\n> {fence}\nutilize\n    {fence}\nutilize\n{fence}\n"
            f"- {fence}\n  utilize\n  {fence}\nThen utilize the switch.\n"
        )
        self.assert_draft(original, original.replace("Then utilize", "Then use"), 1)

    def test_toml_metadata_and_unclosed_fence(self) -> None:
        original = "+++\ntitle = \"utilize\"\n+++\nThen utilize the switch.\n~~~\nutilize\n"
        self.assert_draft(original, original.replace("Then utilize", "Then use"), 1)

    def test_inline_literal_links_urls_and_flags_are_not_edited(self) -> None:
        tick = chr(96)
        original = (
            f"Put {tick}utilize{tick} here.\n[utilize this](https://example.invalid/utilize)\n"
            f"Double {tick}{tick}tick\nutilize\nend{tick}{tick}.\n"
            "Run app --utilize in order to finish.\nVisit https://example.invalid in order to finish.\n"
            "'do not utilize this quoted text.'\nutilize ./assets/example in order to finish.\n"
            "utilize C:\\Temp\\thing in order to finish.\nThen utilize the switch.\n"
        )
        result = self.assert_draft(original, original.replace("Then utilize", "Then use"), 1)
        self.assertGreaterEqual(result["protected_lines"], 10)

    def test_multiline_link_and_html_are_not_edited(self) -> None:
        original = (
            "[link text\nutilize here](\nhttps://example.invalid\nutilize)\n"
            "<!-- Keep verbatim\nutilize\n-->\n<div>\nutilize\n</div>\nThen utilize the switch.\n"
        )
        self.assert_draft(original, original.replace("Then utilize", "Then use"), 1)

    def test_no_op_and_plain_text_preserve_bytes(self) -> None:
        self.source = self.root / "notes.txt"
        self.candidate = self.root / "notes-draft.txt"
        self.assert_draft("Use the switch.\rNo other changes.", "Use the switch.\rNo other changes.", 0)

    def test_refuse_existing_output_and_the_source_path(self) -> None:
        self.source.write_bytes(b"Then utilize.\r\n")
        self.candidate.write_bytes(b"keep this file")
        first = self.cli("--candidate", self.candidate, code=1)
        self.assertIn("already exists", first["message"])
        self.cli("--candidate", self.source, code=1)
        self.assertEqual(self.source.read_bytes(), b"Then utilize.\r\n")
        self.assertEqual(self.candidate.read_bytes(), b"keep this file")

    def test_reject_invalid_rules_before_candidate_write(self) -> None:
        self.source.write_bytes(b"utilize")
        for pairs in ([("utilize", "use\nthis")], [("utilize", "use"), ("utilize", "operate")]):
            with self.subTest(pairs=pairs):
                self.put_rules(pairs)
                result = self.cli("--candidate", self.candidate, code=1)
                self.assertEqual(result["status"], "error")
                self.assertFalse(self.candidate.exists())

    def test_bad_json_nesting_has_a_bounded_error(self) -> None:
        self.rules.write_text("[" * 20000 + "]" * 19999, encoding="utf-8")
        self.source.write_bytes(b"utilize")
        result = self.cli("--candidate", self.candidate, code=1)
        self.assertIn("JSON", result["message"])
        self.assertFalse(self.candidate.exists())

    @unittest.skipUnless(sys.platform == "win32", "Windows alternate data streams only")
    def test_refuse_output_data_stream_on_source(self) -> None:
        self.source.write_bytes(b"utilize")
        result = self.cli("--candidate", str(self.source) + ":review.md", code=1)
        self.assertIn("alternate data stream", result["message"])
        self.assertEqual(self.source.read_bytes(), b"utilize")

    @unittest.skipUnless(sys.platform == "win32", "Windows device names only")
    def test_refuse_windows_device_output(self) -> None:
        self.source.write_bytes(b"utilize")
        for reserved in ("NuL.md", "COM1.backup.md", "LPT\u00b2.md", "CONIN$.md", "LPT1 .md"):
            with self.subTest(reserved=reserved):
                result = self.cli("--candidate", self.root / reserved, code=1)
                self.assertIn("reserved Windows device name", result["message"])
        self.assertIn("device namespace", self.cli("--candidate", r"\\.\NUL.md", code=1)["message"])

    def test_bad_encoding_and_bounded_source(self) -> None:
        self.source.write_bytes(b"\xffutilize")
        self.assertIn("UTF-8", self.cli(code=1)["message"])
        self.source.write_bytes(b"x" * (1024 * 1024 + 1))
        self.assertIn("larger than", self.cli(code=1)["message"])

    def test_unsupported_suffix_and_usage_codes(self) -> None:
        self.source = self.root / "notes.csv"
        self.source.write_bytes(b"col,utilize")
        self.assertIn(".md or .txt", self.cli(code=1)["message"])
        proc = subprocess.run([sys.executable, str(TOOL)], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
