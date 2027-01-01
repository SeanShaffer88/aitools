import json
import unittest

from literal_preference_projection import MAX_BYTES, MAX_LINES, MAX_ROW_BYTES, project


class ProjectionTests(unittest.TestCase):
    contract = {"example.enabled": "bool", "example.level": (0, 1, 2),
                "example.mode": ("off", "ready"), "example.token": "presence-string"}

    def test_exact_projection_and_absence(self):
        raw = b'// synthetic\r\nuser_pref("example.enabled", false);\r\nuser_pref("example.level", 2);\n'
        self.assertEqual(project(raw, self.contract), {"status": "observed", "values": {
            "example.enabled": {"state": "present", "value": False},
            "example.level": {"state": "present", "value": 2},
            "example.mode": {"state": "absent"}, "example.token": {"state": "absent"}}})

    def test_presence_only_and_unknown(self):
        raw = b'user_pref("example.token", "SYNTHETIC_PRIVATE_MARKER");\nuser_pref("other.key", "SYNTHETIC_OTHER_MARKER");'
        result = project(raw, self.contract)
        self.assertEqual(result["values"]["example.token"], {"state": "present"})
        self.assertEqual(set(result["values"]), set(self.contract))
        self.assertNotIn("SYNTHETIC", json.dumps(result))
        self.assertNotIn("other.key", json.dumps(result))

    def test_duplicates(self):
        for raw in (b'user_pref("example.enabled", true);\nuser_pref("example.enabled", false);',
                    b'user_pref("example.enabled", true);\nuser_pref("example.\\u0065nabled", false);',
                    b'user_pref("other.key", 1);\nuser_pref("other.key", 1);'):
            with self.subTest(raw=raw):
                self.assertEqual(project(raw, self.contract), {"status": "held", "code": "duplicate-key"})

    def test_invalid_selected_types_and_values(self):
        for key, literal in (("example.enabled", "1"), ("example.level", "true"),
                             ("example.level", "3"), ("example.mode", '"SYNTHETIC_UNKNOWN"'),
                             ("example.mode", "false"), ("example.token", "false")):
            raw = ('user_pref("%s", %s);' % (key, literal)).encode()
            self.assertEqual(project(raw, self.contract), {"status": "held", "code": "invalid-selected-value"})

    def test_invalid_records(self):
        for raw in (b'user_pref("example.enabled", true)', b'user_pref("other", null);',
                    b'user_pref("other", 01);', b'user_pref("other", 1.0);',
                    b'user_pref("other", NaN);', b'user_pref("other", []);',
                    b'user_pref("other", 2147483648);', b'user_pref("other", "\\x41");',
                    b'user_pref("other", "x"); execute();', b'user_pref("other", "a\x00b");',
                    b'user_pref("other", "\\ud800");', b'# unsupported comment syntax'):
            self.assertEqual(project(raw, self.contract), {"status": "held", "code": "invalid-record"})

    def test_no_partial_results(self):
        result = project(b'user_pref("example.enabled", true);\nuser_pref("example.level", 9);', self.contract)
        self.assertEqual(set(result), {"status", "code"})

    def test_contract_validation(self):
        for contract in ({}, {"x": ("a", "a")}, {"x": (1, True)}, {"x": (1, "1")},
                         {"x": ("SYNTHETIC unsafe",)}, {"x": "arbitrary"},
                         {"x": (2**31,)}, {"x": [1]}, {"x y": "bool"},
                         {str(i): "bool" for i in range(33)}):
            self.assertEqual(project(b'// synthetic', contract), {"status": "held", "code": "invalid-contract"})

    def test_limits(self):
        self.assertEqual(project(b"", self.contract)["code"], "input-size-or-type")
        self.assertEqual(project("not bytes", self.contract)["code"], "input-size-or-type")
        self.assertEqual(project(b"x" * (MAX_BYTES + 1), self.contract)["code"], "input-size-or-type")
        self.assertEqual(project(b"\n" * MAX_LINES, self.contract)["code"], "line-limit")
        self.assertEqual(project(b"//" + b"x" * MAX_ROW_BYTES, self.contract)["code"], "row-limit")
        self.assertEqual(project(b"//" + b"x" * (MAX_ROW_BYTES - 2), self.contract)["status"], "observed")
        self.assertEqual(project(b"\xff", self.contract)["code"], "invalid-encoding")

    def test_exact_case_and_escaped_keys(self):
        result = project(b'user_pref("EXAMPLE.enabled", true);\nuser_pref("example.\\u0065nabled", false);', self.contract)
        self.assertEqual(result["values"]["example.enabled"], {"state": "present", "value": False})

    def test_bom_and_literal_enum(self):
        result = project(b'\xef\xbb\xbfuser_pref("example.mode", "ready");', self.contract)
        self.assertEqual(result["values"]["example.mode"], {"state": "present", "value": "ready"})


if __name__ == "__main__":
    unittest.main()
