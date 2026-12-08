"""Exponential backoff retry helper with deterministic jitter option."""
import time
from typing import Callable, TypeVar

T = TypeVar("T")


def retry_call(fn: Callable[[], T], attempts: int = 3, base_delay: float = 0.05, sleep_fn=time.sleep) -> T:
    last_err: Exception | None = None
    for i in range(max(1, attempts)):
        try:
            return fn()
        except Exception as exc:
            last_err = exc
            if i + 1 < attempts and base_delay > 0:
                sleep_fn(base_delay * (2 ** i))
    assert last_err is not None
    raise last_err
