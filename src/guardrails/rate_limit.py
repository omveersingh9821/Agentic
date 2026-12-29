# Topic 11: limit how often one caller can use the agent (protects cost and the service).
# "Sliding window": remember the times of each caller's recent requests; if there are
# already `limit` in the last 60 seconds, refuse.

import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit, window_seconds=60):
        self.limit = limit
        self.window = window_seconds
        self.calls = defaultdict(deque)  # caller → times of their recent requests

    def allow(self, caller):
        now = time.time()
        recent = self.calls[caller]
        while recent and now - recent[0] > self.window:
            recent.popleft()  # forget requests older than the window
        if len(recent) >= self.limit:
            return False
        recent.append(now)
        return True
