"""Opt-in CPU path comparison. Hints select a path, never an acceptance rule."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Routes:
    """Path IDs are local to one operation. Omit route to retain legacy behavior."""
    regular: str
    exception: str

    def __post_init__(self):
        for path in (self.regular, self.exception):
            if type(path) is not str or path not in ("X", "Y"):
                raise ValueError("expected X or Y")

    def select(self, triggered):
        if type(triggered) is not bool:
            raise ValueError("a routing hint must be a bool")
        return self.exception if triggered else self.regular
