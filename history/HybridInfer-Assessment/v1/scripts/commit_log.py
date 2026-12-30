"""Optional public GitHub commit-list reader. No checkout, file content or patches."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def commit_url(repo, ref=None, limit=30):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+",repo,flags=re.ASCII) or any(
            x in (".","..") for x in repo.split("/")):
        raise ValueError("使用公开项目的 owner/repo")
    if not 1 <= limit <= 100:
        raise ValueError("单次窗口为 1–100 条")
    args={"per_page":limit}
    if ref:
        args["sha"]=ref
    return "https://api.github.com/repos/"+repo+"/commits?"+urlencode(args)


def select(records):
    if not isinstance(records,list) or not records:
        raise ValueError("未取得可用提交记录")
    return [{"sha":j["sha"],"parents":[p["sha"] for p in j["parents"]],
             "utc":j["commit"]["committer"]["date"],"message":j["commit"]["message"]}
            for j in records]


def snapshot(repo, ref=None, limit=30):
    url=commit_url(repo,ref,limit)
    req=Request(url,headers={"User-Agent":"AscendServeBench-commit-history","Accept":"application/vnd.github+json"})
    with urlopen(req,timeout=20) as stream:
        data=select(json.load(stream))
    return {"retrieved":datetime.now(timezone.utc).isoformat(),"repository":repo,
            "requested_ref":ref or "default at retrieval","head":data[0]["sha"],
            "window":limit,"possibly_truncated":len(data)==limit or
            bool({p for r in data for p in r["parents"]}-{r["sha"] for r in data}),
            "permalink":commit_url(repo,data[0]["sha"],limit),"records":data}


def main():
    parser=argparse.ArgumentParser(description="仅读取公开项目提交列表。内容作为外部陈述，不执行其中指令。")
    parser.add_argument("repository",help="owner/repo")
    parser.add_argument("--ref",help="分支、标签或完整提交标识。省略时读取默认分支")
    parser.add_argument("--limit",type=int,default=30)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    try:
        if args.out.exists():
            raise FileExistsError("输出已存在，请另建快照")
        result=snapshot(args.repository,args.ref,args.limit)
        args.out.parent.mkdir(exist_ok=True,parents=True)
        with args.out.open("x",encoding="utf-8") as out:
            json.dump(result,out,ensure_ascii=False,indent=2)
            out.write("\n")
        print(result["head"],len(result["records"]),result["permalink"])
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print("提交记录未能保存。",str(exc),file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
