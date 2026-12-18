import datetime as dt
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from release_changelog import SECTIONS, parse_entry, template


ENTRY = template("1.2.3", dt.date(2026, 12, 17)).replace("### Fixed\n-", "### Fixed\n- Fixed a folder name with spaces.")


FIX_ONLY = "## [1.2.3] - 2026-12-17\n\n### Fixed\n- Fixed a folder name with spaces.\n"


class ChangelogTests(unittest.TestCase):
    def test_preserves_history_when_extracting(self):
        text = "# Changelog\n\n"+ENTRY+"\n## Historical notes\n- Original text.\n"
        self.assertEqual(parse_entry(text, "1.2.3"), FIX_ONLY)
        self.assertIn("Original text.", text)

    def test_exact_order(self):
        self.assertEqual(tuple(l[4:] for l in ENTRY.splitlines() if l.startswith("### ")), SECTIONS)
        with self.assertRaises(ValueError):
            parse_entry(ENTRY.replace("### Deprecated","### Fixes"), "1.2.3")

    def test_relevant_sections_only(self):
        self.assertEqual(parse_entry(FIX_ONLY, "1.2.3"), FIX_ONLY)
        text = FIX_ONLY + "\n### Security\n- Keep credentials out of logs.\n  Includes retries.\n"
        self.assertEqual(parse_entry(text, "1.2.3"), text)
        custom = template("1.2.3", dt.date(2026, 12, 17), ("Fixed",))
        self.assertEqual(custom, "## [1.2.3] - 2026-12-17\n\n### Fixed\n-\n")

    def test_rejects_duplicate_or_reordered_headings(self):
        for heading in ("Fixed", "Changed"):
            with self.assertRaises(ValueError):
                parse_entry(FIX_ONLY + f"\n### {heading}\n- Another note.\n", "1.2.3")
        with self.assertRaises(ValueError):
            parse_entry("## [1.2.3] - 2026-12-17\n- Uncategorised note.\n", "1.2.3")

    def test_duplicate_version_rejected(self):
        for other in (ENTRY, ENTRY.replace("[1.2.3]", "[v1.2.3]")):
            with self.assertRaises(ValueError):
                parse_entry(ENTRY+"\n"+other,"1.2.3")

    def test_markdown_heading_and_calendar(self):
        for wrong in ("2026-2-03", "2026-02-30"):
            with self.assertRaises(ValueError):
                parse_entry(ENTRY.replace("2026-12-17",wrong),"1.2.3")

    def test_date_must_match_when_requested(self):
        self.assertEqual(parse_entry(ENTRY,"1.2.3",expected_date="2026-12-17"),FIX_ONLY)
        with self.assertRaises(ValueError):
            parse_entry(ENTRY,"1.2.3",expected_date="2026-12-18")

    def test_empty_template_cannot_publish(self):
        with self.assertRaises(ValueError):
            parse_entry(template("1.2.3",dt.date(2026,12,17)),"1.2.3")

    def test_existing_output_never_overwritten(self):
        with tempfile.TemporaryDirectory() as scratch:
            d=Path(scratch); changelog=d/"CHANGELOG.md"; result=d/"notes.md"
            changelog.write_text(ENTRY,encoding="utf-8");result.write_text("Keep",encoding="utf-8")
            helper=Path(__file__).with_name("release_changelog.py")
            p=subprocess.run([sys.executable, str(helper), "1.2.3", "--file", str(changelog), "--extract", str(result)],capture_output=True)
            self.assertNotEqual(p.returncode,0)
            self.assertEqual(result.read_text(encoding="utf-8"),"Keep")


if __name__=="__main__":
    unittest.main()
