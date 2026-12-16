# Folder-export CLI contract tests

This test suite runs a trusted Python folder-export program on temporary synthetic data. It does not contain an export program.

PowerShell:

    $env:FOLDER_DUMP_SCRIPT = 'C:\path\to\your-exporter.py'
    python tools/testing/folder-export-cli-tests.py -v

POSIX shell:

    FOLDER_DUMP_SCRIPT=/path/to/your-exporter.py python3 tools/testing/folder-export-cli-tests.py -v

The target must accept SOURCE, -o OUTPUT, --tree-only, --max-file-bytes, --max-output-bytes and --max-entries. The suite expects exit code 0 for a saved report, 1 for a refused destination, and 2 for an invalid argument. The report must identify skips and limits. The fixtures include UTF-8 and UTF-16 text, generated secret-like names, oversized and binary files, an output directory conflict, and an existing output file. All fixture names and contents are synthetic.

The link test is skipped if the account cannot create a symbolic link. Windows also checks a native directory junction and requires PowerShell 7. A passed run verifies only this CLI contract on these fixtures. It is not a GUI, privacy, or filesystem race certification. Run only a trusted target because the suite executes the script with your account permissions.
