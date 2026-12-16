# Godot headless unit test starter

Use PowerShell on Windows. Install Godot 4.7.x and put its launcher on PATH as godot.cmd, or pass -Godot with a path to a working executable or launcher.

Run .\Invoke-GutStarter.ps1. It imports the example, runs two checks, and writes a new JUnit report in reports. It refuses a missing report, a missing or duplicate test, a skipped test, and a test failure. Run with -NegativeControl to make one assertion fail and check that the runner detects it. This sample expects exactly two named checks. Update that list before adapting it to another project.

## GUT dependency

The local starter already has GUT. For a fresh copy, use GUT v9.7.1 from https://github.com/bitwes/Gut/releases/tag/v9.7.1. The source pin is aeb5d4f3f7f0a6c9b5e178876d6c99b791fda605. Download https://codeload.github.com/bitwes/Gut/zip/aeb5d4f3f7f0a6c9b5e178876d6c99b791fda605 and verify its SHA-256 is 840382C1F3170AD9F039F4BBBCF94C922547792EA290227EC09C7B509E899D58. Extract it outside the project. Copy the extracted addons/gut folder to this project's addons/gut. Keep the included license.

## Verification limits

Godot 4.7.2 on Windows: both sample cases passed. The negative control reported one expected failure and Godot exit code 1. This checks script logic and report handling. It does not verify graphics, audio, input devices, exports, or live game behavior.
