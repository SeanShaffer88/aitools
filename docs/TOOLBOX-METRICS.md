# Summarize Toolbox outcomes

Run:

    python -B tools/testing/toolbox-metrics.py --audit-root <private-audit-folder>

The command reports counts and total elapsed milliseconds for top-level
Toolbox calls, including unfinished calls. Zero exit means process success,
not a verified fix. Child calls and prompt records are not read. It does not
print tool names, dates, digests, paths, arguments, or prompt text.

For a fix success rate, add `--fix-index <reviewed-index.json>`. The trusted
reviewer supplies an index such as:

    {"schema":1,"receipts":{"receipt-00000000000000000000000000000001.json":"<receipt SHA-256>"}}

Each receipt needs these fields:

    {"schema":1,"baseline_sha256":"<baseline SHA-256>","candidate_sha256":"<candidate SHA-256>","check_sha256":"<check evidence SHA-256>","baseline":"failed","candidate":"passed"}

Use different baseline and candidate file digests. Use the same check for
both. Enter a receipt only after verifying the check evidence. A reviewed
candidate verdict can be `passed` or `failed`. Missing, incomplete, or
syntax-only evidence must not count as a fix. The index binds each receipt
to its bytes; the metrics command trusts the reviewer and does not run or
independently verify the underlying check. Duplicate candidate digests and
changed receipts are errors. Without receipts the rate is null.

The scan is read-only and bounded to 4,096 audit directory entries and
128 fix receipts. Use a stable, private audit folder and review the
aggregate counts before sharing.
