"""Deterministic finite state machine with guard predicates and transition history."""
from typing import Callable


class StateMachine:
    def __init__(self, initial: str) -> None:
        self.state = initial
        self.history: list[tuple[str, str, str]] = []
        self._transitions: dict[tuple[str, str], tuple[str, Callable[[], bool] | None]] = {}

    def add_transition(self, src: str, event: str, dst: str, guard: Callable[[], bool] | None = None) -> None:
        self._transitions[(src, event)] = (dst, guard)

    def trigger(self, event: str) -> bool:
        entry = self._transitions.get((self.state, event))
        if not entry:
            return False
        dst, guard = entry
        if guard is not None and not guard():
            return False
        prev = self.state
        self.state = dst
        self.history.append((prev, event, dst))
        return True
