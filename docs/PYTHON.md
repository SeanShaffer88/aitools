# Python tooling

Python tools prefer the standard library; optional project dependencies belong
in the project's own virtual environment.

- `tools/python/`: venv setup, project scaffolding, lint, requirements freeze,
  runner, and AST audit (`py-audit`).
- `templates/python/`: project metadata starter.
- `vendor/python/`: permissively licensed Bottle and Tomli modules; license files are adjacent.
- `vendor/aitools-orig/python/`: original MIT `tiny_ecs`, `tiny_fsm`, and `tiny_retry` modules.
- `harnesses/`: Python validators and tests across repository domains.

Run `bash tools/python/py-audit.sh <directory>` for syntax-only AST checks.
Run `bash tools/ci/run-all-checks.sh` for repository-wide verification.
