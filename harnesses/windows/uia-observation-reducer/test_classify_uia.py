"""Synthetic reducer tests; no UI provider, browser or live data."""
import copy
import json
import unittest
import stat
from unittest.mock import patch, Mock
import classify_uia as reducer
from types import SimpleNamespace
from classify_uia import (MAX_NODES, MAX_DEPTH, cross_identity, same_api_identity,
                          validate_windows_path, utc_start, safe_json, reduce_snapshot)

START = "2025-01-02T03:04:05.1234567Z"
PID = 42
PLAN = {"schemaVersion": 1, "locale": "en-US", "cases": {
    "sample-dialog": {"manual": ["keyboard", "focus-order"], "required": [
        {"id": "sample-button", "name": "Sample action", "role": "Button", "enabled": True, "keyboardFocusable": True}]},
    "manual-only": {"manual": ["navigation"], "required": []}}}
NODE = {"name": "Sample action", "automationId": "synthetic-control", "controlType": "Button",
        "enabled": True, "keyboardFocusable": True, "password": False, "offscreen": False,
        "hasKeyboardFocus": False, "patterns": ["Invoke"]}


def snapshot():
    return {"schemaVersion": 1, "scope": "LiveOwnedUiAutomation", "valid": True, "status": "Pass",
            "truncated": False, "error": None, "workflow": [], "processId": PID,
            "startUtc": START, "nodes": [copy.deepcopy(NODE)]}


class ReducerTests(unittest.TestCase):
    def reduce(self, s, case="sample-dialog", start=START, pid=PID):
        return reduce_snapshot(PLAN, case, s, pid, start)

    def test_match_is_not_native_pass(self):
        s = snapshot(); s["nodes"][0]["value"] = "synthetic-secret-not-returned"
        r = self.reduce(s)
        self.assertEqual(r["uiObservation"], "matched")
        self.assertEqual(r["nativeQualification"], "not-established")
        self.assertNotIn("synthetic-secret", json.dumps(r))
        self.assertNotIn("Sample action", json.dumps(r))

    def test_invalid_provider_shapes_held(self):
        for key, value in [("valid", False), ("truncated", True), ("error", "synthetic-error"),
                           ("workflow", ["synthetic action"]), ("processId", PID+1),
                           ("startUtc", "2025-01-02T03:04:05Z"), ("status", "Failure"),
                           ("schemaVersion", True)]:
            s = snapshot(); s[key] = value
            with self.subTest(key=key):
                r = self.reduce(s); self.assertEqual(r["uiObservation"], "held")
                self.assertNotIn("synthetic-error", json.dumps(r))

    def test_node_cap(self):
        s = snapshot(); s["nodes"] = [copy.deepcopy(NODE) for _ in range(MAX_NODES+1)]
        self.assertEqual(self.reduce(s)["uiObservation"], "held")
        s["nodes"] = [copy.deepcopy(NODE)] + [{**NODE, "name": "Other"} for _ in range(MAX_NODES-1)]
        self.assertEqual(self.reduce(s)["uiObservation"], "matched")

    def test_missing_duplicate_password_offscreen_and_wrong_state(self):
        for change in [[], [NODE,NODE], [{**NODE,"password":True}], [{**NODE,"offscreen":True}],
                       [{**NODE,"enabled":False}], [{**NODE,"keyboardFocusable":False}],
                       [{**NODE,"name":"Other"}], [{**NODE,"enabled":1}], [{**NODE,"patterns":["x"]*33}]]:
            s=snapshot();s["nodes"]=change
            self.assertEqual(self.reduce(s)["uiObservation"], "held")

    def test_manual_only(self):
        self.assertEqual(self.reduce(snapshot(), "manual-only")["uiObservation"], "held")

    def test_bad_expected_start(self):
        for bad in ["", "2025-02-30T00:00:00Z", "2025-01-02T03:04:05", "2025-01-02T03:04:05-06:00", "2025-01-02T03:04:05.12345678Z"]:
            with self.assertRaises(ValueError): self.reduce(snapshot(), start=bad)
        self.assertEqual(utc_start(START), START)

    def test_malformed_json(self):
        for bad in [b'{"a":1,"a":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"a":[}', b'\xff',
                    b'['*(MAX_DEPTH+1)+b']'*(MAX_DEPTH+1), b'{"unterminated":"x}']:
            with self.subTest(bad=bad):
                with self.assertRaises((ValueError,UnicodeError)): safe_json(bad)
        self.assertEqual(safe_json(b'{"x":"[[{escaped\\\"}]"}'), {"x": '[[{escaped"}]'})

    def test_windows_path_lexical_rejections(self):
        self.assertEqual(str(validate_windows_path(r'E:\Synthetic\sample.json')), r'E:\Synthetic\sample.json')
        for bad in [r'\\server\share\x.json', r'\\?\C:\x.json', r'\\.\C:\x.json', r'C:relative.json',
                    r'C:\x.json:stream', r'C:\ordinary\..\x.json', r'C:\ordinary\NUL.txt', r'C:\x.\y.json',
                    r'C:\PROGRA~1\x.json', r'C:\x\\y.json', r'C:/x.json', r'C:\aux .txt']:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):validate_windows_path(bad)

    def test_ctime_comparison_same_api_only(self):
        common = dict(st_dev=4, st_ino=9, st_size=12, st_mtime_ns=33, st_nlink=1)
        path_before = SimpleNamespace(**common, st_ctime_ns=100)
        handle_opened = SimpleNamespace(**common, st_ctime_ns=500)
        self.assertEqual(cross_identity(path_before), cross_identity(handle_opened))
        self.assertNotEqual(same_api_identity(path_before), same_api_identity(handle_opened))
        self.assertNotEqual(same_api_identity(path_before), same_api_identity(SimpleNamespace(**common, st_ctime_ns=101)))

    def test_path_gate_order_and_final_recheck(self):
        leaf = SimpleNamespace(st_mode=stat.S_IFREG, st_dev=1, st_ino=2,
                               st_size=12, st_mtime_ns=3, st_ctime_ns=4,
                               st_nlink=1, st_file_attributes=0)
        events = []
        path = Mock()
        path.lstat.side_effect = lambda: (events.append("leaf"), leaf)[1]
        with patch.object(reducer, "local_drive_mapping", side_effect=lambda _: (events.append("root"), "local")[1]), patch.object(reducer, "ancestor_state", side_effect=lambda _: (events.append("ancestors"), ("ordinary",))[1]), patch.object(reducer, "volume_root_check", side_effect=lambda _: (events.append("full-volume"), "volume")[1]):
            reducer.evidence_path_state(path)
        self.assertEqual(events, ["root", "ancestors", "leaf", "full-volume", "root", "ancestors", "leaf"])

    def test_detected_reparse_ancestor_never_queries_leaf_or_full_volume(self):
        path = Mock()
        with patch.object(reducer, "local_drive_mapping", return_value="local"), patch.object(reducer, "ancestor_state", side_effect=ValueError("reparse ancestor")), patch.object(reducer, "volume_root_check") as volume:
            with self.assertRaises(ValueError): reducer.evidence_path_state(path)
            path.lstat.assert_not_called(); volume.assert_not_called()

    def test_detected_reparse_leaf_never_queries_full_volume(self):
        path = Mock(); path.lstat.return_value = SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400)
        with patch.object(reducer, "local_drive_mapping", return_value="local"), patch.object(reducer, "ancestor_state", return_value=("ordinary",)), patch.object(reducer, "volume_root_check") as volume:
            with self.assertRaises(ValueError): reducer.evidence_path_state(path)
            volume.assert_not_called()

    def test_root_denial_never_queries_ancestors_or_full_volume(self):
        path = Mock()
        with patch.object(reducer, "local_drive_mapping", side_effect=ValueError("remote")), patch.object(reducer, "ancestor_state") as ancestors, patch.object(reducer, "volume_root_check") as volume:
            with self.assertRaises(ValueError): reducer.evidence_path_state(path)
            ancestors.assert_not_called(); path.lstat.assert_not_called(); volume.assert_not_called()

    def test_changed_ancestor_after_full_volume_query_is_held(self):
        leaf = SimpleNamespace(st_mode=stat.S_IFREG, st_dev=1, st_ino=2, st_size=12,
                               st_mtime_ns=3, st_ctime_ns=4, st_nlink=1, st_file_attributes=0)
        path = Mock(); path.lstat.return_value = leaf
        with patch.object(reducer, "local_drive_mapping", return_value="local"), patch.object(reducer, "ancestor_state", side_effect=[("old",), ("changed",)]), patch.object(reducer, "volume_root_check", return_value="volume"):
            with self.assertRaises(ValueError): reducer.evidence_path_state(path)

    def test_bad_plan_is_not_echoed(self):
        p=copy.deepcopy(PLAN);p["cases"]["sample-dialog"]["manual"]=["private arbitrary text"]
        with self.assertRaises(ValueError):reduce_snapshot(p,"sample-dialog",snapshot(),PID,START)


if __name__ == "__main__": unittest.main()
