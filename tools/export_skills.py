"""Export just the selected BenchRSI runtime skills, without verdicts or hidden inputs."""
import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "history" / "HybridInfer-Panel3"
REVIEW = "ascend-design-review"
EXPERT = "ascend-serving-eval"
RSI = "ascend-bench-rsi"
REVIEWERS = {"J0": ROOT / "skills" / REVIEW, "J1": PANEL / "previous",
             "J2": PANEL / "challenger", "J3": PANEL / "next" / REVIEW,
             "J4": PANEL.parent / "HybridInfer-Panel4" / "next" / REVIEW}
SIGNALS = ("row_change", "prefix_fork", "delivery", "variable_shape", "restore")


def export(target, method="new", reviewer="J0", signals=(), refined=False, challenge=False):
    target = Path(target).resolve()
    if target.exists():
        raise FileExistsError(f"Choose a new directory: {target}")
    if method not in ("old", "new") or reviewer not in REVIEWERS or set(signals) - set(SIGNALS):
        raise ValueError("Unknown skill version or signal")
    if challenge and (refined or not signals):
        raise ValueError("--challenge needs signals and cannot be combined with --refined")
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
    if challenge:
        src = REVIEWERS['J4'].parent / "trigger.json"
        rules = json.loads(src.read_text(encoding="utf-8"))
        with (target / EXPERT / "SKILL.md").open("a", encoding="utf-8", newline="\n") as out:
            out.write("\n## 条件追问\n\n保留原场景和单因素对照。只深入最能推翻设计的一项，说明为何适用。"
                      "不适用时据实跳过。用实际入口描述失败后的合法重试和继续交付。\n")
            for signal in dict.fromkeys(signals):
                r = rules[signal]
                out.write(f"\n- 出现{r['title']}时，在{r['id']}后继续考虑。{r['ask']}\n")
    else:
        apply(target / EXPERT, signals, refined=refined)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--method", choices=("old", "new"), default="new")
    parser.add_argument("--reviewer", choices=REVIEWERS, default="J0")
    parser.add_argument("--signals", nargs="+", choices=SIGNALS, default=[])
    parser.add_argument("--refined", action="store_true", help="Use Panel 4 revised follow-ups")
    parser.add_argument("--challenge", action="store_true", help="Use Panel 4 follow-up candidates for future studies")
    args = parser.parse_args()
    export(**vars(args))
    print(f"Exported {args.method} / {args.reviewer} to {args.target}")
