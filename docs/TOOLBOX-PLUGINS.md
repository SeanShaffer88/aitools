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

Preview checks the paths and reports the recipe file digest. It does not
interpret evidence or approve a release. A digest identifies the recipe
bytes, not a trusted author or the evidence bytes. Plan output includes
relative input names; inspect it before sharing. To run a check, use
the separately approved local evidence handoff. This CLI never runs it.

Exit 0 means the catalog is valid or the preview is ready. Exit 2 means
the request was refused.
