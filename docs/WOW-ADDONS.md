# World of Warcraft addon development

Self-hosted addon scripts, templates, harnesses, fixtures, tutorials, and
licensed libraries. The templates target current Retail and listed Classic
interface versions; inspect each TOC before adapting.

- **Tools:** `tools/wow/` — scaffold, validate TOC, lint Lua, run tests, deploy,
  and package ZIP releases.
- **Templates:** `templates/wow/` — minimal, modular, frame UI, SavedVariables,
  LibDataBroker/LibDBIcon minimap button (standalone fallback), and Ace3-style
  modular/options patterns.
- **Harnesses:** `harnesses/wow/` — API mock, test runner, TOC validator, smoke tests.
- **Fixtures:** `fixtures/wow/` — TOCs, interface catalog, combat-log events,
  and SavedVariables examples.
- **Walkthroughs:** `tutorials/wow/` — first addon, events/SavedVariables,
  settings/frame UI, minimap/modular options.
- **Libraries:** `vendor/wow/` — package licenses are beside code.

```bash
bash tools/wow/new-wow-addon.sh --help
python3 harnesses/wow/smoke_test.py
```

For exact flags, inspect `tools/manifest.json` and run the tool's help.

## Offline declared-profile audit (opt-in)

Run the existing validator with a separately selected local profile root.
The example is entirely synthetic; its Interface/build is **not** a real WoW
client or Forever compatibility list.

    python -I -B harnesses/wow/toc_validator.py --audit --root fixtures/wow/audit/addon --toc AuditDemo.toc --profile-root fixtures/wow/audit/profile --profile profile.json --schema schema.json --inventory --json
    python -I -B harnesses/wow/test_toc_audit.py

Legacy positional invocations and legacy result fields stay available;
unsafe references, links and over-budget inputs are refused instead of read.
Legacy API spelling warnings are historical hints, not an exact client
compatibility verdict. Use the audit for explicit declared-client checks.

The audit's --root is the addon directory; --toc is a portable relative
filename inside it. --profile-root is a separate local directory, neither
an ancestor nor descendant of the addon. --profile and optional --schema
are portable relative JSON paths inside the profile directory. The profile
schema is demonstrated in fixtures/wow/audit/profile/profile.json:
schemaVersion 1, family and build (explicit identifiers), interfaceVersion
(integer), luaVersion (5.1 through 5.5), identityEvidence and luaEvidence.
Each evidence object has kind (synthetic, user-supplied or versioned-source),
path and lowercase SHA-256. Identity evidence JSON must independently state
source, family, build and interfaceVersion; Lua evidence JSON must separately
state source and luaVersion. The actual bytes and matching declarations are
checked. A digest proves matching bytes, not the authority or completeness of
their source. Obtain actual client/build/interface and Lua evidence before
using a real profile; do not infer it from a flavor label or template catalog.

The optional inert SavedVariables contract has schemaVersion 1 and a variables
object keyed by TOC-declared variable names. Each spec declares scope (account
or character), versionKey, version, defaults (JSON object) and fieldTypes
(object mapping top-level default keys to boolean, integer, number, string,
object, array or null). It checks TOC scope, missing variables, declared default
schema version and top-level types; it does not read real saved data, execute
migration code, or claim that runtime defaults match these declarations.
Never import or evaluate a SavedVariables Lua file to inspect it.

Explicit --inventory adds bounded warnings for local asset/locale candidates
with no literal filename mention in the selected load graph. Other TOCs,
dynamic paths, inline scripts and runtime resources may use them; never remove
files based on a hint. Legacy API spellings and literal _G assignment spellings in loaded Lua produce advisory
warnings even if present in a comment or string. This is **not** a Lua global
resolver, deprecation checker for a chosen client, or secure/taint audit.

### Report contract

--json returns exactly one deterministic object (and newline), no stderr
for expected input errors. Exit 0 is pass within the selected static scope
(including advisory warnings), 1 is one or more semantic findings, 2 is invalid
invocation/malformed input/parse/size/I/O error. Fields include schemaVersion,
status, ok, profile, counts, checks, loadOrder, findings (sorted code, relative
path, line, severity, message), limits, and optional help. No source snippets,
absolute file paths or timestamps. Profile family/build are explicit bounded
identifiers, so review any report before sharing.

Ordered TOC and XML Include/Script file references are followed within the
addon only; safe XML-relative parent segments are normalized, not followed
through outside paths. Cycles, missing files, DTD/entity declarations and
unsafe aliases/streams/links are refused. Local roots and regular file checks
reuse the Gamegate guards. Limits: 1 MiB TOC, 2 MiB per source or JSON input,
32 MiB aggregate loaded source reads, 10,000 loaded entries, XML nodes per
document, inventory entries, JSON items, literal names and findings, maximum
32 levels of reference/XML/JSON nesting. Quiescent local files only; these
checks are not an adversarial filesystem sandbox.

### Complementary compiler and lint gates

The audit never runs a compiler, project hooks, target Lua or lint configuration;
lua_compile, lua_lint, api_runtime and in_game remain NotPerformed. For an
actually resolved Lua 5.1 contract, the existing compile-only tool uses
lupa.lua51 and self-tests the active-locals limit (199 vs 201):

    python -I -B tools/wow/compile-check-lua51.py fixtures/wow/audit/addon/Core.lua fixtures/wow/audit/addon/Locales/enUS.lua

If that dependency is absent, mark it NotPerformed rather than silently
substituting. An explicitly pinned matching Lua 5.1 compiler can be used as
a separate compile-only check (luac -p, verify luac -v, and record actual
file/compiler hashes and positive/negative syntax controls). Do not use 5.1
for another declared version. Use luacheck only with reviewed trusted
configuration and matching language profile; existing lint wrappers' Python
fallback is a TOC/legacy-API check, not real Lua lint. Missing luacheck is
NotPerformed. Neither compiler nor lint proves true in-game API signatures,
dependency availability, protected-action/taint behavior, persistence,
asynchronous timing or gameplay. Actual client qualification remains separate.
