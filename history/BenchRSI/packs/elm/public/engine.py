"""CPU model of a ring exchange graph and its submission queues."""

from dataclasses import dataclass
from itertools import zip_longest


Frame = dict[int, tuple[int, ...]]
Signature = tuple[tuple[int, ...], int]


@dataclass(frozen=True)
class Exchange:
    ring: tuple[int, ...]
    inputs: Frame

    @property
    def rows(self) -> int:
        return len(self.inputs[self.ring[0]])

    @property
    def width(self) -> int:
        return 1 << (self.rows - 1).bit_length()

    def signature(self) -> Signature:
        return tuple(sorted(self.ring)), self.width


Wave = tuple[tuple[Exchange, ...], ...]
Results = tuple[tuple[Frame, ...], ...]


@dataclass(frozen=True)
class Graph:
    width: int
    links: tuple[tuple[int, int], ...]

    @classmethod
    def capture(cls, op: Exchange) -> "Graph":
        ring = op.ring
        links = tuple((ring[i - 1], dst) for i, dst in enumerate(ring))
        return cls(op.width, links)

    def replay(self, op: Exchange) -> Frame:
        count = op.rows
        pad = (0,) * (self.width - count)
        tiles = {d: values + pad for d, values in op.inputs.items()}
        result = {}
        for src, dst in self.links:
            merged = tuple(a + b for a, b in zip(tiles[dst], tiles[src]))
            result[dst] = merged[:count]
        return result


class Engine:
    def __init__(self, limits: dict[int, int]):
        self._limits = limits.copy()
        self._graphs: dict[Signature, Graph] = {}

    def _fits(self, wave: Wave) -> bool:
        for batch in zip_longest(*wave):
            used = dict.fromkeys(self._limits, 0)
            for op in batch:
                if op is None:
                    continue
                for device in op.ring:
                    used[device] += op.width
                    if used[device] > self._limits[device]:
                        return False
        return True

    def _execute(self, op: Exchange) -> Frame:
        key = op.signature()
        graph = self._graphs.get(key)
        if graph is None:
            graph = Graph.capture(op)
            self._graphs[key] = graph
        return graph.replay(op)

    def run(self, wave: Wave) -> Results | None:
        if not self._fits(wave):
            return None
        return tuple(tuple(self._execute(op) for op in lane) for lane in wave)
