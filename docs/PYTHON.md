# Python tooling

Standard-library-first helpers; heavy linters (ruff) are external-only packages
installed into the venv.

| Task | Tool |
| --- | --- |
| Create a venv + install requirements | `tools/python/setup-venv.(ps1\|sh)` |
| Scaffold a new Python project (pyproject + src layout + venv) | `tools/python/new-python-project.sh` |
| Lint/format Python (ruff if present, else py_compile fallback) | `tools/python/lint-python.sh` |
| Freeze requirements.txt from the active venv | `tools/python/freeze-requirements.(ps1\|sh)` |
| Run a module/script with the project venv | `tools/python/run-with-venv.sh` |

Layout convention for projects scaffolded here:

```
mytool/
├── pyproject.toml
├── README.md
├── src/mytool/__init__.py
├── tests/
└── .venv/            (git-ignored)
```

`templates/python/pyproject.toml` is the starting point.
