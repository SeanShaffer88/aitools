"""Exercise the actual command in a fresh process with synthetic HTTP records."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import socket
import subprocess
import sys
from threading import Thread
import unittest


@contextmanager
def fixture(body, status=200, redirect=None, seen=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            if seen is not None:
                seen.append(self.path)
            self.send_response(status)
            if redirect is not None:
                self.send_header("Location", redirect)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join(3)


class ReadinessTests(unittest.TestCase):
    model = {"name": "qwen2.5-coder:7b", "digest": "a" * 64, "size": 1024}

    def check(self, port, expected, code, model=None):
        script = Path(__file__).with_name("ollama_ready.py").resolve()
        command = [sys.executable, "-I", str(script), "--port", str(port)]
        if model:
            command += ["--model", model]
        run = subprocess.run(command, capture_output=True, text=True, timeout=6, check=False)
        self.assertEqual(run.returncode, code, run.stderr)
        if code != 2:
            self.assertEqual(json.loads(run.stdout)["status"], expected)
            self.assertEqual(run.stderr, "")

    def verify(self, models, status, code):
        with fixture(json.dumps({"models": models}).encode()) as port:
            self.check(port, status, code)

    def test_listed_model(self):
        self.verify([self.model], "ready", 0)

    def test_absent_and_remote_model(self):
        self.verify([], "model_missing", 1)
        self.verify([self.model | {"remote_model": "other", "remote_host": "http://127.0.0.1:1"}],
                    "remote_model_refused", 1)

    def test_invalid_and_duplicate_records(self):
        self.verify([self.model, self.model], "invalid_response", 1)
        self.verify([self.model | {"size": True}], "invalid_response", 1)
        with fixture(b"[" * 100_000) as port:
            self.check(port, "invalid_response", 1)

    def test_closed_port_and_invalid_argument(self):
        with socket.socket() as port:
            port.bind(("127.0.0.1", 0))
            self.check(port.getsockname()[1], "unreachable", 1)
        self.check(0, None, 2)

    def test_redirect_is_not_followed(self):
        requests = []
        with fixture(b"", seen=requests) as second:
            with fixture(b"", status=302, redirect=f"http://127.0.0.1:{second}/") as first:
                self.check(first, "invalid_response", 1)
        self.assertEqual(requests, [])


if __name__ == "__main__":
    unittest.main()
