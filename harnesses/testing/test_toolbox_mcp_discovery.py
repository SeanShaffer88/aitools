"""Black-box checks of the synthetic local MCP discovery process."""
import json
from pathlib import Path
import hashlib
import runpy
from unittest.mock import Mock
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-mcp-discovery.py"


def message(method, ident=None, **params):
    row = dict(jsonrpc="2.0", method=method, params=params)
    if ident is not None:
        row["id"] = ident
    return row


class Discovery(unittest.TestCase):
    def run_tool(self, inputs):
        with tempfile.TemporaryDirectory() as root:
            proc = subprocess.run([sys.executable, "-I", "-B", str(TOOL)], input=inputs,
                                  cwd=root, capture_output=True, timeout=10)
            self.assertEqual(list(Path(root).iterdir()), [])
        self.assertEqual(proc.stderr, b"")
        return proc.returncode, [json.loads(line) for line in proc.stdout.splitlines()]

    def session(self, *extra):
        rows = [
            message("initialize", 1, protocolVersion="2025-11-25", capabilities={},
                    clientInfo={"name": "synthetic-client", "version": "0"}),
            message("notifications/initialized"),
            *extra,
        ]
        return self.run_tool(b"".join((json.dumps(row) + "\n").encode() for row in rows))

    def test_discovery(self):
        code, rows = self.session(message("tools/list", 2),
                                  message("tools/call", 3, name="toolbox_list", arguments={"category": "testing"}),
                                  message("tools/call", 4, name="toolbox_describe", arguments={"id": "check-plan"}))
        self.assertEqual(code, 0)
        self.assertEqual([row["id"] for row in rows], [1, 2, 3, 4])
        self.assertEqual(rows[0]["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual({tool["name"] for tool in rows[1]["result"]["tools"]},
                         {"toolbox_list", "toolbox_describe"})
        self.assertEqual([tool["id"] for tool in json.loads(rows[2]["result"]["content"][0]["text"])["tools"]],
                         ["check-plan"])
        self.assertEqual(json.loads(rows[3]["result"]["content"][0]["text"])["id"], "check-plan")

    def test_refusals(self):
        code, rows = self.session(message("tools/call", 2, name="toolbox_describe", arguments={"id": "../private"}),
                                  message("tools/call", 3, name="toolbox_list", arguments={"path": "private"}),
                                  message("tools/call", 4, name="shell", arguments={}),
                                  message("resources/read", 5, uri="file:///private"))
        self.assertEqual(code, 0)
        self.assertEqual([row["error"]["code"] for row in rows[1:]], [-32602, -32602, -32602, -32601])

    def test_quick_check_is_not_a_default_tool(self):
        code, rows = self.session(message("tools/call", 2, name="toolbox_quick_check", arguments={}))
        self.assertEqual(code, 0)
        self.assertEqual(rows[-1]["error"]["code"], -32602)

    def test_optional_call_refuses_arguments(self):
        module = runpy.run_path(str(TOOL))
        check = Mock(return_value="ready")
        for args in ({"path": "private"}, {"command": "echo"}, {"args": []}, []):
            with self.assertRaises(ValueError):
                module["call"]({"name": "toolbox_quick_check", "arguments": args}, check)
        check.assert_not_called()
        result = module["call"]({"name": "toolbox_quick_check", "arguments": {}}, check)
        self.assertEqual(json.loads(result["content"][0]["text"])["status"], "ready")
        check.assert_called_once_with()

    def test_pin_uses_exact_bytes_and_absolute_path(self):
        module = runpy.run_path(str(TOOL))
        with tempfile.TemporaryDirectory() as path:
            target = Path(path) / "input"
            target.write_bytes(b"synthetic")
            digest = hashlib.sha256(b"synthetic").hexdigest()
            self.assertTrue(module["matches_pin"](target, digest))
            self.assertFalse(module["matches_pin"](Path("input"), digest))
            target.write_bytes(b"changed")
            self.assertFalse(module["matches_pin"](target, digest))

    def test_bad_frames(self):
        self.assertEqual(self.run_tool(b"x" * 4097 + b"\n"), (2, []))
        code, rows = self.run_tool(b'{"jsonrpc":"2.0","jsonrpc":"2.0"}\n')
        self.assertEqual(code, 0)
        self.assertEqual(rows[0]["error"]["code"], -32700)

    def test_initialization_gate(self):
        code, rows = self.run_tool((json.dumps(message("tools/list", 1)) + "\n").encode())
        self.assertEqual(code, 0)
        self.assertEqual(rows[0]["error"]["code"], -32600)


if __name__ == "__main__":
    unittest.main()
