# Find a Toolbox source tool

Search the compact catalog on your computer without running a listed tool.

    python -B tools/testing/toolbox-find.py "junit report" --format text

On the configured Windows Toolbox, run:

    & 'E:\DevTools\Toolbox.ps1' find "junit report" --format text

Use an exact tool name or short keywords. The search ranks exact names first, then path matches and summary words. Use --category testing or --platform windows to narrow the results. A platform filter excludes tools whose platforms are not reviewed. JSON is the default. Use --limit from 1 to 12.

Results describe source tools, not installation readiness. All 250 entries in
the current source catalog have a summary, platform, and prerequisite notes.
The platform is the host route, not the artifact target. For example, a Linux
script can prepare a Windows template without testing it on Windows.
Requirements distinguish optional helpers and the inputs for the selected action.
Check the actual project's instructions for pinned versions. Internal modules
are listed for source discovery. Do not run them as user commands.

Older catalogs can still show unknown values. Use Toolbox status to check
registered tool paths. The search does not start a tool, read a project,
or contact the network.

Exit 0 means a match. Exit 1 means no matches. Exit 2 means invalid arguments or catalog data.
