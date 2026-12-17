"""Process-local sliding windows. Use a shared store before scaling out."""
from collections import deque, OrderedDict
import math
from time import monotonic

class Window:
    def __init__(self, count, seconds, max_keys=4096):
        self.count, self.seconds, self.max_keys = count, seconds, max_keys
        self.events = OrderedDict()

    def check(self, key, now=None):
        # Called synchronously on the single event loop, with no intervening await.
        now = monotonic() if now is None else now
        cutoff = now - self.seconds
        while self.events:
            oldest = next(iter(self.events.values()))
            if oldest[-1] > cutoff:
                break
            self.events.popitem(last=False)
        if key not in self.events and len(self.events) >= self.max_keys:
            return self.seconds
        hits = self.events.setdefault(key, deque())
        while hits and hits[0] <= cutoff:
            hits.popleft()
        if len(hits) >= self.count:
            return max(1, math.ceil(hits[0] - cutoff))
        hits.append(now)
        self.events.move_to_end(key)
        return 0
