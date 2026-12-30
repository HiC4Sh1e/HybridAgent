"""Verify the archived inputs, sealed panels and skill exports. No inference, network or device."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.dont_write_bytecode = True
from export_skills import EXPERT, OVERLAYS, PANEL, REVIEW, REVIEWERS, ROOT, RSI, export

HISTORY = ROOT / "history"
SKILLS = ROOT / "skills"
PROVENANCE = ROOT / "provenance"


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(path):
    return {p.relative_to(path).as_posix(): digest(p) for p in path.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"}


def require(ok, context):
    if not ok:
        raise ValueError(f"Verification failed: {context}")


def provenance():
    verified = set()
    for source in read(PROVENANCE / "sources.json"):
        path = ROOT / source["location"]
        if path.suffix == ".zip":
            require(digest(path) == source["sha256"], path)
            with ZipFile(path) as z:
                require(len(z.namelist()) == source["count"] and z.testzip() is None, path)
            continue
        names = read(PROVENANCE / (Path(source["original"]).stem + ".json"))
        edited = source.get("published_sha256", {})
        require(set(edited) == set(source["edited_reports"]), source["original"])
        require(len(names) == source["count"], source["original"])
        for key, old in names.items():
            p = path / key
            require(not p.is_symlink() and digest(p) == edited.get(key, old), p)
            verified.add(p)
    print(f"Verified {len(verified)} distinct historical files and packaged skills")
    fourth = read(PROVENANCE / "HybridInfer-Panel4.json")
    require(files(HISTORY / "HybridInfer-Panel4") == fourth, "Panel 4 file inventory")
    print("Verified Panel 4 files:", len(fourth))
    fifth = read(PROVENANCE / "HybridInfer-Panel5.json")
    require(files(HISTORY / "HybridInfer-Panel5") == fifth, "Panel 5 file inventory")
    print("Verified Panel 5 files:", len(fifth))


def run(cwd, script, *args):
    env = {**os.environ, "PYTHONPATH": str((PANEL if cwd.name in ("HybridInfer-Panel4", "HybridInfer-Panel5") else cwd) / "HybridRSI"), "PYTHONUTF8": "1"}
    cmd = [sys.executable, "-B", str(script), *map(str, args)]
    return subprocess.check_output(cmd, cwd=cwd, env=env, encoding="utf-8")


def panels():
    for name in ("HybridInfer-Panel", "HybridInfer-Panel2", "HybridInfer-Panel3", "HybridInfer-Panel4", "HybridInfer-Panel5"):
        root = HISTORY / name
        runtime = SKILLS if name in ("HybridInfer-Panel4", "HybridInfer-Panel5") else root / "skills"
        status = json.loads(run(root, runtime / RSI / "scripts/panel.py", "status", "study"))
        require(status["rounds"] == 5 and not status["pending"], name)
        print(name, status["rounds"], status["state"])


def skills():
    q = read(SKILLS / EXPERT / "references/questions.json")
    require(len({x["id"] for x in q}) == len(q) == 74, "question IDs")
    require({x["id"] for x in q if x["required"]} == {"B07", "B10", "R01", "R02", "R03", "R13", "R14"}, "required IDs")
    baseline = PANEL / "skills"
    require([x for x in q if x["id"] not in ("R13", "R14", "R15", "R16")] ==
            read(baseline / EXPERT / "references/questions.json"), "original 70")
    with ZipFile(ROOT / "packages/BenchRSI-ITL.zip") as z:
        require({k: hashlib.sha256(z.read(k)).hexdigest() for k in z.namelist()}
                == files(SKILLS), "ITL ZIP contents")
    with ZipFile(ROOT / "packages/BenchRSI-baseline.zip") as z:
        require({k: hashlib.sha256(z.read(k)).hexdigest() for k in z.namelist()}
                == files(baseline), "baseline ZIP contents")
    print("Questions:", dict(Counter(x["priority"] for x in q)))
    with TemporaryDirectory() as temp:
        work = Path(temp)
        record = work / "audit" / "record.json"
        run(ROOT, SKILLS / EXPERT / "scripts/bench.py", "init", "--out", record)
        require(record.is_file() and not (record.parent / "plan.json").exists(), "audit template")
        export(work / "next", reviewer="J3", signals=["restore"], refined=True)
        require(read(PANEL / "next/trigger.json")["restore"]["ask"] in
                (work / "next" / EXPERT / "SKILL.md").read_text(encoding="utf-8"), "refined export")
        export(work / "original", method="baseline", reviewer="J0")
        for name in (EXPERT, REVIEW, RSI):
            require(files(work / "original" / name) == files(baseline / name), name)
        export(work / "legacy-j3", reviewer="J3", signals=["restore"], refined=True)
        export(work / "pinned", method="baseline", reviewer="J3", signals=["restore"], refined=True)
        require(files(work / "legacy-j3") == files(work / "pinned"), "frozen J3 API")
        export(work / "current-j3", method="new", reviewer="J3")
        require(files(work / "current-j3" / EXPERT) == files(SKILLS / EXPERT), "new expert with J3")
        export(work / "challenge", reviewer="J4", signals=["restore", "restore"], challenge=True)
        rules = read(REVIEWERS["J4"].parent / "trigger.json")
        text = (work / "challenge" / EXPERT / "SKILL.md").read_text(encoding="utf-8")
        for key, rule in rules.items():
            require(text.count(rule["ask"]) == int(key == "restore"), key)
        export(work / "p4-itl", reviewer="J4-ITL", challenge=True, signals=["delivery"])
        guide = work / "p4-itl" / EXPERT
        require("## R14 " in run(ROOT, guide / "scripts/bench.py", "ask", "--required"), "ITL preserved")
        require((work / "p4-itl" / REVIEW / "scripts/cost.py").is_file(), "J4 ledger preserved")
        export(work / "p5", method="baseline", reviewer="J5", signals=["restore"], recheck=True)
        p5 = PANEL.parent / "HybridInfer-Panel5"
        require(read(p5 / "next/trigger.json")["restore"]["ask"] in
                (work / "p5" / EXPERT / "SKILL.md").read_text(encoding="utf8"), "M4 export")
        require((work / "p5" / REVIEW / "scripts/window.py").is_file(), "J5 cost transfer")
        for bad in (dict(), dict(signals=["restore"], refined=True),
                    dict(signals=["delivery"], challenge=True)):
            try:
                export(work / "bad", recheck=True, **bad)
            except ValueError:
                continue
            raise AssertionError(bad)
        export(work / "base")
        require(files(work / "base") == files(SKILLS), "default export")
        run(ROOT, ROOT / "tools/export_skills.py", work / "cli")
        require(files(work / "cli") == files(SKILLS), "CLI default export")
        guide = work / "cli" / EXPERT
        required = run(ROOT, guide / "scripts/bench.py", "ask", "--required")
        require("## R13 " in required and "## R14 " in required, "ITL questions in exported guide")
        for label, src in REVIEWERS.items():
            target = work / label
            export(target, method="old", reviewer=label, signals=["delivery", "delivery"])
            if label in OVERLAYS:
                review = target / REVIEW
                original = files(src)
                updated = files(review)
                require(set(updated) == set(original) | {"references/itl.md"} and
                        all(updated[k] == old for k, old in original.items() if k != "SKILL.md")
                        and "references/itl.md" in (review / "SKILL.md").read_text(encoding="utf-8"),
                        label)
            else:
                require(files(target / REVIEW) == files(src), label)
            text = (target / EXPERT / "SKILL.md").read_text(encoding="utf-8")
            rules = read(PANEL / "trigger.json")
            for key, rule in rules.items():
                require(text.count(rule["ask"]) == int(key == "delivery"), key)
        # Create a disposable campaign and check the two designer tickets differ only by guide.
        study = work / "study"
        cmd = SKILLS / RSI / "scripts/panel.py"
        run(PANEL, cmd, "create", study)
        run(PANEL, cmd, "start", study, PANEL / "inputs/1", work / "base")
        tickets = list((study / "rounds/r001/tickets").iterdir())
        require(len(tickets) == 2, "ticket count")
        guided, plain = sorted(tickets, key=lambda p: not (p / "guide").is_dir())
        require(files(guided / "guide") == files(SKILLS / EXPERT), "expert guide")
        require({k: v for k, v in files(guided).items() if not k.startswith("guide/")}
                == files(plain), "common material")
        require(files(study / "rounds/r001/reviewer") == files(SKILLS / REVIEW), "reviewer")
    print("Verified skill exports and isolated ticket contents")


if __name__ == "__main__":
    provenance()
    skills()
    panels()
    if "--all-guides" in sys.argv:
        print(run(PANEL, PANEL / "check_guides.py").strip())
