"""Actual loopback I/O with synthetic data; no external service."""
import importlib.util
from pathlib import Path
import socket
import unittest

spec = importlib.util.spec_from_file_location(
    "bounded_loopback_peer", Path(__file__).with_name("peer.py"))
peer_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(peer_module)
BoundedLoopbackPeer = peer_module.BoundedLoopbackPeer
json_response = peer_module.json_response


def request(peer, data):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as conn:
        conn.settimeout(2)
        conn.connect(("127.0.0.1", peer.port))
        conn.sendall(data)
        buffer = bytearray()
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                return bytes(buffer)
            buffer.extend(chunk)
            if len(buffer) > 256 * 1024:
                raise AssertionError("Reply outside test budget")


class PeerTests(unittest.TestCase):
    def test_get_exact_header_and_fragmented_reply(self):
        raw = json_response(b'{"ok":true}')
        query = b"GET /synthetic HTTP/1.0\r\nHost: localhost\r\n\r\n"
        with BoundedLoopbackPeer([raw[:12], raw[12:]]) as peer:
            self.assertEqual(request(peer, query), raw)
        self.assertEqual(peer.request, query)
        self.assertFalse(peer.thread.is_alive())

    def test_post_exact_body_and_close_delimited_reply(self):
        raw = json_response(b"{}", content_length=False)
        query = b"POST /synthetic HTTP/1.0\r\nContent-Length: 2\r\n\r\n{}"
        with BoundedLoopbackPeer([raw]) as peer:
            self.assertEqual(request(peer, query), raw)
        self.assertEqual(peer.request, query)

    def test_stalled_reply_and_cleanup(self):
        with BoundedLoopbackPeer([b"HTTP/1.0 200 OK\r\n"], hold_open_seconds=1) as peer:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as conn:
                conn.settimeout(1)
                conn.connect(("127.0.0.1", peer.port))
                conn.sendall(b"GET /synthetic HTTP/1.0\r\n\r\n")
                self.assertTrue(peer.received.wait(1))
                self.assertTrue(conn.recv(64))
                conn.settimeout(0.1)
                with self.assertRaises(TimeoutError):
                    conn.recv(64)
        self.assertFalse(peer.thread.is_alive())

    def test_budget_validation(self):
        for bad in ([], [b"x"] * 65, [b"x" * (256 * 1024 + 1)], ["text"]):
            with self.assertRaises(ValueError):
                BoundedLoopbackPeer(bad)

    def test_invalid_request_is_not_served(self):
        with self.assertRaises(AssertionError):
            with BoundedLoopbackPeer([b"reply"]) as peer:
                request(peer, b"POST /synthetic HTTP/1.0\r\nContent-Length: 99999\r\n\r\n")


if __name__ == "__main__":
    unittest.main()
