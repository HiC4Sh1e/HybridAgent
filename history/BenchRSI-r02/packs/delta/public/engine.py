from dataclasses import dataclass


@dataclass(frozen=True)
class _Page:
    parent: object
    pair: tuple


def _chain(tip):
    pages = []
    while tip is not None:
        pages.append(tip)
        tip = tip.parent
    return pages[::-1]


def _save(tip, ready):
    prior = _chain(tip)
    node = None
    for i in range(0, len(ready) - 1, 2):
        pair = ready[i:i + 2]
        old = prior[i // 2] if i // 2 < len(prior) else None
        if old and old.pair == pair:
            node = old
        else:
            node = _Page(node, pair)
    return node


def _span(prompt, tokens):
    n = 0
    for a, b in zip(prompt, tokens):
        if a != b:
            break
        n += 1
    return n - n % 2


@dataclass
class _Entry:
    tokens: tuple


class _Shelf:
    def __init__(self, capacity):
        self.capacity = capacity
        self.entries = []

    def find(self, prompt):
        return max(reversed(self.entries),
                   key=lambda row: _span(prompt, row.tokens), default=None)

    def publish(self, prompt):
        tokens = prompt[:len(prompt) // 2 * 2]
        if not tokens:
            return
        for i, row in enumerate(self.entries):
            if row.tokens == tokens:
                self.entries.append(self.entries.pop(i))
                return
        if len(self.entries) == self.capacity:
            row = self.entries.pop(0)
            row.tokens = tokens
        else:
            row = _Entry(tokens)
        self.entries.append(row)


@dataclass
class _Work:
    prompt: tuple
    tip: object = None
    ticket: int = 0
    done: int = 0
    source: object = None

    def launch(self, shelf, ticket):
        self.ticket = ticket
        self.source = shelf.find(self.prompt)
        if not self.discount():
            self.source = None
        snapshot = tuple(t for page in _chain(self.tip) for t in page.pair)
        self.done = max(_span(self.prompt, snapshot), self.discount())
        return ticket, self.done

    def discount(self):
        return _span(self.prompt, self.source.tokens) if self.source else 0


class Engine:
    def __init__(self, capacity):
        self.shelf = _Shelf(capacity)
        self.counter = 0
        self.active = {}
        self.waiting = {}

    def _launch(self, job):
        self.counter += 1
        self.active[self.counter] = job
        return job.launch(self.shelf, self.counter)

    def submit(self, name, prompt):
        self.waiting[name] = _Work(tuple(prompt))
        return self.retry(name, prompt)

    def retry(self, name, prompt):
        job = self.waiting[name]
        job.prompt = tuple(prompt)
        return self._launch(job)

    def advance(self, ticket, count):
        job = self.active.get(ticket)
        if not job or job.done + count > len(job.prompt):
            return False
        job.done += count
        return True

    def fail(self, ticket):
        job = self.active.pop(ticket, None)
        if not job:
            return False
        job.tip = _save(job.tip, job.prompt[:job.done])
        return True

    def _close(self, job):
        del self.active[job.ticket]
        name = next(k for k, item in self.waiting.items() if item is job)
        del self.waiting[name]

    def cancel(self, ticket):
        job = self.active.get(ticket)
        if not job:
            return False
        self._close(job)
        return True

    def finish(self, ticket):
        job = self.active.get(ticket)
        if not job or job.done != len(job.prompt):
            return None
        charge = job.done - job.discount()
        self.shelf.publish(job.prompt)
        self._close(job)
        return charge
