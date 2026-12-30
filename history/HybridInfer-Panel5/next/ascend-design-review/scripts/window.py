"""Reprice frozen four-point forecasts without reading candidate timings."""
import json
import math
from pathlib import Path
from statistics import median
import sys


def require(ok):
    if not ok:
        raise ValueError("invalid forecast or non-finite calculation")


def vector(v, n, share=False):
    require(type(v) is list and len(v) == n)
    for x in v:
        require(type(x) in (float, int) and math.isfinite(x))
        require(0 <= x <= 1 if share else x > 0)
    return v


def forecast(data):
    require(set(data) == {'points', 'share', 'base', 'anchors', 'forced', 'margin'})
    q = vector(data['points'], 4)
    w = vector(data['share'], 4, True)
    ref = vector(data['base'], 2)
    f, m = vector([data['forced'], data['margin']], 2)
    require(f < 1 and m < 2)
    samples = data['anchors']
    require(type(samples) is list and len(samples) > 0)
    ratios = []
    for pair in samples:
        require(type(pair) is list and len(pair) == 2)
        ratios.append([min(2.5, max(.4, median(vector(a, 3))/p)) for a,p in zip(pair,ref)])

    def stats(v):
        x, xf, y, yf = vector(v, 4)
        mix = (1-f)*x + f*xf
        limit = (mix*(2+m)/(2-m) - (1-f)*y)/f
        require(math.isfinite(limit))
        return dict(points=v, amplification=vector([xf/x,yf/y], 2),
                    limit_us=limit, reachable=limit > 0)

    out = {}
    for name in ('static','live','unit','lag'):
        series = []
        for k, ratio in enumerate(ratios):
            change = (ratios[k-1] if k else [1,1]) if name == 'lag' else ratio
            weight = [0]*4 if name == 'static' else [1]*4 if name == 'unit' else w
            series.append(vector([a*(1+b*(change[i%2]-1))
                                  for i,(a,b) in enumerate(zip(q,weight))], 4))
        out[name] = dict(series=series, **stats(list(map(median,zip(*series)))))
    return out


if __name__ == '__main__':
    print(json.dumps(forecast(json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))),
                     allow_nan=False, indent=2))
