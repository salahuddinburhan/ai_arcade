"""An atomic sliding window and the daily model budget, shared by gateway workers through Redis."""

from datetime import datetime, timedelta, timezone
import math
import threading
import time
from uuid import uuid4

from fastapi import HTTPException
from redis import Redis

import logging

from shared.arcade import setting
from shared.logs import log_event

LIMITS = {
    "login": (5, 900),
    "register": (10, 3600),
    "forgot": (3, 3600),
    "action": (30, 60),
    "poll": (120, 60),
    "new_game": (10, 3600),
    "leaderboard": (30, 60),
}

SLIDING_WINDOW = """
local stamp = redis.call('TIME')
local now = tonumber(stamp[1]) * 1000 + math.floor(tonumber(stamp[2]) / 1000)
local window = tonumber(ARGV[1])
local max_count = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= max_count then
    local first = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return math.max(1, math.ceil((tonumber(first[2]) + window - now) / 1000))
end
if ARGV[4] == '1' then
    redis.call('ZADD', KEYS[1], now, ARGV[3])
    redis.call('PEXPIRE', KEYS[1], window)
end
return 0
"""


class MemoryStore:
    """Redis stand-in for the Player build: one gateway process, so counters can live in its memory.

    It has only what RateLimiter and DailyBudget use. Counters are lost when the launcher stops,
    which only resets rate limits and the day's budget early.
    """

    def __init__(self, clock=time.monotonic):
        self.lock = threading.Lock()
        self.windows = {}
        self.values = {}
        self.clock = clock

    def sliding_window(self, keys, args):
        key, (window_ms, max_count, _, count) = keys[0], args
        now = self.clock()
        window = window_ms / 1000
        with self.lock:
            stamps = [stamp for stamp in self.windows.get(key, ()) if stamp > now - window]
            if len(stamps) >= max_count:
                self.windows[key] = stamps
                return max(1, math.ceil(stamps[0] + window - now))
            if count:
                stamps.append(now)
            self.windows[key] = stamps
            return 0

    def get(self, key):
        with self.lock:
            return self.values.get(key)

    def incrby(self, key, amount):
        with self.lock:
            self.values[key] = self.values.get(key, 0) + amount

    def expire(self, key, seconds):
        pass   # a day's budget key is per date; old days are never read again

    def pipeline(self):
        return MemoryPipeline(self)


class MemoryPipeline:
    def __init__(self, store):
        self.store, self.steps = store, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def incrby(self, key, amount):
        self.steps.append(lambda: self.store.incrby(key, amount))

    def expire(self, key, seconds):
        self.steps.append(lambda: self.store.expire(key, seconds))

    def execute(self):
        for step in self.steps:
            step()
        self.steps = []


class RateLimiter:
    """Counters in Redis, shared by every gateway worker; in memory when REDIS_URL is "memory" (Player build)."""

    def __init__(self):
        url = setting("REDIS_URL")
        if url == "memory":
            self.redis = MemoryStore()
            self.sliding_window = self.redis.sliding_window
        else:
            self.redis = Redis.from_url(url)
            self.sliding_window = self.redis.register_script(SLIDING_WINDOW)

    def take(self, rule, who, *, count=True):
        limit, seconds = LIMITS[rule]
        wait = self.sliding_window(
            keys=[f"arcade:limit:{rule}:{who}"],
            args=[seconds * 1000, limit, uuid4().hex, int(count)],
        )
        if wait:
            log_event("rate_limited", logging.WARNING, rule=rule)
            raise HTTPException(
                429,
                "Too many requests. Please wait a moment.",
                headers={"Retry-After": str(wait)},
            )


BUDGET_SECONDS = 2 * 24 * 3600   # a day's counter is kept for two days, then Redis drops it
DEFAULT_DAILY_TOKENS = 200_000


def seconds_to_midnight(now=None):
    """Seconds until the next UTC midnight, when a new day's budget starts (at least 1)."""
    now = now or datetime.now(timezone.utc)
    midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), timezone.utc)
    return max(1, math.ceil((midnight - now).total_seconds()))


class DailyBudget:
    """Model tokens per player per UTC day (brief 4.2), shared by every gateway worker through Redis.

    Game services report what a response cost in X-Tokens-Used; add() counts it. check() refuses the
    next model action once the day's count is over DAILY_TOKEN_BUDGET.
    """

    def __init__(self, redis):
        self.redis = redis

    @staticmethod
    def limit():
        try:
            return int(setting("DAILY_TOKEN_BUDGET", str(DEFAULT_DAILY_TOKENS)))
        except ValueError:
            return DEFAULT_DAILY_TOKENS

    @staticmethod
    def key(who, now=None):
        day = (now or datetime.now(timezone.utc)).date().isoformat()
        return f"arcade:budget:{who}:{day}"

    def used(self, who):
        return int(self.redis.get(self.key(who)) or 0)

    def check(self, who):
        if self.used(who) > self.limit():
            log_event("rate_limited", logging.WARNING, rule="daily_budget")
            raise HTTPException(
                429,
                "Daily limit reached. Come back tomorrow.",
                headers={"Retry-After": str(seconds_to_midnight())},
            )

    def add(self, who, tokens):
        if tokens <= 0:
            return
        key = self.key(who)
        with self.redis.pipeline() as pipe:
            pipe.incrby(key, tokens)
            pipe.expire(key, BUDGET_SECONDS)
            pipe.execute()
