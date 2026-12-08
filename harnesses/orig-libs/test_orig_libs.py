#!/usr/bin/env python3
"""Verify original zero-dependency Python modules (tiny_ecs, tiny_fsm, tiny_retry)."""
import os
import sys
from dataclasses import dataclass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
sys.path.insert(0, os.path.join(REPO_ROOT, "vendor", "aitools-orig", "python"))

import tiny_ecs
import tiny_fsm
import tiny_retry


@dataclass
class Pos:
    x: float
    y: float


@dataclass
class Vel:
    dx: float
    dy: float


def main() -> int:
    # 1. ECS
    w = tiny_ecs.World()
    e1 = w.spawn(Pos(0.0, 0.0), Vel(2.0, 3.0))
    w.spawn(Pos(5.0, 5.0))
    rows = list(w.query(Pos, Vel))
    assert len(rows) == 1 and rows[0][0] == e1
    w.destroy(e1)
    assert list(w.query(Pos, Vel)) == []

    # 2. FSM
    fsm = tiny_fsm.StateMachine("idle")
    fsm.add_transition("idle", "start", "running")
    fsm.add_transition("running", "stop", "idle")
    assert fsm.trigger("start") and fsm.state == "running"
    assert not fsm.trigger("start")
    assert fsm.trigger("stop") and fsm.state == "idle"
    assert len(fsm.history) == 2

    # 3. Retry
    calls = {"n": 0}
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("transient")
        return "ok"
    assert tiny_retry.retry_call(flaky, attempts=3, base_delay=0.0) == "ok"
    print("OK   original Python modules passed (tiny_ecs, tiny_fsm, tiny_retry)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
