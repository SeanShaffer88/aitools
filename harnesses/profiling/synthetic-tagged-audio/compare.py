"""Generic interleaved benchmark adapter; no project-specific metadata schema."""
from dataclasses import dataclass
from statistics import median
from time import perf_counter_ns
from typing import Callable, Hashable

@dataclass(frozen=True)
class Observation:
    # Preserve every returned canonical field including absent values and status.
    result: Hashable
    # Caller instruments its real descriptor reader; no inference from file size.
    counters: tuple[int, ...] = ()

@dataclass(frozen=True)
class Comparison:
    equivalent: bool
    reference_median_ms: float
    candidate_median_ms: float
    reference_counters: tuple[int, ...]
    candidate_counters: tuple[int, ...]

def compare(reference: Callable[[], Observation], candidate: Callable[[], Observation], *, trials: int = 10) -> Comparison:
    if type(trials) is not int or not 1 <= trials <= 50:
        raise ValueError("trials must be 1..50")
    # Warm first, alternate order. Timings neither asserted nor interpreted as disk IO.
    r0, c0 = reference(), candidate()
    matches = r0.result == c0.result
    rt, ct = [], []
    def measure(fn):
        start = perf_counter_ns()
        result = fn()
        return result, (perf_counter_ns() - start) / 1_000_000
    first_r, first_c = (), ()
    for i in range(trials):
        if i % 2:
            c, cm = measure(candidate)
            r, rm = measure(reference)
        else:
            r, rm = measure(reference)
            c, cm = measure(candidate)
        matches &= r.result == r0.result == c.result
        # Counters are diagnostic snapshots, not an assertion about cache or real device.
        if i == 0:
            first_r, first_c = r.counters, c.counters
        rt.append(rm)
        ct.append(cm)
    return Comparison(matches, median(rt), median(ct), first_r, first_c)
