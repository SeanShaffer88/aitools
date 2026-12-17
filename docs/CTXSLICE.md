# ctxslice, ctxroute and ctxstats

Use **ctxslice** to extract small, local context packets from staged Git
changes, Python or Rust declarations, and saved build logs. It does not call
a model, run a build command, or modify the worktree. Python 3.11+ is enough;
Git is used for diff, saved source, and optional tracked-neighbor discovery.

## Run the synthetic example

From the repository root:

    python -B tools/testing/ctxslice.py errors --root fixtures/testing/ctxslice --log fixtures/testing/ctxslice/build.txt --budget 400
    python -B tools/testing/ctxslice.py symbol --root fixtures/testing/ctxslice --file runner.rs --name run_job --hops 0 --budget 400
    python -B tools/testing/ctxslice.py packet --root fixtures/testing/ctxslice --goal "explain run_job type mismatch" --files runner.rs --err fixtures/testing/ctxslice/build.txt --budget 500

The example log has two repeats of one Rust diagnostic and 120 passing
lines. The packet groups the repeats and includes only bounded source spans.

## Select the input

- **diff:** `diff --root <worktree> --base HEAD --budget 4000` reads the
  staged Git index against the base commit. To inspect unstaged content,
  use `--working --file src/runner.rs` with explicit paths. This compares
  named files in Python and does not run Git clean filters against them.
- **symbol:** `symbol --root <worktree> --file src/runner.rs --name run_job --hops 1`.
  Python uses its AST. Rust uses lexical declaration boundaries. Direct
  references and possible callers are candidate matches, not compiler
  name resolution.
  Add `--revision <full-commit-id>` to read the named file from a saved
  local commit. This mode uses `--hops 0`. It does not read the Git index
  or worktree file, use a filter, or fetch a missing object. The output
  records the commit ID and `snapshot: commit`. Git links, directories,
  missing objects, and names that are not full commit IDs are refused.
- **errors:** `errors --root <worktree> --log build.txt --budget 3000`.
  Run a reviewed GateRunner gate or the repository's native check separately.
  Save its output and give the saved log to ctxslice. There is no shell or
  arbitrary `--cmd` option. ANSI color and timestamp prefixes are ignored.
  The first usable location per recognized diagnostic can supply a source
  window. Rust, GCC/Clang, MSBuild and basic Python/test formats are recognized.
- **packet:** `packet --root <worktree> --goal "explain the timeout" --files src/runner.rs,src/main.rs --err build.txt`.
  Uses only named files and supported log locations. Goal matching is lexical,
  not semantic.

JSON is the default. Add `--format md` for a human-readable view,
`--pad 0..20` to change context windows, or `--budget 128..12000` to change
the estimated token budget. The complete stdout payload (including the
newline and all metadata) is bounded by four UTF-8 bytes per estimated token.
That is **not** a provider tokenizer or a billing measurement. Exit 0 means
a packet was produced, 1 means it is partial, and 2 means invalid arguments or
an unreadable or missing target. A packet is not proof a build passed.

Git indexes and source scans are bounded. Generated paths are usually
excluded; explicit source selection can include generated text. Sensitive
paths such as `.env` and `.git` are refused even when named. This rule
does not scrub arbitrary secrets embedded in source or log messages. Review
the output before sharing it with a model or another person. Unsupported
languages can still supply line windows from error locations. A cropped
diff is an excerpt, not an apply-ready patch.

## Optional local cache and reporting

Pass `--cache-dir <existing-private-directory>` to opt in to a local cache
and append-only `index.jsonl`. Do not put the directory in Git, a shared
folder, or a location that an untrusted user can modify. `--no-cache`
disables both cache and ledger. `--verbose` reports hit/miss on stderr;
stdout stays byte-identical on replay. The SHA-256 key covers the workspace,
versions and flags, and hashes of observed source, patch, and log inputs.
Writes publish a complete cache entry atomically. It is an integrity check,
not authentication of a malicious writer. The reader still hashes and
examines local inputs before it can safely reuse a result.

    python -B tools/testing/ctxslice_ledger.py --cache-dir <private-directory> --since 7d --group-by mode

The ledger stores numeric size estimates, timing, mode, and a key, not
packets, file names, or model output. Baselines are the selected target
bytes for symbols/packets; saved log bytes for errors; and observed changed
source or patch bytes for diffs. These approximate reduction, not invoices.
A cached packet still costs context if you send it to a model.

## Route without side effects

Save the JSON stdout bytes unchanged. Then run:

    python -B tools/testing/ctxroute.py --packet packet.json --intent summarize --hops 0

**ctxroute only plans.** Tier 0 means use scripts, Tier 1 means small local
summarization, Tier 2 means a bounded local draft, and Tier 3 means human or
cloud judgment could help. Exit 10 means an escalation **plan**, not a
transfer. It never invokes Ollama, runs a shell, applies code, or posts a
packet. This avoids giving either model patch or execution authority.
Review even a local candidate before applying it in a disposable worktree
and using suitable project checks. Provider usage and actual model quality
are outside the router's verification.

Use `--preview-route` for a route name. Add `--ollama-available` only when
you know that the local model is available. Add `--cloud-reviewed` only
when a provider, project data rules, and a cost limit already have approval.
These options are declarations for the preview. They are not permissions.

```
python -B tools/testing/ctxroute.py --packet packet.json --intent summarize --preview-route --ollama-available
```

The preview reports `script`, `ollama`, `approved_cloud`, or `none`.
A missing local model does not cause a cloud fallback. An incomplete
packet cannot get a cloud recommendation. The exit codes and the output
without `--preview-route` stay the same. No request is sent.

## Tests

Run `python -B harnesses/testing/test_ctxslice.py`, with companion
`test_ctxslice_diagnostics.py`, `test_ctxslice_symbols.py`,
`test_ctxslice_ledger.py` and `test_ctxroute.py` in the same folder.
