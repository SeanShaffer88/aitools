# Close-out note: DamageTips 1.6.9 (2026-12-18)

## What shipped
- DamageTips 1.6.9 enables spell power models on WoW Forever build
  1.60.1.71542. PR #38 merged to main (merge commit ff0290f).
- Release: https://github.com/SeanShaffer88/DamageTips/releases/tag/v1.6.9
  with the verified DamageTips-1.6.9.zip asset attached.

## Proof
- Exact client-data check: all 23 DB2 tables for builds 70938 and
  71542 were pulled from wago.tools through the browser. The 70938
  baseline matched every hash pinned in the certification record.
- 184 of 209 modeled ranks verified unchanged for 71542 and approved.
- 25 ranks withheld: Lightning Bolt (Call of Thunder spell 16120
  changed), Fire Blast (Combustion input 11129 changed), Arcane Shot
  (own effects changed). They keep the basic tooltip path on 71542.
- New tools/validate_forever_71542_models.py and
  docs/forever-71542-validation.md record the check and the pinned
  71542 table hashes. Certification inventory refreshed (687 entries).
- Gate: all Lua mock suites and all Python tests pass locally and in
  the PR and tag CI runs. The release zip matches its recorded
  SHA-256, and the copy re-downloaded from the public release matches
  the same hash.

## Notes
- Build 71427 stays unverified. Its spell data was not checked.
- The 70938-only healing table and tooltip replay stay 70938-only.
- CurseForge upload is SEAN's step, as with the earlier addons.
- Toolbox checks were not run: no configured Windows workbench in
  this environment. Repo-native tools and tests were used instead.
