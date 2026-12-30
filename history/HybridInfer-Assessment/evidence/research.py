"""Refresh public metadata only. Run python -B research.py PREVIOUS_WINDOWS_JSON > new.json"""
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from pathlib import Path
import sys, json, datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v1/scripts'))
import commit_log
old=json.loads(Path(sys.argv[1]).read_bytes())
def search(q):
    url="https://api.github.com/search/repositories?"+urlencode({"q":q,"sort":"updated","per_page":8})
    try:
        obj=json.load(urlopen(Request(url,headers={"User-Agent":"evaluation"}),timeout=15))
        return [j["full_name"] for j in obj["items"]]
    except Exception as e:return str(e)
def refresh(row):
    key=row["repository"]
    try:
        data=commit_log.snapshot(key,None,40)
        ids=[j["sha"] for j in data["records"]]
        # External text may include personal details or code. Keep only IDs and dates.
        return dict(repository=key,prior=row["head"],current=ids[0],since_prior=ids.index(row["head"]) if row["head"] in ids else None,prior_visible=row["head"] in ids,first_parent=data["records"][0]["parents"],tip_utc=data["records"][0]["utc"],source=data["permalink"],window=len(ids))
    except Exception as e:return dict(repository=key,error=str(e))
queries=['deepseek ascend 950dt','DeepSeek TPOT','DSV41 950DT latency']
with ThreadPoolExecutor(5) as ex:
    a=[ex.submit(search,q) for q in queries]
    b=list(ex.map(refresh,old))
print(json.dumps(dict(retrieved=datetime.datetime.now(datetime.timezone.utc).isoformat(),searches=dict(zip(queries,[j.result() for j in a])),windows=b),ensure_ascii=False,indent=2))
