#!/usr/bin/env python3
"""Check a public GitHub release or a local release JSON file; see --help."""

import argparse
from http.client import HTTPException
import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_BYTES = 2 * 1024 * 1024
SOCKET_TIMEOUT_SECONDS = 8
GITHUB_API_VERSION = "2026-03-10"
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
VERSION = re.compile(
    r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*))?"
    r"(?:\+[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?"
)


class UnknownRelease(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def version_key(value):
    """Return a SemVer precedence key; a leading v and build labels are ignored."""
    if not isinstance(value, str) or len(value) > 128:
        raise ValueError("invalid version")
    match = VERSION.fullmatch(value)
    if not match:
        raise ValueError("invalid version")
    major, minor, patch, prerelease = match.groups()
    identifiers = []
    if prerelease:
        for part in prerelease.split("."):
            if part.isdigit():
                if len(part) > 1 and part.startswith("0"):
                    raise ValueError("invalid numeric pre-release identifier")
                identifiers.append((0, int(part)))
            else:
                identifiers.append((1, part))
    return (int(major), int(minor), int(patch), not prerelease, tuple(identifiers))


def validate_repo(value):
    if not REPO.fullmatch(value):
        raise argparse.ArgumentTypeError("use a public GitHub repository as OWNER/REPO")
    _, name = value.split("/")
    if name in {".", ".."} or name.lower().endswith(".git"):
        raise argparse.ArgumentTypeError("use the repository name without .git")
    return value


def read_limited(stream):
    payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise UnknownRelease("feed_too_large", "Release metadata exceeds 2 MiB.")
    try:
        return json.loads(payload.decode("utf-8-sig"))
    except (UnicodeError, ValueError, RecursionError):
        raise UnknownRelease("invalid_json", "Release metadata is not valid UTF-8 JSON.") from None


def offline_release(path):
    try:
        with path.open("rb") as stream:
            return read_limited(stream)
    except OSError:
        raise UnknownRelease("file_unavailable", "Cannot read the release JSON file.") from None


def github_release(repo):
    request = Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "aitools-check-update",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
        },
    )
    try:
        # Only this read-only endpoint is allowed. Never follow release or asset URLs.
        with build_opener(NoRedirects()).open(request, timeout=SOCKET_TIMEOUT_SECONDS) as response:
            return read_limited(response)
    except HTTPError as exc:
        code = exc.code
        limited = code == 429 or (
            code == 403 and (exc.headers or {}).get("X-RateLimit-Remaining") == "0"
        )
        exc.close()
        if limited:
            raise UnknownRelease("rate_limited", "GitHub limited update checks. Try again later.") from None
        if code == 404:
            raise UnknownRelease("not_found", "Repository or public stable release not found.") from None
        if 300 <= code < 400:
            raise UnknownRelease("redirect", "Use the current GitHub repository name; redirects are not followed.") from None
        raise UnknownRelease("http_error", f"GitHub returned HTTP {code}.") from None
    except (OSError, HTTPException):
        raise UnknownRelease("network_error", "Cannot reach GitHub or read its response.") from None


def stable_tag(release):
    if not isinstance(release, dict):
        raise UnknownRelease("invalid_feed", "Expected one GitHub release object.")
    draft = release.get("draft")
    prerelease = release.get("prerelease")
    if type(draft) is not bool or type(prerelease) is not bool:
        raise UnknownRelease("invalid_feed", "Release flags are missing or invalid.")
    if draft or prerelease:
        raise UnknownRelease("not_stable", "Release is a draft or pre-release.")
    tag = release.get("tag_name")
    try:
        key = version_key(tag)
    except ValueError:
        raise UnknownRelease("unsupported_tag", "Release tag is not a supported SemVer version.") from None
    if not key[3]:
        raise UnknownRelease("not_stable", "Release tag names a pre-release.")
    return tag, key


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check one latest stable release without downloading an update.")
    parser.add_argument("--installed", required=True, metavar="VERSION", help="Installed SemVer version, e.g. 1.2.3.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--repo", type=validate_repo, metavar="OWNER/REPO", help="Read public GitHub release metadata over HTTPS.")
    source.add_argument("--release-json", type=Path, metavar="FILE", help="Read a local GitHub release object without network access.")
    parser.add_argument("--json", action="store_true", help="Print one JSON object.")
    args = parser.parse_args(argv)
    try:
        installed = version_key(args.installed)
    except ValueError:
        parser.error("--installed must be a SemVer version, e.g. 1.2.3 or v1.2.3-rc.1")

    result = {
        "status": "unknown",
        "source": "github" if args.repo else "file",
        "installed": args.installed,
        "latest": None,
        "release_url": None,
        "error": None,
        "message": None,
    }
    try:
        release = github_release(args.repo) if args.repo else offline_release(args.release_json)
        tag, latest = stable_tag(release)
        result["latest"] = tag
        if args.repo:
            result["release_url"] = f"https://github.com/{args.repo}/releases/tag/{quote(tag, safe='')}"
        if latest > installed:
            result["status"] = "update_available"
            result["message"] = f"Update available: {args.installed} -> {tag}."
        elif latest == installed:
            result["status"] = "up_to_date"
            result["message"] = f"{args.installed} matches the stable release."
        else:
            result["status"] = "installed_newer"
            result["message"] = f"{args.installed} is newer than stable release {tag}."
    except UnknownRelease as exc:
        result["error"] = exc.code
        result["message"] = str(exc)
    if args.json:
        print(json.dumps(result))
    else:
        print(result["message"])
    return 1 if result["status"] == "unknown" else 0


if __name__ == "__main__":
    sys.exit(main())
