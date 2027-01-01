/**
 * In-process synthetic contract fixture for an exclusive asynchronous operation.
 * No process, filesystem, network, product imports or automatic retries.
 */
import assert from "node:assert/strict";

const DEADLINE_MS = 1000;

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => {
    resolve = yes;
    reject = no;
  });
  return { promise, resolve, reject };
}

// The timer limits a missing asynchronous settlement, not synchronous blocking
// or arbitrary adapter code. Only trusted in-process adapters are supported.
async function bounded(promise, deadline = DEADLINE_MS) {
  let timer;
  try {
    return await Promise.race([
      promise,
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error("fixture deadline")), deadline);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

export async function exerciseSingleFlight(factory) {
  if (typeof factory !== "function") {
    throw new TypeError("trusted factory required");
  }
  let cases = 0;
  let assertions = 0;
  const equal = (actual, expected, label) => {
    assertions++;
    assert.deepEqual(actual, expected, label);
  };
  const run = async (name, test) => {
    try {
      await bounded(Promise.resolve().then(test), 4000);
      cases++;
    } catch {
      // Do not propagate adapter error text or values from a failing assertion.
      throw new Error("synthetic case failed: " + name);
    }
  };
  function fixture() {
    let work = () => true;
    let enabled = true;
    let completion = () => {};
    let calls = 0;
    const events = [];
    const request = factory({
      isEnabled: () => enabled,
      work: () => {
        calls++;
        return work();
      },
      complete: status => {
        events.push(status);
        completion(status);
      },
    });
    if (typeof request !== "function") {
      throw new TypeError("factory must return a request function");
    }
    return {
      issue: () => Promise.resolve().then(request),
      setWork: fn => { work = fn; },
      setEnabled: value => { enabled = value; },
      setCompletion: fn => { completion = fn; },
      events,
      calls: () => calls,
    };
  }

  await run("disabled", async () => {
    const f = fixture();
    f.setEnabled(false);
    await f.issue();
    equal(f.calls(), 0, "disabled never delegates");
    equal(f.events, ["disabled"], "one disabled completion");
    f.setEnabled(true);
    await f.issue();
    equal(f.calls(), 1, "first eligible request");
    equal(f.events, ["disabled", "done"], "enabled later");
  });

  await run("normal-result-and-no-result", async () => {
    const f = fixture();
    await f.issue();
    equal(f.events, ["done"], "confirmed success");
    f.setWork(() => Promise.resolve(false));
    await f.issue();
    equal(f.calls(), 2, "separate attempt");
    equal(f.events, ["done", "unavailable"], "false is not success");
  });

  await run("synchronous-throw-and-recovery", async () => {
    const f = fixture();
    f.setWork(() => { throw new Error("synthetic failure"); });
    await f.issue();
    equal(f.calls(), 1, "no automatic repeat");
    equal(f.events, ["unavailable"], "one failure completion");
    f.setWork(() => true);
    await f.issue();
    equal(f.calls(), 2, "new attempt admitted");
    equal(f.events, ["unavailable", "done"], "not stuck");
  });

  await run("asynchronous-rejection-overlap-and-recovery", async () => {
    const f = fixture();
    const entered = deferred();
    const pending = deferred();
    f.setWork(() => { entered.resolve(); return pending.promise; });
    const first = f.issue();
    // Handle rejection immediately even if a later assertion fails. The
    // awaited result below still propagates failure to the case.
    first.catch(() => {});
    try {
      await bounded(entered.promise);
      equal(f.calls(), 1, "first active");
      equal(f.events, [], "no premature completion");
      await bounded(f.issue());
      equal(f.calls(), 1, "overlap did not delegate");
      equal(f.events, ["busy"], "overlap completion");
      pending.reject(new Error("synthetic async failure"));
      await bounded(first);
      equal(f.events, ["busy", "unavailable"], "one failure completion");
      equal(f.calls(), 1, "no automatic repeat");
      f.setWork(() => true);
      await f.issue();
      equal(f.calls(), 2, "later independent request");
      equal(f.events, ["busy", "unavailable", "done"], "released after reject");
    } finally {
      // Settle only our own synthetic deferred work on early fixture refusal.
      pending.resolve(false);
    }
  });

  await run("overlap-and-success", async () => {
    const f = fixture();
    const entered = deferred();
    const pending = deferred();
    f.setWork(() => { entered.resolve(); return pending.promise; });
    const first = f.issue();
    first.catch(() => {});
    try {
      await bounded(entered.promise);
      await bounded(f.issue());
      equal(f.calls(), 1, "one active delegate");
      equal(f.events, ["busy"], "overlap not success");
      pending.resolve(true);
      await bounded(first);
      equal(f.events, ["busy", "done"], "actual success afterward");
      f.setWork(() => false);
      await f.issue();
      equal(f.calls(), 2, "released after success");
      equal(f.events, ["busy", "done", "unavailable"], "next ordinary result");
    } finally {
      pending.resolve(false);
    }
  });

  await run("completion-callback-throw-and-recovery", async () => {
    for (const result of [true, false]) {
      const f = fixture();
      f.setWork(() => result);
      const sentinel = new Error("synthetic callback failure");
      f.setCompletion(() => { throw sentinel; });
      let caught = false;
      try {
        await f.issue();
      } catch (error) {
        caught = error === sentinel;
      }
      equal(caught, true, "callback throw propagated");
      equal(f.calls(), 1, "no repeat");
      equal(f.events, [result ? "done" : "unavailable"], "callback invoked once");
      f.setCompletion(() => {});
      f.setWork(() => true);
      await f.issue();
      equal(f.calls(), 2, "next admitted despite callback throw");
      equal(f.events, [result ? "done" : "unavailable", "done"], "released");
    }
  });

  return { cases, assertions };
}
