"""Attach only questions whose prerequisites were explicitly declared."""
from pathlib import Path
import json,sys
def apply(guide,signals,*,refined=False):
    guide=Path(guide)
    home=Path(__file__).resolve().parent
    rules=json.loads(((home/'next' if refined else home)/'trigger.json').read_text(encoding='utf8'))
    if not set(signals)<=rules.keys():raise ValueError('unknown trigger')
    file=guide/'SKILL.md'
    if '## 条件追问' in file.read_text(encoding='utf8'):raise ValueError('use fresh copy')
    if not signals:return
    with file.open('a',encoding='utf8',newline='\n') as f:
        f.write('\n## 条件追问\n\n先读原场景，保留原先的业务验收。在设计阶段说明将如何验证。若触发前提与实际工作不符，说明证据并跳过，不需为了回答而引入新功能。\n')
        if refined:
            f.write('\n追问只补当前方案缺失的反例。先保留原题的单因素对照和失败后回退验证。多项同时触发时选最可能推翻方案的一项深入，其余写明判断。\n')
        for signal in dict.fromkeys(signals):
            item=rules[signal]
            f.write('\n- 出现'+item['title']+'时，在'+item['id']+'后继续考虑。'+item['ask']+'\n')
if __name__=='__main__':apply(sys.argv[1],sys.argv[2:])
