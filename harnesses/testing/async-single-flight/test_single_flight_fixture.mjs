import assert from "node:assert/strict";
import test from "node:test";
import { exerciseSingleFlight } from "./single_flight_fixture.mjs";

// Original small synthetic implementation. This is not production advice or
// source from an application. Used only to show the fixture can pass and fail.
function exampleFactory({ isEnabled, work, complete }, defect = "none") {
  let active = false;
  return async () => {
    if (!isEnabled()) {
      complete("disabled");
      return;
    }
    if (active && defect !== "overlap") {
      complete("busy");
      return;
    }
    active = true;
    let result;
    try {
      result = await work();
    } catch (error) {
      if (defect === "sticky") {
        throw error;
      }
      result = false;
    }
    if (defect !== "callback-lock") {
      active = false;
    }
    complete(result ? "done" : "unavailable");
    if (defect === "duplicate") {
      complete(result ? "done" : "unavailable");
    }
    active = false;
  };
}

test("synthetic reference satisfies complete fixture", async () => {
  assert.deepEqual(await exerciseSingleFlight(exampleFactory), {
    cases: 6,
    assertions: 34,
  });
});

for (const [defect, expectedCase] of Object.entries({
  sticky: "synchronous-throw-and-recovery",
  overlap: "asynchronous-rejection-overlap-and-recovery",
  duplicate: "disabled",
  "callback-lock": "completion-callback-throw-and-recovery",
})) {
  test("fixture rejects " + defect, async () => {
    await assert.rejects(
      exerciseSingleFlight(deps => exampleFactory(deps, defect)),
      error => error instanceof Error && error.message === "synthetic case failed: " + expectedCase
    );
  });
}
