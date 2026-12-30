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
             "J4": PANEL.parent / "HybridInfer-Panel4" / "next" / REVIEW,
             "J5": PANEL.parent / "HybridInfer-Panel5" / "next" / REVIEW}
SIGNALS = ("row_change", "prefix_fork", "delivery", "variable_shape", "restore")

# Preserve the published reviewer IDs while switching the installed skills to ITL.
DEFAULT_REVIEWER = "J0-ITL"
REVIEWERS[DEFAULT_REVIEWER] = REVIEWERS["J0"]
REVIEWERS["J0"] = PANEL / "skills" / REVIEW
OVERLAYS = {name + "-ITL": REVIEWERS[name] for name in ("J3", "J4", "J5") if name in REVIEWERS}
REVIEWERS.update(OVERLAYS)


def export(target, method=None, reviewer=DEFAULT_REVIEWER, signals=(), refined=False, challenge=False, recheck=False):
    # Frozen Panel 4 scripts explicitly requested J3 without a method. Rebuild
    # the entire original bundle, including the archived host documentation.
    if method is None:
        method = "baseline" if reviewer == "J3" else "new"
    target = Path(target).resolve()
    if target.exists():
        raise FileExistsError(f"Choose a new directory: {target}")
    if method not in ("old", "baseline", "new") or reviewer not in REVIEWERS or set(signals) - set(SIGNALS):
        raise ValueError("Unknown skill version or signal")
    if recheck and (challenge or refined or not signals):
        raise ValueError("--recheck needs signals and excludes --refined and --challenge")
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
    if challenge or recheck:
        src = REVIEWERS['J5' if recheck else 'J4'].parent / "trigger.json"
        rules = json.loads(src.read_text(encoding="utf-8"))
        with (target / EXPERT / "SKILL.md").open("a", encoding="utf-8", newline="\n") as out:
            out.write("\n## 条件追问\n\n保留原场景和单因素对照。只深入最能推翻设计的一项，说明为何适用。"
                      "不适用时据实跳过。用实际入口描述失败后的合法重试和继续交付。\n")
            if recheck:
                out.write("\n分别列出成功路径、失败后的下一次可见结果与只改一个条件就应切换决策的输入。"
                          "写出预期输出和观测点。不能构造时记录原因。\n")
            for signal in dict.fromkeys(signals):
                r = rules[signal]
                out.write(f"\n- 出现{r['title']}时，在{r['id']}后继续考虑。{r['ask']}\n")
    else:
        apply(target / EXPERT, signals, refined=refined)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--method", choices=("old", "baseline", "new"), default="new",
                        help="Default new. Use baseline for frozen Panel 3/4 materials")
    parser.add_argument("--reviewer", choices=REVIEWERS, default=DEFAULT_REVIEWER)
    parser.add_argument("--signals", nargs="+", choices=SIGNALS, default=[])
    parser.add_argument("--refined", action="store_true", help="Use Panel 4 revised follow-ups")
    parser.add_argument("--challenge", action="store_true", help="Use Panel 4 follow-up candidates for future studies")
    parser.add_argument("--recheck", action="store_true", help="Use Panel 5 experimental follow-ups")
    args = parser.parse_args()
    export(**vars(args))
    print(f"Exported {args.method} / {args.reviewer} to {args.target}")
