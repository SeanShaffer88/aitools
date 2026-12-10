# Draft simpler project prose locally

Use `tools/writing/ste-draft.py` when reviewing text for a project that requires
ASD-STE100 Simplified Technical English. It applies **only the phrase replacements
the project explicitly supplies**. It does not translate between languages, provide
the official dictionary, check the full standard or certify the result.

Set the project scope, pin the standard edition and choose a qualified reviewer
using the [DevTools project kit](https://github.com/SeanShaffer88/DevTools/tree/main/development/templates/asd-ste100).
Keep the authorized standard and each project’s reviewed vocabulary in their
approved locations. Do not copy the official dictionary into the rule file.

## Preview, then review a separate draft

Try the built-in example from the aitools checkout. It proposes one change in the prose and leaves the fenced literal untouched.

```text
python tools/writing/ste-draft.py fixtures/writing/ste-source.example.md --rules fixtures/writing/ste-rules.example.json --dry-run
```

Create a project-owned JSON file such as `ste-rules.json`. For example:

```json
[
  {"original": "in order to", "replacement": "to"}
]
```

The tool matches exact case. This example is a candidate edit, not a universal substitution or an official
STE rule. An author or reviewer should approve the mapping and read each result
in context. From an aitools checkout, run:

```text
python tools/writing/ste-draft.py ../MyProject/docs/install.md --rules ../MyProject/ste-rules.json --dry-run
python tools/writing/ste-draft.py ../MyProject/docs/install.md --rules ../MyProject/ste-rules.json --candidate ../MyProject/docs/install.draft.md
```

Use the JSON report to locate suggested edits. The tool works on one explicit
UTF-8 Markdown or text file at a time. It does not search the project, send text
anywhere, change originals, or overwrite a candidate. It conservatively leaves
verbatim and complex Markdown alone; it is not a Markdown renderer or a
tool for editing code or localization catalogs. Review any skipped material
separately. Do not share reports containing private text without review.

Compare the draft to the source. Keep the same technical meaning, warnings,
conditions, ordering and exact names. Use the project's pinned standard, its
approved terminology, any required checker and a qualified human review before
calling the result compliant. Keep approved edits separate from the draft.
