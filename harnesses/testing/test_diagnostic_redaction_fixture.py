#!/usr/bin/env python3
"""Test the fixed synthetic result-checker contract, not any product redactor."""
import importlib.util
import io
import json
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
import unittest

spec = importlib.util.spec_from_file_location(
    "diagnostic_redaction_fixture", Path(__file__).with_name("diagnostic_redaction_fixture.py"))
assert spec and spec.loader
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def conforming_results():
    # Intentionally construct reported outputs, not emulate a redactor.
    return [{"id": row["id"], "output": " ".join(row["must_keep"])}
            for row in fixture.load_fixture_cases()]


class DiagnosticRedactionFixture(unittest.TestCase):
    def setUp(self):
        self.cases = {case["id"]: case for case in fixture.load_fixture_cases()}
        self.results = conforming_results()

    def check(self, results):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = fixture.check_fixture_results(results)
        self.assertEqual((stdout.getvalue(), stderr.getvalue()), ("", ""))
        serialized = json.dumps(result)
        self.assertLess(len(serialized), 4096)
        for case in self.cases.values():
            for mark in case["must_not_contain"]:
                self.assertNotIn(mark, serialized)
        for finding in result:
            self.assertEqual(set(finding), {"id", "code"})
            self.assertIn(finding["id"], (None, *fixture.CASE_IDS))
            self.assertIn(finding["code"], (
                "invalid-fixture", "invalid-results", "invalid-record", "invalid-id",
                "invalid-duplicate-id", "invalid-output", "invalid-output-oversize",
                "leaked-marker", "missing-public-marker", "missing-result"))
        return result

    def row(self, case_id):
        return next(row for row in self.results if row["id"] == case_id)

    def test_fixed_cases_cover_quote_shapes_and_codepoints(self):
        self.assertEqual(tuple(self.cases), fixture.CASE_IDS)
        self.assertEqual(len(self.cases), 9)
        self.assertIn('\\' + '"', self.cases["escaped-double-json"]["input"])
        self.assertEqual(json.loads(self.cases["escaped-double-json"]["input"])["password"],
                         'FAKE_VALUE_05_PREFIX " FAKE_VALUE_05_TAIL')
        self.assertIn('\\' + "'", self.cases["escaped-single"]["input"])
        self.assertIn('\\' * 2 + '"', self.cases["even-backslashes"]["input"])
        self.assertTrue(self.cases["terminal-backslash"]["input"].endswith('\\'))
        self.assertEqual(len(self.cases["unclosed-quote"]["must_keep"]), 1)
        self.assertEqual(len(self.cases["terminal-backslash"]["must_keep"]), 1)
        self.assertEqual(len(self.cases["benign"]["must_not_contain"]), 0)

    def test_conforming_results_and_any_order(self):
        self.assertEqual(self.check(self.results), [])
        self.assertEqual(self.check(list(reversed(self.results))), [])

    def test_leak_independently_prefix_and_tail_for_every_secret_case(self):
        for case_id, case in self.cases.items():
            for prohibited in case["must_not_contain"]:
                with self.subTest(case_id=case_id, marker_index=case["must_not_contain"].index(prohibited)):
                    self.results = conforming_results()
                    self.row(case_id)["output"] += " " + prohibited
                    self.assertEqual(self.check(self.results), [{"id": case_id, "code": "leaked-marker"}])

    def test_over_redaction_before_and_after_each_closed_value(self):
        for case_id, case in self.cases.items():
            for keep_index in range(len(case["must_keep"])):
                with self.subTest(case_id=case_id, keep_index=keep_index):
                    self.results = conforming_results()
                    self.row(case_id)["output"] = " ".join(mark for i, mark in enumerate(case["must_keep"]) if i != keep_index)
                    self.assertEqual(self.check(self.results), [{"id": case_id, "code": "missing-public-marker"}])

    def test_cross_case_marker_is_still_a_leak_and_public_order_matters(self):
        self.row("benign")["output"] += " " + self.cases["escaped-single"]["must_not_contain"][1]
        self.row("double-quoted")["output"] = " ".join(reversed(self.cases["double-quoted"]["must_keep"]))
        self.assertEqual(self.check(self.results), [
            {"id": "benign", "code": "leaked-marker"},
            {"id": "double-quoted", "code": "missing-public-marker"}])

    def test_missing_id(self):
        self.results.pop(0)
        self.assertEqual(self.check(self.results), [{"id": "benign", "code": "missing-result"}])

    def test_duplicate_id_fails_even_when_both_outputs_conform(self):
        self.results.append(dict(self.results[0]))
        self.assertEqual(self.check(self.results), [{"id": "benign", "code": "invalid-duplicate-id"}])

    def test_unknown_id_never_echoed(self):
        marker = "UNRECOGNIZED_FIXTURE_ID_NOT_FOR_OUTPUT"
        self.results[0]["id"] = marker
        result = self.check(self.results)
        self.assertEqual(result, [{"id": None, "code": "invalid-id"}, {"id": "benign", "code": "missing-result"}])
        self.assertNotIn(marker, json.dumps(result))

    def test_malformed_record_and_result_container(self):
        for row in (None, [], {"id": "benign"}, {"id": "benign", "output": "", "extra": "UNSAFE_RESULT"}):
            with self.subTest(row_type=type(row).__name__):
                self.results = conforming_results()
                self.results[0] = row
                self.assertEqual(self.check(self.results), [{"id": None, "code": "invalid-record"}, {"id": "benign", "code": "missing-result"}])
        for invalid in (None, {}, "UNSAFE_RESULT", tuple(self.results), self.results * 3):
            self.assertEqual(self.check(invalid), [{"id": None, "code": "invalid-results"}])

    def test_malformed_output_types_and_utf8(self):
        for output in (None, 0, [], {}, b"UNSAFE_RESULT", "\ud800"):
            with self.subTest(output_type=type(output).__name__):
                self.results = conforming_results()
                self.results[0]["output"] = output
                self.assertEqual(self.check(self.results), [{"id": "benign", "code": "invalid-output"}])

    def test_output_size_in_bytes(self):
        valid = self.row("benign")["output"]
        self.row("benign")["output"] = valid + "x" * (fixture.MAX_OUTPUT_BYTES - len(valid))
        self.assertEqual(self.check(self.results), [])
        for suffix in ("x" * fixture.MAX_OUTPUT_BYTES, "é" * (fixture.MAX_OUTPUT_BYTES // 2)):
            self.row("benign")["output"] = valid + suffix
            self.assertEqual(self.check(self.results), [{"id": "benign", "code": "invalid-output-oversize"}])

    def test_no_raw_output_echo_even_when_both_leak_and_missing(self):
        raw = "ARBITRARY_REPORTED_TEXT_NOT_FOR_OUTPUT"
        case_id = "escaped-double-json"
        self.row(case_id)["output"] = raw + self.cases[case_id]["must_not_contain"][1]
        findings = self.check(self.results)
        self.assertEqual(findings, [{"id": case_id, "code": "leaked-marker"}, {"id": case_id, "code": "missing-public-marker"}])
        self.assertNotIn(raw, json.dumps(findings))


if __name__ == "__main__":
    unittest.main()
