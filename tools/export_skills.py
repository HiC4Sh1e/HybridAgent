"""Export just the selected BenchRSI runtime skills, without verdicts or hidden inputs."""
import argparse
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "history" / "HybridInfer-Panel3"
REVIEW = "ascend-design-review"
EXPERT = "ascend-serving-eval"
RSI = "ascend-bench-rsi"
REVIEWERS = {"J0": ROOT / "skills" / REVIEW, "J1": PANEL / "previous",
             "J2": PANEL / "challenger", "J3": PANEL / "next" / REVIEW}
SIGNALS = ("row_change", "prefix_fork", "delivery", "variable_shape", "restore")


def export(target, method="new", reviewer="J0", signals=(), refined=False):
    target = Path(target).resolve()
    if target.exists():
        raise FileExistsError(f"Choose a new directory: {target}")
    if method not in ("old", "new") or reviewer not in REVIEWERS or set(signals) - set(SIGNALS):
        raise ValueError("Unknown skill version or signal")
    if refined and not signals:
        raise ValueError("--refined requires at least one signal")
    for src in (ROOT / "skills", ROOT / "history", ROOT / "packages", ROOT / ".git"):
        if target.is_relative_to(src.resolve()):
            raise ValueError("Choose a target outside the source material")
    sys.path.insert(0, str(PANEL))
    try:
        from followup import apply
    finally:
        sys.path.pop(0)
    source = (PANEL / "old" if method == "old" else ROOT / "skills") / EXPERT
    target.mkdir(parents=True, exist_ok=False)
    for name, src in ((EXPERT, source), (RSI, ROOT / "skills" / RSI),
                      (REVIEW, REVIEWERS[reviewer])):
        shutil.copytree(src, target / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    apply(target / EXPERT, signals, refined=refined)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--method", choices=("old", "new"), default="new")
    parser.add_argument("--reviewer", choices=REVIEWERS, default="J0")
    parser.add_argument("--signals", nargs="+", choices=SIGNALS, default=[])
    parser.add_argument("--refined", action="store_true", help="Use the unvalidated follow-up draft")
    args = parser.parse_args()
    export(**vars(args))
    print(f"Exported {args.method} / {args.reviewer} to {args.target}")
