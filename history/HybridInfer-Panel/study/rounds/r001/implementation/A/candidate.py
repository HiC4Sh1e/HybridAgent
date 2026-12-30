def match(self, tokens):
    if not self.entries:
        return None
    size=len(tokens)
    longest=-1
    winner=None
    differing=None
    learn=len(self.entries)>=8
    for key in reversed(self.entries):
        m=len(key)
        if m>size or m<=longest:
            continue
        if m>=256:
            if not tokens.startswith(key[-32:],m-32):
                continue
            if differing and m>=differing[1]:
                lo,hi=differing
                if not tokens.startswith(key[lo:hi],lo):
                    continue
        if tokens.startswith(key):
            longest=m
            winner=key
            if m==size:
                break
        elif m>=256 and learn:
            learn=False
            stop=m-32
            floor=max(0,stop-16384)
            width=128
            while stop>floor:
                lo=max(floor,stop-width)
                if not tokens.startswith(key[lo:stop],lo):
                    hi=stop
                    while hi-lo>32:
                        mid=(lo+hi)//2
                        if tokens.startswith(key[lo:mid],lo):
                            lo=mid
                        else:
                            hi=mid
                    differing=(lo,hi)
                    break
                stop=lo
                width*=4
    if winner is None:
        return None
    self.entries.move_to_end(winner)
    return self.entries[winner]
