# Contributing To DevTools

Start with INDEX.md, the applicable domain instructions, README.md and toolkit.json.
Keep canonical resources in their domain and shared operational examples under
development/. Preserve unrelated edits and state expected behavior and tradeoffs.

For resources record exact upstream revision, license, attribution, redistribution
scope, hashes and limitations. Do not commit secrets or private project evidence.
Saved source is not permission to execute it; templates are not runtime proof.

Run the applicable actual checks, including:

```text
python development/tools/library.py audit
python development/tools/resource_coverage.py
python -m unittest discover -s development/tests -v
python -m unittest discover -s development/acquisitions/tests -v
python tests/check_knowledge.py
```

The resource validator needs Python 3.11+. Acquisition payload checks are separate:
`python development/acquisitions/verify.py verify`. Review changes before refreshing
manifests. Include commands, exit codes, evidence paths and skipped checks in PRs.
Native/device/installer checks need their declared prerequisites and task scope.
