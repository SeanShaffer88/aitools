"""Offline tests for the repository runner prerequisite report."""

from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "ci" / "check-prerequisites.py"
spec = importlib.util.spec_from_file_location("ci_prerequisites", SCRIPT)
check = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = check
spec.loader.exec_module(check)


class VersionParsing(unittest.TestCase):
    def test_extracts_versions_and_compares_padded_components(self):
        self.assertEqual(check.parse_version("GNU bash, version 5.2.26(1)-release"), (5, 2, 26))
        self.assertEqual(check.parse_version("git version 2.43.0"), (2, 43, 0))
        self.assertEqual(check.parse_version("PowerShell 7.5.2"), (7, 5, 2))
        self.assertIsNone(check.parse_version("not a version"))
        self.assertTrue(check.meets_minimum((3, 12), (3, 12, 0)))
        self.assertFalse(check.meets_minimum((3, 11, 9), (3, 12)))


class RequirementReport(unittest.TestCase):
    def versions(self, platform):
        names = {"git", "cargo", "rustc"}
        names.add("bash" if platform == "linux" else "pwsh")
        if platform == "linux":
            names.add("g++")
        return names

    def run_inspect(self, platform, available, python_version=(3, 12, 1), outdated=None):
        outdated = outdated or {}
        output = io.StringIO()

        def finder(command):
            return f"/fake/{command}" if command in available else None

        def runner(args, **kwargs):
            command = Path(args[0]).name
            version = outdated.get(command)
            if version is None:
                version = {
                    "git": "git version 2.45.1",
                    "bash": "GNU bash, version 5.2.26(1)-release",
                    "cargo": "cargo 1.87.0",
                    "rustc": "rustc 1.87.0",
                    "pwsh": "PowerShell 7.5.2",
                    "g++": "g++ (GCC) 13.3.0",
                }[command]
            return SimpleNamespace(returncode=0, stdout=version, stderr="")

        with redirect_stdout(output):
            failures, warnings = check.inspect(platform, python_version, finder, runner)
        return failures, warnings, output.getvalue()

    def test_reports_all_missing_required_tools_at_once(self):
        failures, warnings, text = self.run_inspect("linux", set())
        self.assertEqual(len(failures), 4)  # Required command checks; Python is supplied by this process
        self.assertEqual(len(warnings), 1)  # optional g++
        self.assertIn("Git: command 'git' not found", text)
        self.assertIn("Cargo: command 'cargo' not found", text)
        self.assertIn("Rust compiler: command 'rustc' not found", text)
        self.assertIn("g++ C++20 compiler", text)

    def test_passes_with_required_linux_tools_and_reports_optional_compiler(self):
        failures, warnings, text = self.run_inspect("linux", self.versions("linux") - {"g++"})
        self.assertEqual(failures, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("g++ C++20 compiler", warnings[0])
        self.assertNotIn("[MISSING]", text)

    def test_checks_windows_tools_without_requiring_bash_or_gplusplus(self):
        failures, warnings, text = self.run_inspect("windows", self.versions("windows"))
        self.assertEqual(failures, [])
        self.assertEqual(warnings, [])
        self.assertIn("PowerShell 7.5.2", text)
        self.assertNotIn("Bash", text)

    def test_reports_old_python_and_git_versions(self):
        failures, _, text = self.run_inspect(
            "linux", self.versions("linux"), python_version=(3, 11, 8),
            outdated={"git": "git version 1.9.5"},
        )
        self.assertTrue(any("Python 3.11.8" in item for item in failures))
        self.assertTrue(any("Git 1.9.5" in item for item in failures))
        self.assertIn("required >= 3.12", text)
        self.assertIn("required >= 2.0", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
