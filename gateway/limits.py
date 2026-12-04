"""An atomic sliding window shared by gateway workers."""

from uuid import uuid4

from fastapi import HTTPException
from redis import Redis

from shared.arcade import setting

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


class RateLimiter:
    def __init__(self):
        self.redis = Redis.from_url(setting("REDIS_URL"))
        self.sliding_window = self.redis.register_script(SLIDING_WINDOW)

    def take(self, rule, who, *, count=True):
        limit, seconds = LIMITS[rule]
        wait = self.sliding_window(
            keys=[f"arcade:limit:{rule}:{who}"],
            args=[seconds * 1000, limit, uuid4().hex, int(count)],
        )
        if wait:
            raise HTTPException(
                429,
                "Too many requests. Please wait a moment.",
                headers={"Retry-After": str(wait)},
            )
