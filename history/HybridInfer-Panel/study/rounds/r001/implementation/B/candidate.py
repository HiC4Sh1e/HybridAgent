def match(self,tokens):
    if not self.entries:
        return None
    n=len(tokens)
    if n<4096:
        best=max((k for k in self.entries if tokens.startswith(k)),key=len,default=None)
        if best is None:
            return None
        self.entries.move_to_end(best)
        return self.entries[best]
    for key in sorted(reversed(self.entries),key=len,reverse=True):
        m=len(key)
        if m>n:
            continue
        if m>=4096:
            if not tokens.endswith(key[-32:],0,m):
                continue
            if not tokens.endswith(key[-(m//16):],0,m):
                continue
        if tokens.startswith(key):
            self.entries.move_to_end(key)
            return self.entries[key]
    return None
