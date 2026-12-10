#!/usr/bin/env python3
"""Offline release checker tests, including the real CLI entry point."""

import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools/publishing/check-update.py"
FIXTURE = ROOT / "fixtures/publishing/latest-stable.json"
SPEC = importlib.util.spec_from_file_location("check_update", TOOL)
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)


class Versions(unittest.TestCase):
    def test_semver_precedence(self):
        ascending = [
            "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
            "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "v1.0.0", "1.9.0", "1.10.0",
        ]
        keys = [CHECK.version_key(value) for value in ascending]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), len(keys))
        self.assertEqual(CHECK.version_key("v1.0.0+build.7"), CHECK.version_key("1.0.0"))

    def test_invalid_versions(self):
        for value in ("latest", "1.2", "1.2.3.4", "01.2.3", "1.2.3-01", "1.2.3-", "1.2.3+",
                      " 1.2.3", "1.2.3\n", "1.2.3+" + "0" * 128):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    CHECK.version_key(value)


class ReleaseSources(unittest.TestCase):
    def test_bounded_valid_json(self):
        self.assertEqual(CHECK.read_limited(io.BytesIO(b'{"a":1}')), {"a": 1})
        with patch.object(CHECK, "MAX_BYTES", 6):
            with self.assertRaises(CHECK.UnknownRelease) as exc:
                CHECK.read_limited(io.BytesIO(b'{"a":1}'))
            self.assertEqual(exc.exception.code, "feed_too_large")
        for bad in (b"{bad}", b"\xff", b"[" * 3000):
            with self.subTest(size=len(bad)):
                with self.assertRaises(CHECK.UnknownRelease) as exc:
                    CHECK.read_limited(io.BytesIO(bad))
                self.assertEqual(exc.exception.code, "invalid_json")

    def test_public_metadata_request_does_not_follow_url_or_send_credentials(self):
        data = FIXTURE.read_bytes()
        with patch.object(CHECK, "build_opener") as build:
            build.return_value.open.return_value = io.BytesIO(data)
            self.assertEqual(CHECK.github_release("sample/example")["tag_name"], "v1.10.0")
            request = build.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url, "https://api.github.com/repos/sample/example/releases/latest")
            self.assertEqual(request.get_method(), "GET")
            self.assertIsNone(request.get_header("Authorization"))
            build.return_value.open.assert_called_once()
            self.assertIsInstance(build.call_args.args[0], CHECK.NoRedirects)
            self.assertIsNone(build.call_args.args[0].redirect_request(
                request, None, 301, "", {}, "https://example.invalid/"
            ))

    def test_unavailable_github_is_unknown(self):
        url = "https://api.github.com/repos/sample/example/releases/latest"
        for problem, expected in (
            (HTTPError(url, 404, "", {}, None), "not_found"),
            (HTTPError(url, 429, "", {}, None), "rate_limited"),
            (HTTPError(url, 403, "", {"X-RateLimit-Remaining": "0"}, None), "rate_limited"),
            (HTTPError(url, 301, "", {}, None), "redirect"),
            (HTTPError(url, 503, "", {}, None), "http_error"),
            (URLError("private details which must not be printed"), "network_error"),
            (CHECK.HTTPException("incomplete read"), "network_error"),
        ):
            with self.subTest(expected=expected), patch.object(CHECK, "build_opener") as build:
                build.return_value.open.side_effect = problem
                with self.assertRaises(CHECK.UnknownRelease) as exc:
                    CHECK.github_release("sample/example")
                self.assertEqual(exc.exception.code, expected)
                self.assertNotIn("private details", str(exc.exception))

    def test_stable_tag_requires_published_stable_flags_and_version(self):
        for feed, error in (
            ([], "invalid_feed"),
            ({"tag_name": "v1.2.3"}, "invalid_feed"),
            ({"tag_name": "v1.2.3", "draft": 0, "prerelease": False}, "invalid_feed"),
            ({"tag_name": "v1.2.3", "draft": True, "prerelease": False}, "not_stable"),
            ({"tag_name": "v1.2.3", "draft": False, "prerelease": True}, "not_stable"),
            ({"tag_name": "v1.2.3-rc.1", "draft": False, "prerelease": False}, "not_stable"),
            ({"tag_name": "release", "draft": False, "prerelease": False}, "unsupported_tag"),
        ):
            with self.subTest(error=error):
                with self.assertRaises(CHECK.UnknownRelease) as exc:
                    CHECK.stable_tag(feed)
                self.assertEqual(exc.exception.code, error)

    def test_file_mode_never_builds_an_http_client(self):
        with patch.object(CHECK, "build_opener", side_effect=AssertionError("unexpected network")):
            with patch("sys.stdout", new=io.StringIO()) as output:
                self.assertEqual(CHECK.main(["--release-json", str(FIXTURE), "--installed", "1.9.0", "--json"]), 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["status"], "update_available")
            self.assertIsNone(result["release_url"])

    def test_online_output_uses_canonical_release_url_not_feed_url(self):
        with patch.object(CHECK, "github_release", return_value=json.loads(FIXTURE.read_bytes())):
            with patch("sys.stdout", new=io.StringIO()) as output:
                self.assertEqual(CHECK.main(["--repo", "sample/example", "--installed", "1.0.0", "--json"]), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["release_url"], "https://github.com/sample/example/releases/tag/v1.10.0")

    def test_rate_limit_reports_unknown_cli_exit(self):
        with patch.object(CHECK, "github_release", side_effect=CHECK.UnknownRelease("rate_limited", "Try later.")):
            with patch("sys.stdout", new=io.StringIO()) as output:
                self.assertEqual(CHECK.main(["--repo", "sample/example", "--installed", "1.0.0", "--json"]), 1)
        result = json.loads(output.getvalue())
        self.assertEqual((result["status"], result["error"], result["latest"]), ("unknown", "rate_limited", None))


class Cli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(TOOL), *args], cwd=ROOT,
                              capture_output=True, text=True, timeout=10, check=False)

    def test_cli_statuses_are_parseable_and_deterministic(self):
        for installed, expected in (("1.9.0", "update_available"), ("1.10.0-rc.1", "update_available"),
                                    ("1.10.0+local", "up_to_date"), ("1.10.1", "installed_newer")):
            with self.subTest(installed=installed):
                args = ("--release-json", str(FIXTURE), "--installed", installed, "--json")
                run = self.run_cli(*args)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(run.stderr, "")
                result = json.loads(run.stdout)
                self.assertEqual((result["status"], result["latest"], result["source"]),
                                 (expected, "v1.10.0", "file"))
                self.assertIsNone(result["release_url"])
                self.assertEqual(run.stdout, self.run_cli(*args).stdout)

    def test_missing_or_malformed_fixture_is_unknown_without_leaking_path(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture private name.json"
            for expected in ("file_unavailable", "invalid_json"):
                if expected == "invalid_json":
                    path.write_bytes(b"not json")
                run = self.run_cli("--release-json", str(path), "--installed", "1.0.0", "--json")
                self.assertEqual(run.returncode, 1)
                self.assertEqual(run.stderr, "")
                self.assertNotIn(str(path), run.stdout)
                outcome = json.loads(run.stdout)
                self.assertEqual((outcome["status"], outcome["error"]), ("unknown", expected))
                self.assertIsNone(outcome["latest"])

    def test_bad_usage_is_exit_two(self):
        for args in (
            ("--installed", "latest", "--release-json", str(FIXTURE)),
            ("--installed", "1.0.0", "--repo", "https://example.invalid/not-a-repo"),
            ("--installed", "1.0.0", "--repo", "sample/.."),
            ("--installed", "1.0.0", "--repo", "sample/example", "--release-json", str(FIXTURE)),
        ):
            with self.subTest(args=args):
                run = self.run_cli(*args, "--json")
                self.assertEqual(run.returncode, 2)
                self.assertEqual(run.stdout, "")
                self.assertIn("error:", run.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
