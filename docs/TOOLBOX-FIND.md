# Find a Toolbox source tool

Search the compact catalog on your computer without running a listed tool.

    python -B tools/testing/toolbox-find.py "junit report" --format text

On the configured Windows Toolbox, run:

    & 'E:\DevTools\Toolbox.ps1' find "junit report" --format text

Use an exact tool name or short keywords. The search ranks exact names first, then path matches and summary words. Use --category testing or --platform windows to narrow the results. A platform filter excludes tools whose platforms are not reviewed. JSON is the default. Use --limit from 1 to 12.

Results describe source tools, not installation readiness. Unknown metadata stays unknown. Use Toolbox status to check registered tool paths. The command does not read a project, start a process, or contact the network.

Exit 0 means a match. Exit 1 means no matches. Exit 2 means invalid arguments or catalog data.
