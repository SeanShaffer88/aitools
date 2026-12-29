"""Bounded synthetic HTTP peer for localhost client tests (standard library only)."""
from __future__ import annotations

import socket
import threading
import time


HEADER_CAP = 16 * 1024
BODY_CAP = 16 * 1024
RESPONSE_CAP = 256 * 1024


class BoundedLoopbackPeer:
    """One synthetic request, one response; bind only to an ephemeral IPv4 loopback port.

    The caller supplies fixed response bytes, which may deliberately be malformed.
    Request bytes stay in memory for assertions; do not use this with real credentials.
    """

    def __init__(self, fragments, *, deadline_seconds=3.0, hold_open_seconds=0.0):
        if not isinstance(fragments, (tuple, list)) or not fragments or len(fragments) > 64:
            raise ValueError("Supply 1–64 fixed response fragments")
        if not all(type(fragment) is bytes for fragment in fragments):
            raise ValueError("Fragments must be bytes")
        if sum(map(len, fragments)) > RESPONSE_CAP:
            raise ValueError("Response exceeds fixture budget")
        if not 0.1 <= deadline_seconds <= 5 or not 0 <= hold_open_seconds <= 2:
            raise ValueError("Invalid fixture timing budget")
        self.fragments = tuple(fragments)
        self.seconds = deadline_seconds
        self.hold = hold_open_seconds
        self.request = b""
        self.received = threading.Event()
        self.stop = threading.Event()
        self.error = None

    def __enter__(self):
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.listener.bind(("127.0.0.1", 0))
            self.listener.listen(1)
            self.port = self.listener.getsockname()[1]
            self.deadline = time.monotonic() + self.seconds
            self.thread = threading.Thread(target=self._serve, daemon=True,
                                           name="bounded-synthetic-loopback-peer")
            self.thread.start()
        except BaseException:
            self.listener.close()
            raise
        return self

    def _remaining(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Synthetic peer reached its deadline")
        return remaining

    def _recv(self, sock, limit):
        sock.settimeout(self._remaining())
        chunk = sock.recv(limit)
        if not chunk:
            raise ValueError("Truncated fixture request")
        return chunk

    def _receive(self, conn):
        raw = bytearray()
        while b"\r\n\r\n" not in raw:
            raw.extend(self._recv(conn, min(2048, HEADER_CAP + 1 - len(raw))))
            if len(raw) > HEADER_CAP:
                raise ValueError("Request header exceeds fixture cap")
        head, sep, body = raw.partition(b"\r\n\r\n")
        pairs = [line.partition(b":") for line in head.split(b"\r\n")[1:]]
        if any(not colon for _, colon, _ in pairs):
            raise ValueError("Invalid request header")
        lengths = [val.strip() for key, _, val in pairs if key.lower() == b"content-length"]
        if any(key.lower() == b"transfer-encoding" for key, _, _ in pairs):
            raise ValueError("Transfer encoding not supported by fixture")
        if len(lengths) > 1 or (lengths and
                (not lengths[0].isdigit() or len(lengths[0]) > 5)):
            raise ValueError("Invalid request length")
        needed = int(lengths[0]) if lengths else 0
        if needed > BODY_CAP:
            raise ValueError("Request exceeds fixture body cap")
        while len(body) < needed:
            body.extend(self._recv(conn, min(2048, needed - len(body))))
        if len(body) != needed:
            raise ValueError("Unexpected trailing request bytes")
        self.request = bytes(head + sep + body)
        self.received.set()

    def _serve(self):
        try:
            with self.listener:
                self.listener.settimeout(self._remaining())
                conn, address = self.listener.accept()
                with conn:
                    if address[0] != "127.0.0.1":
                        raise ValueError("Non-loopback peer refused")
                    self._receive(conn)
                    for fragment in self.fragments:
                        conn.settimeout(self._remaining())
                        conn.sendall(fragment)
                    if self.hold:
                        self.stop.wait(min(self.hold, self._remaining()))
        except Exception as exc:
            self.error = exc

    def __exit__(self, exc_type, exc, tb):
        self.stop.set()
        self.thread.join(self.seconds + 0.5)
        if self.thread.is_alive():
            raise AssertionError("Owned synthetic peer did not close")
        if exc_type is None:
            if self.error is not None:
                raise AssertionError("Owned synthetic peer failed") from self.error
            if not self.received.is_set():
                raise AssertionError("Synthetic request not received")


def json_response(body, *, content_length=True):
    """Build fixed JSON response bytes; suitable for synthetic fixture bodies."""
    if type(body) is not bytes or len(body) > RESPONSE_CAP - 128:
        raise ValueError("Invalid response body")
    header = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
    if content_length:
        header += b"Content-Length: " + str(len(body)).encode("ascii") + b"\r\n"
    return header + b"\r\n" + body
