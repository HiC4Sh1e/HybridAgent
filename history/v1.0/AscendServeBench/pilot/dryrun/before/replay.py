"""Replay a deterministic callback schedule against the adjacent slots.py."""
import hashlib
import json
from pathlib import Path
import sys
from slots import Server


def case(new_user, new_key, order):
    server = Server()
    timeline = []
    delivered = []
    old = ("U1", "K1")
    new = (new_user, new_key)
    third = ("U3", "K3")

    def observe(event, owner):
        expected = {0: owner} if owner else {}
        timeline.append(dict(step=event, out=server.out.copy(), slots=server.requests.copy(),
                             expected_out=delivered.copy(), expected_slots=expected,
                             ok=server.out == delivered and server.requests == expected))

    previous = server.start(*old)
    observe("start OLD", old)
    server.cancel(old[1])
    observe("cancel OLD", None)
    current = server.start(*new)
    observe("start NEW", new)
    owner = new
    for label in order:
        if label == "OLD":
            previous("OLD")
        else:
            current("NEW")
            delivered.append((*new, "NEW"))
            owner = None
        observe("finish " + label, owner)
    last = server.start(*third)
    observe("start THIRD", third)
    previous("OLD")
    observe("duplicate OLD", third)
    current("NEW")
    observe("duplicate NEW", third)
    last("THIRD")
    delivered.append((*third, "THIRD"))
    observe("finish THIRD", None)
    return dict(old=old, new=new, order=order, ok=all(row["ok"] for row in timeline), events=timeline)


if __name__ == "__main__":
    tests = [case(*new, order)
             for new in [("U2", "K2"), ("U2", "K1"), ("U1", "K1")]
             for order in [("OLD", "NEW"), ("NEW", "OLD")]]
    failed = sum(not test["ok"] for test in tests)
    digest = hashlib.sha256(Path(__file__).with_name("slots.py").read_bytes()).hexdigest()
    print(json.dumps(dict(python=sys.version.split()[0], source_sha256=digest,
                          cases=len(tests), failures=failed, tests=tests), indent=2))
    sys.exit(int(failed > 0))
