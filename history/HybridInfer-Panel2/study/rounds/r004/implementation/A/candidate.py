from bisect import bisect_right,insort_right
class Meter:
    def __init__(self):
        self.ts=[]
        self.ks=[]
        self.total=0
        self.pos=[]
        self.sorted_n=0
        self.longest=0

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
                self.pos.append(gap)
                if gap>self.longest:self.longest=gap
        self.ts.append(ns)
        self.ks.append(k)
        self.total+=k
        return True

    def report(self):
        if self.total<2:return (self.total,None,None,None,None)
        m=self.total-1
        p=len(self.pos)
        if m//100>=p:return self.total,0,0,0,self.longest
        if self.sorted_n!=p:
            self.pos.sort()
            self.sorted_n=p
        def at(d):
            return 0 if d>=p else self.pos[p-1-d]
        return self.total,at(m//2),at(m//10),at(m//100),self.longest
