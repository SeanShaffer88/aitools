import hashlib
import json
import unittest

from literal_preference_projection import MAX_BYTES, MAX_LINES, MAX_ROW_BYTES, JsonListRule, project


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


class NestedListProjectionTests(unittest.TestCase):
    rule = JsonListRule(("layout", "toolbar"), "known-widget")
    contract = {"example.state": rule, "example.enabled": "bool"}

    def raw(self, text):
        return ("user_pref(\"example.state\", " + json.dumps(text) + ");").encode()

    def check_list(self, text, expected):
        result = project(self.raw(text), self.contract)
        self.assertEqual(result["status"], "observed")
        self.assertEqual(result["values"]["example.state"], expected)
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_exact_counts_and_absence(self):
        self.check_list('{"layout":{"toolbar":["known-widget","PRIVATE-other"]}}',
                        {"state":"present","list_count":2,"target_count":1,
                         "target_index":0,"target_first":True,"target_last":False})
        self.check_list('{"layout":{"toolbar":["PRIVATE-other","known-widget"]}}',
                        {"state":"present","list_count":2,"target_count":1,
                         "target_index":1,"target_first":False,"target_last":True})
        self.check_list('{"layout":{"toolbar":[]}}',
                        {"state":"present","list_count":0,"target_count":0,
                         "target_index":-1,"target_first":False,"target_last":False})
        self.assertEqual(project(b'user_pref("example.enabled", false);', self.contract)["values"],
                         {"example.state":{"state":"absent"},
                          "example.enabled":{"state":"present","value":False}})

    def test_decoded_alias_and_ordinal(self):
        self.check_list(r'{"layout":{"toolbar":["Other","other","known-\u0077idget"]}}',
                        {"state":"present","list_count":3,"target_count":1,
                         "target_index":2,"target_first":False,"target_last":True})

    def test_digest_is_explicit_opt_in(self):
        text='{"layout":{"toolbar":["known-widget"]}, "other": "PRIVATE"}'
        ordinary = project(self.raw(text),self.contract)["values"]["example.state"]
        self.assertNotIn("sha256",ordinary)
        rule=JsonListRule(("layout","toolbar"),"known-widget",True)
        result=project(self.raw(text),{"example.state":rule})["values"]["example.state"]
        self.assertEqual(result["sha256"],hashlib.sha256(text.encode()).hexdigest())
        self.assertNotIn("PRIVATE",json.dumps(result))

    def test_strict_json_failures_no_partial(self):
        cases = (
            '{"layout":{"toolbar":["x","x"]}}',
            r'{"layout":{"toolbar":["x","\u0078"]}}',
            '{"layout":{"toolbar":["known-widget","known-widget"]}}',
            '{"layout":{"toolbar":[""]}}',
            r'{"layout":{"toolbar":["\u0001"]}}',
            '{"layout":{"toolbar":[1]}}',
            '{"layout":{"toolbar":[],"toolbar":[]}}',
            r'{"layout":{"toolbar":[],"toolb\u0061r":[]}}',
            '{"layout":{"toolbar":[]}, "x":{"a":1,"a":2}}',
            '{"layout":{"toolbar":[]}, "other":NaN}',
            '{"layout":{"toolbar":[]}, "other":Infinity}',
            '{"layout":{"toolbar":[]}} trailing',
            '{"layout":{"toolbar":[],}}',
            '{"layout":{"toolbar":{}}}',
            '{"layout":{}}',
            '{"Layout":{"toolbar":[]}}',
            r'{"layout":{"toolbar":[]},"unknown":"\ud800"}',
            r'{"layout":{"toolbar":[]},"\ud800":1}',
            '{"layout":{"toolbar":[]},"nested":'+'['*33+'null'+']'*33+'}',
            '{"layout":{"toolbar":["'+'x'*257+'"]}}',
        )
        for text in cases:
            with self.subTest(text=text):
                raw=b'user_pref("example.enabled", true);\n'+self.raw(text)
                self.assertEqual(project(raw,self.contract),
                                 {"status":"held","code":"invalid-selected-json-list"})
        self.assertEqual(project(b'user_pref("example.state", false);',self.contract),
                         {"status":"held","code":"invalid-selected-json-list"})

    def test_numbers_syntax_only_and_escaped_braces(self):
        result=project(self.raw(r'{"layout":{"toolbar":["known-widget"]},"other":1e999999,"braces":"[{\"}"}'),self.contract)
        self.assertEqual(result["status"],"observed")

    def test_invalid_contract(self):
        for rule in (JsonListRule((),"x"),JsonListRule(("x",)*9,"x"),
                     JsonListRule(("unsafe key",),"x"),JsonListRule(("layout",),"unsafe target"),
                     JsonListRule(("layout",),"x",1),JsonListRule(["layout"],"x")):
            self.assertEqual(project(b'// synthetic',{"example.state":rule}),
                             {"status":"held","code":"invalid-contract"})


if __name__ == "__main__":
    unittest.main()
