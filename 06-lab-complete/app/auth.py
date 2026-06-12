"""API key authentication for the production agent."""
import re

from fastapi import Header, HTTPException

from app.config import settings


_USER_ID_RE = re.compile(r"[^a-zA-Z0-9_.:-]+")


def _clean_user_id(user_id: str) -> str:
    user_id = _USER_ID_RE.sub("-", user_id.strip())[:80]
    return user_id or "default-user"


def verify_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    x_user_id: str | None = Header(default=None, alias="X-User-ID"),
) -> str:
    """Verify the shared API key and return the logical user id."""
    if not x_api_key or x_api_key != settings.agent_api_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key. Include header: X-API-Key: <key>",
        )
    return _clean_user_id(x_user_id or "default-user")
