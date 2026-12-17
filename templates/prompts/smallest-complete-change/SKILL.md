---
name: smallest-complete-change
description: Use for scoped code fixes or small features when existing project commands, interfaces, or dependencies can satisfy the request. Do not use size as a reason to omit a requirement or skip a check.
---

# Make the smallest complete change

1. State what must change and what must stay the same. Find the current entry point, its callers, and a test for the behavior.
2. Look for an existing command, library feature, or project helper. Reuse one only if it has the required behavior. Add a dependency or new layer only when the current options cannot meet a requirement.
3. Change only the files that the fix needs. Keep validation, errors, security, accessibility, and compatibility that the project requires.
4. Test the old failure and the new behavior. Run the project checks that apply. Report which checks did not run.

Example: A launcher passes the wrong output path. Check the current path helper and its tests before adding a new parser. If the helper supports the required path, correct the caller. Test both a valid and an invalid path. Keep the existing checks for spaces and missing files.
