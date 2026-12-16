from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from urllib.parse import urlsplit

ITEMS = [{"id": "sample-1", "name": "Test lantern"}]


class MockHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(3)
        super().setup()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            self.reply(200, {"status": "ok"})
        elif path == "/v1/items":
            self.reply(200, {"items": ITEMS})
        elif path == "/v1/failure":
            self.reply(503, {"error": "synthetic_unavailable"})
        else:
            self.reply(404, {"error": "not_found"})

    def reply(self, status, data):
        body = json.dumps(data, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    with HTTPServer((os.getenv("MOCK_BIND", "127.0.0.1"), 8080), MockHandler) as server:
        server.serve_forever()
