"""Redis-backed monthly budget guard."""
from datetime import datetime, timezone

import redis
from fastapi import HTTPException

from app.config import settings
from app.redis_store import get_redis


PRICE_PER_1K_INPUT_TOKENS = 0.00015
PRICE_PER_1K_OUTPUT_TOKENS = 0.0006


def estimate_cost(input_tokens: int, output_tokens: int) -> float:
    return (
        (input_tokens / 1000) * PRICE_PER_1K_INPUT_TOKENS
        + (output_tokens / 1000) * PRICE_PER_1K_OUTPUT_TOKENS
    )


def check_budget(user_id: str, estimated_cost: float) -> None:
    """Reserve monthly budget for a user, raising 402 if it is exhausted."""
    month_key = datetime.now(timezone.utc).strftime("%Y-%m")
    key = f"budget:{user_id}:{month_key}"
    r = get_redis()

    try:
        current = float(r.get(key) or 0)
        if current + estimated_cost > settings.monthly_budget_usd:
            raise HTTPException(
                status_code=402,
                detail={
                    "error": "Monthly budget exceeded",
                    "used_usd": round(current, 6),
                    "estimated_usd": round(estimated_cost, 6),
                    "budget_usd": settings.monthly_budget_usd,
                    "resets": "first day of next UTC month",
                },
            )
        r.incrbyfloat(key, estimated_cost)
        r.expire(key, 32 * 24 * 3600)
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="Budget guard unavailable") from exc


def get_budget_usage(user_id: str) -> dict:
    month_key = datetime.now(timezone.utc).strftime("%Y-%m")
    used = float(get_redis().get(f"budget:{user_id}:{month_key}") or 0)
    return {
        "user_id": user_id,
        "month": month_key,
        "used_usd": round(used, 6),
        "budget_usd": settings.monthly_budget_usd,
        "remaining_usd": round(max(0, settings.monthly_budget_usd - used), 6),
    }
