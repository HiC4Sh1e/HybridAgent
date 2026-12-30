"""Bounded queue with cancellation, ID reuse and anti-starvation."""
from collections import OrderedDict
import random,weakref,time,gc
API='Queue'
class Payload:pass
def make():
    def check(Q):
        checks=0
        def invalid(f,*args):
            try:f(*args)
            except ValueError:return
            raise AssertionError('accepted invalid operation')
        q=Q(2)
        payload=Payload()
        ref=weakref.ref(payload)
        t=q.submit(1,False,payload)
        invalid(q.submit,True,False,None)
        invalid(q.submit,1,True,None)
        invalid(q.submit,2,0,None)
        assert not q.cancel(True,t)
        assert not q.cancel(1,float(t))
        assert q.cancel(1,t) is True
        del payload
        gc.collect()
        assert ref() is None,'cancelled payload retained'
        j=q.submit(1,True,None)
        assert type(j)==int and j!=t and not q.cancel(1,t)
        h=q.submit('1',False,'x')
        invalid(q.submit,8,True,None)
        assert q.take()==(1,j,None) and q.take()==('1',h,'x')
        assert q.take() is None
        # Cancel the last waiting background request with three urgent deliveries accrued.
        q=Q(16)
        a=q.submit('a',False,None)
        for i in range(8):q.submit(i,True,i)
        for i in range(3):assert q.take()[0]==i
        assert q.cancel('a',a)
        q.submit('b',False,None)
        assert [q.take()[0] for _ in range(4)]==[3,4,5,'b']
        q=Q(64)
        pending=OrderedDict()
        tickets=set()
        stale=[]
        rng=random.Random(521)
        burst=0
        for i in range(14000):
            u=rng.random()
            if (u<.54 and len(pending)<64) or not pending:
                k=rng.randrange(90)
                while k in pending:k=(k+1)%90
                item=Payload()
                urgent=rng.random()<.75
                j=q.submit(k,urgent,item)
                assert type(j)==int and j not in tickets
                tickets.add(j)
                pending[k]=[j,urgent,item]
            elif u<.72:
                k=rng.choice(tuple(pending));t=pending.pop(k)[0]
                assert q.cancel(k,t) is True
                stale.append((k,t))
            else:
                fast=next((k for k in pending if pending[k][1]),None)
                slow=next((k for k in pending if not pending[k][1]),None)
                k=fast if slow is None or (fast is not None and burst<3) else slow
                j,urgent,item=pending.pop(k)
                assert q.take()==(k,j,item),'wrong winner at '+str(i)
                burst=burst+1 if urgent and slow is not None else 0
                stale.append((k,j))
            if not any(not row[1] for row in pending.values()):burst=0
            if stale:assert q.cancel(*rng.choice(stale)) is False
            checks+=1
        return dict(events=checks,unique=len(tickets),payload='weakref released',fairness='3 + cancel + 3 + 1')
    def one(Q):
        q=Q(512)
        for i in range(500):q.submit(i,bool(i%4),i)
        count=0
        for i in range(3334):
            j=q.submit(-1,bool(i%4),None)
            assert q.cancel(-1,j)
            for a in range(2):
                k=q.take()[0]
                q.submit(k,bool((2*i+a+1)%4),i)
                count+=k
        return count
    def measure(Q,p):
        start=time.perf_counter_ns()
        count=one(Q)
        us=(time.perf_counter_ns()-start)/20504/1000
        return us,dict(operations=20504,checksum=count)
    return check,measure
