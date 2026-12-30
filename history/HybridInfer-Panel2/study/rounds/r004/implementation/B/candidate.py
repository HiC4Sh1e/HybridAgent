from bisect import bisect_right,insort_right
class Meter:
    def __init__(self):
        self.ts=[]
        self.ks=[]
        self.total=0
        self.blocks=[[]]
        self.splits=[]

    def add(self,seq,ns,k):
        if type(seq) is not int or type(ns) is not int or type(k) is not int or not 0<=seq<=len(self.ts) or ns<0 or k<1:
            raise ValueError()
        if seq<len(self.ts):
            if self.ts[seq]==ns and self.ks[seq]==k:return False
            raise ValueError()
        if seq:
            gap=ns-self.ts[-1]
            if gap<0:raise ValueError()
            if gap:
                i=bisect_right(self.splits,gap)
                block=self.blocks[i]
                insort_right(block,gap)
                if len(block)==257:
                    self.blocks.insert(i+1,block[128:])
                    del block[128:]
                    self.splits.insert(i,block[-1])
        self.ts.append(ns)
        self.ks.append(k)
        self.total+=k
        return True

    def report(self):
        if self.total<2:return (self.total,None,None,None,None)
        m=self.total-1
        i=len(self.blocks)-1
        skip=0
        def at(d):
            nonlocal i,skip
            while i>=0 and d>=skip+len(self.blocks[i]):
                skip+=len(self.blocks[i])
                i-=1
            return 0 if i<0 else self.blocks[i][-1-d+skip]
        c=at(m//100)
        b=at(m//10)
        a=at(m//2)
        return self.total,a,b,c,self.blocks[-1][-1] if self.blocks[-1] else 0
