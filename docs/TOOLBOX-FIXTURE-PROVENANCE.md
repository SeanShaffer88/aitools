# Label synthetic Toolbox fixtures and reports

Use the [reviewed inventory](../fixtures/testing/toolbox-fixture-provenance.json)
for all checked-in test inputs under `fixtures/testing/`. The inventory
itself is not an input. Both CI runners check coverage and exact bytes. Entries bind specific synthetic
inputs to their checked-in bytes. Text entries accept the two Git checkout
line-ending variants. Unlisted, missing, linked or changed inputs do not pass.

    python -B tools/testing/toolbox-fixture-provenance.py fixtures/testing/toolbox-workers/sample.py

With a configured Toolbox 0.14.0 or later, use:

    & 'E:\DevTools\Toolbox.ps1' fixture-provenance fixtures/testing/toolbox-workers/sample.py

Use `--json` to save machine-readable provenance beside a separate harness
output. Supply all fixture paths that you intend to check, up to 64 per call. Exit 0 verifies
all named inputs; exit 1 leaves one or more inputs unverified; exit 2 is
invalid input or inventory error. This is a convenience check for a trusted
checkout, not protection against concurrent changes or an untrusted writer.

For a human-facing copy of a harness report, add **SYNTHETIC TEST OUTPUT**
as the first line only if you verified that the run used synthetic inputs
and no live project data. Keep the original result unchanged. For JSON,
binary files, or signed evidence, save a separate label beside the output.
Do not prepend text to the original, change a schema, or edit vendored files.
This scope does not include other fixture trees, third-party files, or
reports created at runtime. This check verifies fixture bytes, not harness execution, output provenance,
or the absence of secrets. It does not certify any other fixture or report.
