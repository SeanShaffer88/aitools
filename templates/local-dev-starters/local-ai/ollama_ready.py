"""Read the local Ollama model list before starting a terminal AI job."""
import argparse
import http.client
import json
import re

HOST = "127.0.0.1"
MAX_BODY = 64 * 1024
DEFAULT_MODEL = "qwen2.5-coder:7b"


def check(port, model):
    conn = http.client.HTTPConnection(HOST, port=port, timeout=2)
    try:
        conn.request("GET", "/api/tags")
        with conn.getresponse() as response:
            if response.status != 200:
                return "invalid_response"
            data = response.read(MAX_BODY + 1)
    except ConnectionRefusedError:
        return "unreachable"
    except TimeoutError:
        return "unreachable"
    except (OSError, http.client.HTTPException, ValueError):
        return "invalid_response"
    finally:
        conn.close()
    if len(data) > MAX_BODY:
        return "invalid_response"
    try:
        report = json.loads(data)
    except (UnicodeError, ValueError, RecursionError):
        return "invalid_response"
    if not isinstance(report, dict) or not isinstance(report.get("models"), list):
        return "invalid_response"
    items = report["models"]
    if any(not isinstance(item, dict) or not isinstance(item.get("name"), str) for item in items):
        return "invalid_response"
    matches = [item for item in items if item["name"] == model]
    if not matches:
        return "model_missing"
    if len(matches) != 1:
        return "invalid_response"
    item = matches[0]
    if item.get("remote_model") or item.get("remote_host"):
        return "remote_model_refused"
    digest = item.get("digest")
    size = item.get("size")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        return "invalid_response"
    if type(size) is not int or size <= 0:
        return "invalid_response"
    return "ready"


MESSAGES = {
    "ready": "The local model is listed. No prompt was sent.",
    "unreachable": "Cannot reach local Ollama. No AI job started.",
    "invalid_response": "Ollama did not return a valid local model list. No AI job started.",
    "model_missing": "Ollama did not list the requested local model. No AI job started.",
    "remote_model_refused": "The requested model uses a remote endpoint. No AI job started.",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be 1 through 65535")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,95}:[A-Za-z0-9][A-Za-z0-9._-]{0,48}", args.model):
        parser.error("use an exact model name and tag")
    status = check(args.port, args.model)
    print(json.dumps({"status": status, "message": MESSAGES[status]}, separators=(",", ":")))
    return int(status != "ready")


if __name__ == "__main__":
    raise SystemExit(main())
