"""Synthetic planner-only tests."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "testing"))
import ctxroute


class RouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "packet.json"
        self.doc = {"schema": 1, "mode": "packet", "budget_tokens": 5000,
                    "estimated_tokens": 0, "truncated": False, "diagnostics": [],
                    "notes": [], "omitted": {}, "symbols": [], "slices": [
                        {"file": "src/main.rs", "start_line": 1, "end_line": 1,
                         "reason": "target", "code": "fn update() {}"}]}

    def write(self):
        for _ in range(5):
            raw = (json.dumps(self.doc, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            estimate = (len(raw) + 3) // 4
            if estimate == self.doc["estimated_tokens"]:
                self.path.write_bytes(raw)
                return
            self.doc["estimated_tokens"] = estimate
        self.fail("estimate did not converge")

    def run_route(self, intent, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = ctxroute.main(["--packet", str(self.path), "--intent", intent, *extra])
        return status, json.loads(out.getvalue())

    def test_local_tiers_do_not_echo_payload(self):
        self.write()
        for intent, tier in (("deterministic", 0), ("summarize", 1), ("test", 2)):
            status, packet = self.run_route(intent)
            self.assertEqual((status, packet["tier"]), (0, tier))
            self.assertFalse(packet["sent"])
            self.assertNotIn("update", str(packet))
            self.assertNotIn("main.rs", str(packet))

    def test_architecture_and_too_many_hops_handoff(self):
        self.write()
        for intent, more in (("architect", ()), ("fix", ("--hops", "2"))):
            status, result = self.run_route(intent, *more)
            self.assertEqual((status, result["tier"]), (10, 3))
            self.assertEqual(result["action"], "none")

    def test_incomplete_and_many_files_handoff(self):
        self.doc["omitted"] = {"slices": 1}
        self.write()
        self.assertEqual(self.run_route("test")[0], 10)
        self.doc["omitted"] = {}
        self.doc["slices"].append({**self.doc["slices"][0], "file": "src/other.rs"})
        self.write()
        self.assertEqual(self.run_route("refactor")[0], 10)

    def test_preview_routes_never_execute_and_old_output_is_unchanged(self):
        self.write()
        for intent, flags, route in (
            ("deterministic", (), "script"),
            ("summarize", ("--ollama-available",), "ollama"),
            ("test", ("--ollama-available",), "ollama"),
            ("test", ("--cloud-reviewed",), "none"),
            ("architect", ("--ollama-available",), "none"),
            ("architect", ("--cloud-reviewed",), "approved_cloud"),
        ):
            with self.subTest(intent=intent, flags=flags):
                status, result = self.run_route(intent, "--preview-route", *flags)
                self.assertIn(status, (0, 10))
                self.assertEqual(result["route_preview"]["route"], route)
                self.assertFalse(result["route_preview"]["execution_allowed"])
                self.assertFalse(result["sent"])
                self.assertFalse(result["writes"])
        self.assertNotIn("route_preview", self.run_route("summarize")[1])
        self.assertEqual(self.run_route("summarize", "--ollama-available")[0], 2)

    def test_incomplete_packet_cannot_get_cloud_preview(self):
        self.doc["truncated"] = True
        self.write()
        _, result = self.run_route("architect", "--preview-route", "--cloud-reviewed")
        self.assertEqual(result["route_preview"]["reason"], "rebuild_incomplete_packet")
        self.assertEqual(result["route_preview"]["route"], "none")

    def test_budget_measured_on_actual_packet(self):
        self.doc["slices"][0]["code"] = "🍎" * 1600
        self.write()
        status, result = self.run_route("summarize")
        self.assertEqual((status, result["tier"]), (10, 3))
        self.path.write_bytes(self.path.read_bytes() + b" " * 20)
        self.assertEqual(self.run_route("summarize")[0], 2)

    def test_envelope_traversal_and_byte_cap(self):
        self.doc["slices"][0]["file"] = "../outside.rs"
        self.write()
        self.assertEqual(self.run_route("test")[0], 2)
        self.path.write_bytes(b" " * (ctxroute.MAX_PACKET + 1))
        self.assertEqual(self.run_route("test")[0], 2)


if __name__ == "__main__":
    unittest.main()
