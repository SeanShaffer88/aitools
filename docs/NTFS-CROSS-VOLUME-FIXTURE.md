# NTFS cross-volume fixture

Use this helper to check what a Windows file operation preserves across two fixed NTFS volumes. It prepares one small synthetic file with ordinary data, a benign named stream, and a known UTC last-write time. It does not run the operation, launch a command, or delete anything. Use only directories you own for disposable test files.

## Example

From the repository root, on Windows 11 x64 with Python 3.12 or later:

~~~powershell
$tool = '.\tools\windows\ntfs-cross-volume-fixture.py'
$source = 'C:\FixtureScratch'
$destination = 'D:\FixtureScratch'
python $tool create $source $destination --dry-run
$created = python $tool create $source $destination | ConvertFrom-Json
$created.relative_file
~~~

Supply existing scratch roots on different fixed NTFS volumes. Replace the example drive letters with your own. The helper rejects a volume root, linked parents, and paths to the same underlying volume. Dry run checks the roots but does not make either fixture directory. The real run creates a uniquely named child folder under **both** roots. The source child contains the generated sample, and both contain scope markers. It does not replace existing folders or files.

Use the program you are testing to move **only** the returned relative file from the source root to the same relative location in the destination root. Do not move either scope marker. Then run:

~~~powershell
python $tool report $source $destination $created.fixture_id
~~~

Compare the two sides. A typical supported move leaves the source absent and the destination present. The report checks default bytes, the synthetic named stream, and the original last-write time separately. A new native file identity is normal after a copy to another volume; it is not an automatic failure. The identity token is salted by fixture ID and useful only for comparisons within this fixture. Reports include no absolute paths or file contents. Exit 0 means the report was obtained, not that all comparison fields match.

For a synthetic negative control, use a test program that copies only the ordinary bytes into the destination fixture file. The default-byte comparison should match and the named-stream comparison should not. After review, remove the exact two generated fixture folders yourself if no longer needed. A failed creation may leave a partial fixture; the helper never cleans up automatically.

## What it does not prove

This test checks one tiny fixture on two local NTFS volumes. It is not a user-file inspection tool, a copy validation tool for arbitrary metadata, or a product release gate by itself. It does not check all named streams, permissions, creation/access times, encryption, reparse-transition races, cancellation, or crash recovery. Run it only with exclusive use of the fixture directories; it is not designed to defend against another process replacing their parents between calls.
