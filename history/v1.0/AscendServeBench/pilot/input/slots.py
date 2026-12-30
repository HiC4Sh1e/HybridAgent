"""One slot. Callbacks may arrive later than cancellation. No external dependencies."""
class Server:
    def __init__(self):
        self.requests = {}
        self.out = []
    def start(self, user, key):
        if 0 in self.requests:
            raise ValueError('full')
        self.requests[0] = (user, key)
        return lambda text: self.finish(0, text)
    def cancel(self, key):
        if 0 in self.requests and self.requests[0][1] == key:
            self.requests.pop(0)
    def finish(self, slot, text):
        if slot in self.requests:
            self.out.append((*self.requests.pop(slot), text))
