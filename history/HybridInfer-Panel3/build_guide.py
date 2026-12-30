"""Build an isolated copy for a declared workload. Never edit installed skills."""
from pathlib import Path
import shutil,json,argparse
from followup import apply
def build(target,signals,old=False,refined=False):
    home=Path(__file__).resolve().parent
    rules=json.loads((home/'trigger.json').read_text(encoding='utf8'))
    if not set(signals)<=rules.keys():
        raise ValueError('unknown trigger')
    if target.exists():raise FileExistsError('choose a new directory')
    source=home/('old' if old else 'skills')/'ascend-serving-eval'
    shutil.copytree(source,target)
    apply(target,signals,refined=refined)
    print('attached',','.join(rules[f]['id'] for f in dict.fromkeys(signals)) or 'none')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('target',type=Path)
    parser.add_argument('--signals',nargs='*',default=[])
    parser.add_argument('--old-method',action='store_true')
    parser.add_argument('--refined',action='store_true',help='post-study wording, requires new validation')
    args=parser.parse_args()
    build(args.target,args.signals,args.old_method,args.refined)
