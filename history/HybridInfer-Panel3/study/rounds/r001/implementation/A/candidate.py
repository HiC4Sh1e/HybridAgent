def match_many(self, keys):
    entries = self.entries
    if not entries or not keys:
        return [None] * len(keys)
    result = []
    if len(keys) < 4 or len(entries) < 16:
        candidates = sorted(entries,key=len,reverse=True)
        for query in keys:
            for key in candidates:
                if len(key) <= len(query) and query.startswith(key):
                    entries.move_to_end(key)
                    result.append(entries[key])
                    break
            else:
                result.append(None)
        return result
    groups = {}
    for key in entries:
        groups.setdefault(len(key),[]).append(key)
    order = sorted(groups,reverse=True)
    indices = {}
    for query in keys:
        found = None
        for size in order:
            if size > len(query):
                continue
            group = groups[size]
            if len(group) >= 16:
                if size not in indices:
                    a,b=group[:2]
                    lo,hi=max(0,size-32),size
                    if a[lo:] == b[lo:]:
                        lo,hi=0,lo
                        while hi-lo>32:
                            mid=(lo+hi)//2
                            if a[lo:mid]==b[lo:mid]:
                                lo=mid
                            else:
                                hi=mid
                    buckets={}
                    for key in group:
                        buckets.setdefault(key[lo:hi],[]).append(key)
                    indices[size]=(lo,hi,buckets)
                lo,hi,buckets=indices[size]
                group=buckets.get(query[lo:hi],())
            for key in group:
                if query.startswith(key):
                    entries.move_to_end(key)
                    found=entries[key]
                    break
            if found is not None:
                break
        result.append(found)
    return result
