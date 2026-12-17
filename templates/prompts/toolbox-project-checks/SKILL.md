---
name: toolbox-project-checks
description: Use to select and verify build, test, or staged release checks for a project that uses the shared Toolbox. Does not publish, install, or waive a required check.
---

# Check a Toolbox project

1. Read the project's instructions and use its approved tool versions. Use the [shared Toolbox guide](https://github.com/SeanShaffer88/aitools/blob/main/docs/LOCAL-TOOLBOX.md) for discovery.
2. For a saved Git change, preview its checks with the project recipe. Keep every required check. A code map can add a suggestion. It cannot remove a check.
3. Run only the named checks within the request. Protect the original checkout. For a package, verify that the exact staged files match the recorded build and test evidence. Do not upload the files.
4. Report the revision, checks run, limits, and skipped checks. A local result does not replace a native or release test unless it proves the same behavior.

Example: For an installer change, preview the project checks, run the named installer check in a separate work area, and compare the staged package with the evidence. Leave publication outside this skill.
