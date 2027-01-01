# Literal preference scalar projection

Pure Python library for approved diagnostic observations. It reads no files, launches no tools and makes no network requests. Supply bounded bytes of an already-authorized ordinary, product-created preference file and a separately reviewed contract. Do not pass untrusted or user-generated contracts. Contract keys and finite allowed values must themselves be safe to disclose.

```python
from literal_preference_projection import project

contract = {
    "example.enabled": "bool",
    "example.level": (0, 1, 2),
    "example.mode": ("off", "ready"),
    "example.opaque": "presence-string",
}
raw = b'user_pref("example.enabled", false);\nuser_pref("example.opaque", "synthetic");'
print(project(raw, contract))
```

Expected result: observed; enabled present false; level and mode absent; opaque present with no value. An invalid selected value, duplicate decoded key or malformed row returns only fixed held status/code, never partial values, raw text, unknown names, exception details or presence-only string contents. Known keys use exact case. Unknown well-formed records are ignored; unknown malformed records and duplicates also hold.

Admitted grammar is UTF-8/UTF-8 BOM, blank rows, whole-line // comments, and one literal user_pref("key", scalar); record per line. Strings use JSON escape syntax, bools true/false, integers signed 32-bit. There are no general expressions, floats, null, inline comments, multiple records, or JavaScript evaluation. Limits: 1 MiB input, 8192 lines, 4096 UTF-8 bytes per line, 32 allowlisted keys, 16 finite enum values. Unsupported syntax is a hold, not absence. This intentionally narrow and conservative format is not a general JavaScript or configuration parser.

An observed result describes supplied bytes only: absent means no row in those bytes, not a false effective value, no enrollment, no policy, or user intent. It does not prove source, file identity, held handles, access, product process closure, network isolation, artifact integrity, freshness, complete runtime settings, or any native behavior. Establish those independently. Bytes may contain private data; keep input local, do not log it, and do not publish real inputs. Presence is not a proof that a string is meaningful or valid for its application's purpose.

Synthetic tests: python -m unittest -v test_literal_preference_projection.py (from this directory). No external dependency.
