"""Redis-backed sliding-window rate limiter."""
import time

import redis
from fastapi import Depends, HTTPException

from app.auth import verify_api_key
from app.config import settings
from app.redis_store import get_redis


def check_rate_limit(user_id: str = Depends(verify_api_key)) -> str:
    """Allow at most RATE_LIMIT_PER_MINUTE requests per user in 60 seconds."""
    now = time.time()
    window_start = now - 60
    key = f"rate:{user_id}"
    r = get_redis()

    try:
        pipe = r.pipeline()
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zcard(key)
        pipe.zadd(key, {str(now): now})
        pipe.expire(key, 120)
        _, count, _, _ = pipe.execute()
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="Rate limiter unavailable") from exc

    if int(count) >= settings.rate_limit_per_minute:
        r.zrem(key, str(now))
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: {settings.rate_limit_per_minute} req/min",
            headers={"Retry-After": "60"},
        )

    return user_id
