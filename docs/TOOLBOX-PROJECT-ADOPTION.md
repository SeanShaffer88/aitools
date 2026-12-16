# Check project onboarding files

Use this read-only inventory when you need to find which projects have
the Toolbox handoff section. Approve the project names and roots first.
Keep the inventory file local. Do not commit private names or paths.

Use a JSON object with schema set to 1 and a projects array. Each project
has a name, an absolute local root, and an optional gate path relative to
that root. For example, a local inventory could look like this:

    {"schema":1,"projects":[{"name":"example","root":"C:/Example/Project","gate":"checks/gate.toml"}]}

Run:

    python -B tools/testing/toolbox-project-adoption.py --inventory <absolute-local-json-path>

The helper checks AGENTS.md in each named root. It requires one exact
opening marker, one exact closing marker, and the canonical Markdown
guide link between those markers. It checks only the stated gate path
and does not read the gate contents. It does not search for repositories,
run tests, contact GitHub, or edit any files.

Present means the expected handoff section or gate file was found.
Absent means the expected section or file was not found. Unknown means
the root or file could not be checked, a file was linked or not a regular
file, or no gate was named. The results do not include the absolute roots
or file contents. A gate file is not proof that any gate ran or passed.

Exit 0 means inspection completed, even if some rows are absent or
unknown. Exit 2 means the inventory itself was invalid or unavailable.
