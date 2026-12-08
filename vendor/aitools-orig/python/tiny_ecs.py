"""Zero-dependency Entity-Component-System (ECS) for game prototypes and simulations."""
from typing import Any, Iterator


class World:
    def __init__(self) -> None:
        self._next_id = 1
        self._components: dict[type, dict[int, Any]] = {}

    def spawn(self, *components: Any) -> int:
        eid = self._next_id
        self._next_id += 1
        for comp in components:
            self._components.setdefault(type(comp), {})[eid] = comp
        return eid

    def destroy(self, eid: int) -> None:
        for store in self._components.values():
            store.pop(eid, None)

    def query(self, *comp_types: type) -> Iterator[tuple[int, ...]]:
        if not comp_types:
            return
        stores = [self._components.get(t, {}) for t in comp_types]
        common = set(stores[0].keys())
        for s in stores[1:]:
            common &= s.keys()
        for eid in sorted(common):
            yield (eid, *(s[eid] for s in stores))
