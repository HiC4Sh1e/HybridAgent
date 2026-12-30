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

# Preserve the published reviewer IDs while switching the installed skills to ITL.
DEFAULT_REVIEWER = "J0-ITL"
REVIEWERS[DEFAULT_REVIEWER] = REVIEWERS["J0"]
REVIEWERS["J0"] = PANEL / "skills" / REVIEW
OVERLAYS = {name + "-ITL": REVIEWERS[name] for name in ("J3", "J4") if name in REVIEWERS}
REVIEWERS.update(OVERLAYS)


def export(target, method=None, reviewer=DEFAULT_REVIEWER, signals=(), refined=False):
    # Frozen Panel 4 scripts explicitly requested J3 without a method. Rebuild
    # the entire original bundle, including the archived host documentation.
    if method is None:
        method = "baseline" if reviewer == "J3" else "new"
    target = Path(target).resolve()
    if target.exists():
        raise FileExistsError(f"Choose a new directory: {target}")
    if method not in ("old", "baseline", "new") or reviewer not in REVIEWERS or set(signals) - set(SIGNALS):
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
    source = {"old": PANEL / "old", "baseline": PANEL / "skills", "new": ROOT / "skills"}[method] / EXPERT
    host = PANEL / "skills" if method == "baseline" else ROOT / "skills"
    target.mkdir(parents=True, exist_ok=False)
    for name, src in ((EXPERT, source), (RSI, host / RSI),
                      (REVIEW, REVIEWERS[reviewer])):
        shutil.copytree(src, target / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if reviewer in OVERLAYS:
        current = REVIEWERS["J0-ITL"]
        note = (current / "SKILL.md").read_text(encoding="utf-8")
        section = note[note.index("## 解码的三项独立判断"):note.index("## 量级与共同盲区")]
        guide = target / REVIEW / "SKILL.md"
        original = guide.read_text(encoding="utf-8")
        if "## 量级与共同盲区" not in original:
            raise ValueError(f"Missing {reviewer} review section")
        guide.write_text(original.replace("## 量级与共同盲区", section + "## 量级与共同盲区"),
                         encoding="utf-8", newline="\n")
        shutil.copyfile(current / "references/itl.md", target / REVIEW / "references/itl.md")
    apply(target / EXPERT, signals, refined=refined)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--method", choices=("old", "baseline", "new"), default="new",
                        help="Default new. Use baseline for frozen Panel 3/4 materials")
    parser.add_argument("--reviewer", choices=REVIEWERS, default=DEFAULT_REVIEWER)
    parser.add_argument("--signals", nargs="+", choices=SIGNALS, default=[])
    parser.add_argument("--refined", action="store_true", help="Use the unvalidated follow-up draft")
    args = parser.parse_args()
    export(**vars(args))
    print(f"Exported {args.method} / {args.reviewer} to {args.target}")
