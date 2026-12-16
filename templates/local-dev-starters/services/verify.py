import json
import sys
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def main(arguments):
    if len(arguments) != 1:
        raise SystemExit("Usage: python verify.py http://127.0.0.1:PORT")
    endpoint = urlsplit(arguments[0])
    if (endpoint.scheme != "http" or endpoint.hostname != "127.0.0.1"
            or not endpoint.port or endpoint.username or endpoint.password
            or endpoint.path or endpoint.query or endpoint.fragment):
        raise SystemExit("Supply a local endpoint, with no path or credentials.")
    opener = build_opener(ProxyHandler({}), NoRedirect())
    cases = {
        "/health": (200, {"status": "ok"}),
        "/v1/items": (200, {"items": [{"id": "sample-1", "name": "Test lantern"}]}),
        "/v1/failure": (503, {"error": "synthetic_unavailable"}),
        "/not-a-route": (404, {"error": "not_found"}),
    }
    for route, expected in cases.items():
        try:
            response = opener.open(arguments[0] + route, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            actual = (response.status, json.loads(response.read(4096)))
            if actual != expected or response.headers.get_content_type() != "application/json":
                raise SystemExit(f"FAIL {route}: {actual!r}")
        print(f"PASS {route}: {expected[0]}")


if __name__ == "__main__":
    main(sys.argv[1:])
