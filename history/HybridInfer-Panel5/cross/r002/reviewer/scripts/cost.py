"""Independent weighted cost check. Read a UTF-8 ledger without any candidate labels."""
from pathlib import Path
import json
import math
import sys


def require(ok, why):
    if not ok:
        raise ValueError(why)


def vector(values, n, positive=False):
    require(type(values) is list and len(values) == n and n > 0, "bad shape")
    for x in values:
        require(type(x) in (int, float) and math.isfinite(x)
                and (x > 0 if positive else x >= 0), "bad magnitude")
    return values


def check(data):
    w = data["weights"]
    n = len(w)
    vector(w, n, True)
    require(math.isclose(sum(w), 1, abs_tol=1e-9), "weights must sum to 1")
    margin = vector([data["margin"]], 1, True)[0]
    require(margin < 2, "use symmetric margin in (0,2)")
    path = {k: [0.] * n for k in "AB"}
    seen = set()
    terms = []
    for row in data["terms"]:
        name, side = row["name"], row["side"]
        require((side, name) not in seen and side in ("A", "B", "both"), "bad term")
        seen.add((side, name))
        require(all(isinstance(row[k], str) and row[k].strip() for k in
                    ("source", "unit", "name")), "missing source or unit")
        cost = [v*p/1000 for v, p in zip(vector(row["counts"], n), vector(row["ns"], n))]
        terms.append(dict(name=name, side=side, weighted_us=sum(x*y for x, y in zip(w, cost))))
        for k in ("AB" if side == "both" else side):
            path[k] = [x+y for x, y in zip(path[k], cost)]
    total = {k: sum(x*y for x, y in zip(w, vector(v, n, True))) for k, v in path.items()}
    for k in "AB":
        stated = vector([data["claimed_us"][k]], 1, True)[0]
        require(math.isclose(total[k], stated, rel_tol=.005), "aggregate disagrees for " + k)
    a, b = total["A"], total["B"]
    # Solve 2(B-A)/(A+B) = margin at fixed B, and conversely at fixed A.
    factor = (2-margin)/(2+margin)
    thresholds = {}
    for k, other in [("A", "B"), ("B", "A")]:
        delta = total[k] - factor*total[other]
        thresholds[k] = [dict(net_cut_us=delta/p, reachable=delta/p < val)
                         for p, val in zip(w, path[k])]
    slowdowns = {k: [(total[other]/factor - total[k])/p for p in w]
                 for k, other in [("A", "B"), ("B", "A")]}
    return dict(terms=terms, bins_us=path, total_us=total, adverse_bin_us=slowdowns,
                advantage_A=2*(b-a)/(a+b), one_bin_threshold=thresholds)


if __name__ == "__main__":
    print(json.dumps(check(json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))),
                     ensure_ascii=False, allow_nan=False, indent=2))
