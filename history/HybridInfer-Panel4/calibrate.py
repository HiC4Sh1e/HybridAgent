"""Public single-thread reference operations. No candidate calls."""
import timeit, statistics, json
from pathlib import Path

ops={
    "dict_hit":("table={i:i for i in range(100)}","table.get(61)",5000),
    "encode_ids_16k":("from array import array; a=[13]*16384","b=array('I',a);max(b);b.tobytes()",12),
    "validate_list_16k":("a=[13]*16384","all(type(x) is int and 0<=x<256 for x in a)",8),
    "bytes_prefix_16k":("a=bytes(65536);b=bytes(65540)","b.startswith(a)",500),
    "tuple_match_miss_16k_8_last":("a=bytes(65536);b=(a[:-1]+b'x',)*8","a.startswith(b)",128),
    "bytes_slice_hash_16k":("a=bytes(65540)","hash(a[:65536])",100),
    "base64_decode_16KiB":("from base64 import b64decode,b64encode; a=b64encode(bytes(16384)).decode()","b64decode(a,validate=True)",128),
    "sort_4k_ints":("from random import Random; a=Random(5).sample(range(1000000),4096)","sorted(a)",20),
    "scan_sum_4k":("a=list(range(4096))","sum(a)",200),
    "scan_python_pairs_4k":("a=list(enumerate(range(4096)))","sum(x+y for x,y in a)",40),
    "make_dict_4k_pairs":("a=list(enumerate(range(4096)))","dict(a)",60),
    "copy_64KiB":("a=bytes(65536)","bytearray(a)",200)
}
if __name__=='__main__':
    out={}
    for name,(setup,stmt,n) in ops.items():
        times=timeit.repeat(stmt,setup,number=n,repeat=9)
        out[name]=dict(us=round(statistics.median(times)*1e6/n,6),n=n,setup=setup,stmt=stmt)
    p=Path("public_cost.json")
    with p.open("x",encoding="utf8",newline="\n") as f:json.dump(out,f,indent=2)
    print({k:v['us'] for k,v in out.items()})
