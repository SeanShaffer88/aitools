# Synthetic diagnostic redaction fixture

A fixed nine-case, schema-1 corpus for product tests that redact a marked
diagnostic value while retaining surrounding public context. All
`FAKE_VALUE_*` and `PUBLIC_*` markers are artificial and contain no secrets.
The cases cover benign text, one unquoted value, ordinary double/single
quotes, an escaped double quote in real JSON, an escaped single quote, an
even backslash run before a closing quote, an unclosed quote, and a terminal
stray backslash.

This tests the **value-only** redaction contract. Tools that intentionally
discard the entire sensitive suffix (such as Failure Brief's documented
excerpt behavior) retain their own tests and are not expected to pass
the public-suffix cases.

## Consumer adapter example

In a reviewed consumer-owned test, import the two functions from
[`harnesses/testing/diagnostic_redaction_fixture.py`](../../../harnesses/testing/diagnostic_redaction_fixture.py)
in this exact trusted checkout; never import arbitrary source from an
unverified path. For example, the consumer's test module might already
have that fixed harness directory on its test import path:

```python
from diagnostic_redaction_fixture import load_fixture_cases, check_fixture_results

# The reviewed consumer test owns this actual product entry point.
# It takes only one fixed synthetic input and returns the actual redacted text.
results = [
    {"id": case["id"], "output": product_redact_synthetic(case["input"])}
    for case in load_fixture_cases()
]
findings = check_fixture_results(results)
assert not findings, findings  # safe case IDs and fixed codes only
```

`product_redact_synthetic` is an illustrative consumer-owned adapter, not
provided or invoked by aitools. For another language, the consumer can read
the same JSON and return the same in-memory records to its test. Keep exact
product-specific assertions for replacement syntax, complete output,
parsing, and error handling. Record the consumer source revision, actual
entry point/test, exact fixture revision, and actual exit before claiming
a product result. Never manufacture expected outputs and call them evidence
of application execution.

Each ID must occur exactly once, in any record order. The checker accepts
only a bounded built-in list (at most 18) of exact two-key dict records
with string ID and string output; each output is at most 4,096 UTF-8 bytes.
Every case's public markers must remain in order; no fixed private marker
from any case may appear in any result. The checker returns only a list of
`{"id": <known ID or null>, "code": <fixed code>}` findings; unknown IDs,
raw strings, marker values and exception details are not echoed. An empty
list means the reported synthetic matrix matched, not that the product ran.

Run the checker self-tests from the aitools root:

```sh
python3 -I -B harnesses/testing/test_diagnostic_redaction_fixture.py -v
```

The self-tests use constructed synthetic outcomes, not a second redactor.
The fixture has no CLI, tool slot, arbitrary input/log path, network,
subprocess, or target execution. Do not submit real logs, secrets or
production data to this helper. This matrix checks literal known markers,
their public order, and record bounds. It does **not** prove complete
redaction of every credential format, substring/encoded/obfuscated leak,
JSON validity of output, unmarked secrets, sink behavior, or an application's
overall safety. Keep normal product/release gates.
