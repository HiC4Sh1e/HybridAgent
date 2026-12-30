from collections import OrderedDict
class Queue:
    def __init__(self,limit):
        if type(limit) is not int or limit<1:raise ValueError()
        self.limit=limit
        self.groups=(OrderedDict(),OrderedDict())
        self.burst=0
        self.serial=[2,1]
    def submit(self,key,urgent,payload):
        if type(key) not in (int,str) or type(urgent) is not bool:raise ValueError()
        slow,fast=self.groups
        if len(slow)+len(fast)>=self.limit or key in slow or key in fast:raise ValueError()
        ticket=self.serial[urgent]
        self.groups[urgent][key]=(ticket,payload)
        self.serial[urgent]+=2
        return ticket
    def cancel(self,key,ticket):
        if type(key) not in (int,str) or type(ticket) is not int:return False
        row=self.groups[ticket&1]
        rec=row.get(key)
        if rec is None or rec[0]!=ticket:return False
        del row[key]
        if not self.groups[0]:self.burst=0
        return True
    def take(self):
        slow,fast=self.groups
        if fast and (not slow or self.burst<3):
            row=fast
            if slow:self.burst+=1
        elif slow:
            self.burst=0
            row=slow
        else:return None
        key,(ticket,payload)=row.popitem(last=False)
        return key,ticket,payload
