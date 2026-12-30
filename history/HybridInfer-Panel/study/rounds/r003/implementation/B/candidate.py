from math import ceil

def delivery_stats(deliveries,start,end,tokens):
    first,last=deliveries[0][0],deliveries[-1][0]
    count=len(deliveries)
    n=tokens-1
    z=tokens-count
    if not n:
        a=b=c=None
    elif first==last or ceil(99*n/100)<=z:
        a=b=c=0.0
    else:
        rows=iter(deliveries)
        previous=next(rows)[0]
        gaps=[]
        for current,_ in rows:
            gaps.append(current-previous)
            previous=current
        gaps.sort()
        i=ceil(50*n/100)-z
        j=ceil(95*n/100)-z
        k=ceil(99*n/100)-z
        a=gaps[i-1]/1e6 if i>0 else 0.
        b=gaps[j-1]/1e6 if j>0 else 0.
        c=gaps[k-1]/1e6
    return dict(ttft_ms=(first-start)/1e6,elapsed_ms=(end-start)/1e6,
                tpot_ms=(last-first)/1e6/n if n else None,
                delivery_count=count,itl_samples=n,
                token_gap_p50_ms=a,token_gap_p95_ms=b,token_gap_p99_ms=c,
                itl_p50_ms=a,itl_p95_ms=b,itl_p99_ms=c)
