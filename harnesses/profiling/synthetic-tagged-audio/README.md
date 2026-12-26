# Synthetic tagged-audio fixture helpers
Optional Linux host diagnostics for metadata parser read/seek accounting and exact
result comparison. Companion to the non-media synthetic descriptor/catalog profiling
harness, not a replacement. No app code, user audio, personal paths, network, telemetry
or protected content. Fixtures are 250 ms of digitally generated silence and
deterministic RGB noise PNG artwork, not songs or downloaded artwork.
## Requirements and tiny tests
Python 3.10+ standard library, trusted preinstalled local FFmpeg with FLAC and libmp3lame encoders, ffprobe.
These optional tests do not add dependencies to the existing no-media Linux CI gates.
Run from this directory:
```sh
python3 -I -B test_fixtures.py
# Explicitly opt into the larger boundary cases (under 150 MiB temporary data).
python3 -I -B test_fixtures.py --boundary
```
The tiny tests check fixed container/header sizes and PNG presence, independently
read the valid small fixtures' title/artist and audio codec with ffprobe, verify
temporary-directory cleanup and test exact comparison including status/null fields.
Boundary tests check precise 4 MiB-1/exact/+1 sizes and aggregate bytes; this is
fixture construction evidence, not proof that any particular parser accepts them.
No timing requirement, no automated production app launch or user-library access.
## Use from a local benchmark
```python
from fixtures import generated_fixtures
from compare import compare, Observation

# Supply local adapter functions that accept ONLY the yielded fixtures.
# Each returns canonical status and all fields, with null/unknown preserved,
# and real read/seek counters from that adapter, not inferred disk statistics.
with generated_fixtures() as cases:
    for case in cases:
        # reference_read / candidate_read are your own existing parser adapters.
        result = compare(
            lambda: reference_read(case.path),
            lambda: candidate_read(case.path),
            trials=10,
        )
        if not result.equivalent:
            raise RuntimeError(f"metadata parity failed: {case.container}/{case.kind}")
        print(case.container, case.kind, case.payload_bytes, result)
```
The fixture generator accepts only a Boolean boundary-suite selection, no
input/output file path, arbitrary content or executable. FFmpeg/ffprobe are
local prerequisites resolved from PATH and invoked without shell. The protocol allowlist
is file/pipe only; no arbitrary input is accepted. Generated paths belong to a unique
private temporary directory, removed on context exit, including ordinary
exceptions; hostile same-user concurrent path tampering is outside the fixture
threat model. The caller must not write to or retain generated paths. Child
encoders have a 20-second timeout and 1 MiB output limit, and generated base files
are checked at or below 1 MiB.
Default: 8 tiny native FLAC/MP3 cases (plain, art, padding, truncated); boundary:
29 cases with realistic ID3v2.3 APIC and FLAC PICTURE noise-size ladder,
exact 4MiB-1/exact/+1 tag/block padding, >16MiB aggregate and malformed lengths.
MP3 payload size refers total ID3 body, FLAC size to individual metadata block
(or aggregate for aggregate-padding). A parser may reject valid art due to its
own resource limits; report status rather than calling it corrupt universally.
The compare helper only measures supplied callbacks, warms both, alternates
order, bounds trials 1..50, returns median elapsed and first measured counters
plus exact equality across all returned canonical results. No claim these
represent actual disk IO, cold cache, Android SAF/JNI, app performance, battery,
thermal, physical devices or parser allocation bounds. Caller owns parser
instrumentation, bounded descriptor ownership, validation and timeout.
