# Check required JUnit results

From the repository root, run:

```sh
python tools/testing/check-junit-evidence.py fixtures/testing/junit-pass.xml fixtures/testing/junit-required.json
```

List the exact required cases as JSON pairs of class name and test name.
The checker reads one UTF-8 JUnit report (up to 8 MiB), offline. Use named
test cases under standard, unnamespaced suite elements. It rejects missing
requirements, duplicate identities, skipped cases, failures, errors, and
unsupported outcome elements. Extra passing cases are allowed.

Exit 0 means the report contains passing results for all required cases. Exit 1
means the evidence is missing, invalid, or insufficient. Exit 2 means the command
arguments are invalid.

This does not run tests, establish when or where they ran, authenticate the
report, or tie it to a device or build. Preserve those records separately. Use
the checker together with the original test command's exit code.
