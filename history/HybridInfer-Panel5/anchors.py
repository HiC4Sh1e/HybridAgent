"""Common microbenchmarks only, no workload or proposal import. All prices in microseconds."""
import timeit,statistics,sys,json,platform
from pathlib import Path

def data(n):
    def comparison(size):
        return (f'a=bytes({size}); b=a[:-1]+b"x"','a.startswith(b)',4000 if size<1000 else 256,8)
    def ordered(rows):
        return (f'from collections import OrderedDict; a=OrderedDict((i,i) for i in range({rows}))','[v for v in a if v%4==0]',64,1)
    def validate(k):
        return (f'from itertools import repeat;from operator import is_;from array import array;a=[13]*{k}',
          'all(map(is_,map(type,a),repeat(int)));b=array("I",a);max(b);b.tobytes()',12,1)
    def page(size):
        return (f'from base64 import b64decode,b64encode; s=b64encode(bytes({size})).decode()','b64decode(s,validate=True)',6,1)
    def packet(size):
        return (f'r=[(i,129) for i in range({size})]','for i,c in r:\n if type(i) is not int or type(c) is not int or c<1: raise ValueError()',2,1)
    def numbers(size):
        return (f'r=[9]*{size}','for c in r:\n if type(c) is not int or c<0: raise ValueError()',8,1)
    return {1:[comparison(32),comparison(8192)],2:[validate(2048)]*2,3:[page(32768)]*2,4:[packet(8192)]*2,5:[numbers(3072)]*2}[n]

def sample(n,repeat=3):
    prices=[]
    for setup,stmt,count,scale in data(n):
        t=timeit.Timer(stmt,setup)
        t.timeit(1)
        prices.append([t.timeit(count)*1e6/count*scale for _ in range(repeat)])
    return prices

def initial():
    d={}
    for n in range(1,6):
        p=sample(n,11)
        d[n]=dict(primitive=[dict(setup=s,stmt=t,multiplier=m) for s,t,c,m in data(n)],samples_us=p,base_us=list(map(statistics.median,p)))
    with Path('prices.json').open('x',encoding='utf8',newline='\n') as f:json.dump(d,f,indent=2)
if __name__=='__main__':initial()
