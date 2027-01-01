# Async single-flight recovery fixture

A small deterministic in-process JavaScript fixture for exclusive asynchronous work: a second request while the first is active must not start a second operation. Exceptions must not leave the admission flag stuck. A callback failure must not cause duplicate completion or prevent a later independent request. No product imports, browser-specific methods, file access, subprocess or network calls.

## Contract

A **trusted** adapter factory receives three synthetic callbacks, `isEnabled()`, `work()` and `complete(status)`, and returns a zero-argument request function. A result of true is a confirmed operation, false or a synchronous throw / rejected promise is unavailable. The request completes once with one of four fixed codes:
- disabled: no work when disabled;
- busy: overlapping request cannot delegate;
- done: confirmed success only;
- unavailable: false or failed delegate, no automatic repeat.

The fixture expects each request to settle through an ordinary promise (or an ordinary synchronous result), after its completion callback. It expects a throwing completion callback to propagate that same exception to the caller without duplicating the callback, and the next request to remain admissible. If a real target deliberately has a different documented status or exception contract, use a faithful reviewed adapter or a separate test; do not disguise a failed result as success.

```js
import { exerciseSingleFlight } from "./single_flight_fixture.mjs";
// trustedFactory: a reviewed adapter to the exact code under test.
const result = await exerciseSingleFlight(trustedFactory);
console.log(result); // count only
```

Synthetic example and mutation tests in test_single_flight_fixture.mjs show the intended interface. Run with Node.js 22 or newer and its built-in test runner:

    node --test --test-timeout=10000 test_single_flight_fixture.mjs

The fixture uses controlled promises for overlap and rejection, not sleeps or physical resource pressure. One-second synthetic deferred-operation waits and four-second case deadlines detect many missing asynchronous settlements, but do not guarantee cancellation, terminate an arbitrary hung synchronous function, or contain a hostile adapter. Only run reviewed trusted code in an independently bounded process; this fixture is not a sandbox or arbitrary-code loader. It only completes its own synthetic deferred promises on earlier failure.

## Verification limits

A passing result applies only to the actual adapter and executed synthetic cases. The included reference and deliberately broken examples demonstrate fixture sensitivity; they do not establish anything about an application's real runtime. No native scheduling, cancellation of actual work, thread/process safety, resource savings, rollback or transactional side effects are proved. A failing operation may already have changed external state; retry in this exercise means a later independent request, not automatic replay of the earlier effect. Real artifact/source identity, native integration, callback side effects and external authority must be verified separately.
