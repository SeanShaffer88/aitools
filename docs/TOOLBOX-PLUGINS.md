# Toolbox recipes

A recipe is a local JSON file that names an approved offline check and
its input files. It does not load a program, start a worker, or run a
command. Use one trusted folder with no more than 64 recipe files.

Example (PowerShell, from the repository):

    $root = (Resolve-Path fixtures/testing/toolbox-plugins).Path
    python -B tools/testing/toolbox-plugins.py --catalog $root list
    python -B tools/testing/toolbox-plugins.py --catalog $root validate
    python -B tools/testing/toolbox-plugins.py --catalog $root preview sample-junit --evidence-root $root

Version 1 accepts exactly schema, id, adapter, and inputs. Supported
adapters are junit-evidence (report and required) and gate-failure-brief
(run, log, and revision). A revision must be a full 40-digit Git commit.
Use lowercase recipe IDs and short relative file paths. Links, traversal,
duplicate names, duplicate JSON keys, and unknown fields are refused.

Preview checks the paths and reports the recipe, evidence, and tool
digests. Review that plan. Use run with the same recipe, evidence root,
and --approve-sha256 to run only the named offline check. The check reads
a private temporary copy, not files in the project tree. The output gives
the check status and does not print the underlying log or test report.

The recipe cannot load a new executable or module. It cannot apply a
change, execute project code, use credentials, or publish files.
Exit 0 means success, exit 1 means a check did not pass, and exit 2
means the request was refused. A failure brief does not pass a failed test.
