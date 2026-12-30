"""One slot. Callbacks may arrive later than cancellation. No external dependencies."""
class Server:
    def __init__(self):
        self.requests = {}
        self.out = []
    def start(self, user, key):
        if 0 in self.requests:
            raise ValueError('full')
        # Each start creates a distinct tuple, even if user and key repeat.
        attempt = (user, key)
        self.requests[0] = attempt
        return lambda text: self.finish(0, text, attempt)
    def cancel(self, key):
        if 0 in self.requests and self.requests[0][1] == key:
            self.requests.pop(0)
    def finish(self, slot, text, attempt):
        if self.requests.get(slot) is attempt:
            self.out.append((*self.requests.pop(slot), text))
