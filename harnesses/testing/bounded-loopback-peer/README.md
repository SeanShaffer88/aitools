# Bounded synthetic loopback peer

Use this helper to test a real HTTP client's socket behavior without calling a
real local model, service, external server, or user account.

`peer.py` opens one IPv4 loopback listener at an OS-assigned ephemeral port. It
accepts one bounded synthetic request, sends fixed response chunks (including
deliberately malformed bytes if desired), and closes the owned worker within a
short deadline. The received request stays in memory for test assertions.
A fixture can hold a partial reply open briefly to test a client timeout.

From the repository root:

```sh
python -I -B harnesses/testing/bounded-loopback-peer/test_peer.py -v
```

Example from a controlled test using the module on its test import path:

```python
import socket
from peer import BoundedLoopbackPeer, json_response

with BoundedLoopbackPeer([json_response(b'{"ok":true}')]) as peer:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.settimeout(2)
        client.connect(("127.0.0.1", peer.port))
        client.sendall(b"GET /synthetic HTTP/1.0\r\n\r\n")
        received = bytearray()
        while chunk := client.recv(4096):
            received.extend(chunk)
        assert bytes(received).endswith(b'{"ok":true}')
    assert peer.request.startswith(b"GET /synthetic ")
```

Limits: 16 KiB headers and body separately, 256 KiB synthetic response,
1–64 response fragments, monotonic deadline at most five seconds, optional
stall at most two seconds, loopback only, no TLS, no compression, no incoming
chunked framing, no dynamic service/model or arbitrary subprocess. This is a
controlled test helper, not a hardened HTTP server, a proof of external network
isolation, source authenticity, actual service compatibility or inference.
Do not send personal data or credentials to the fixture. Multiple send calls
do not guarantee the OS will deliver matching receive boundaries.

Reuse the helper in the client project's own test; leave production endpoints
unchanged. Pair this evidence with an actual approved service/runtime test
when that is a release requirement. The fixture's passing self-tests do not
qualify any particular product's client. The hosted Windows and Linux suites
exercise its synthetic loopback behavior; do not assume a sandbox will allow
local socket binding.
