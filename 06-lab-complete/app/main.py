"""
Production AI Agent — Kết hợp tất cả Day 12 concepts

Checklist:
  ✅ Config từ environment (12-factor)
  ✅ Structured JSON logging
  ✅ API Key authentication
  ✅ Rate limiting
  ✅ Cost guard
  ✅ Input validation (Pydantic)
  ✅ Health check + Readiness probe
  ✅ Graceful shutdown
  ✅ Security headers
  ✅ CORS
  ✅ Error handling
"""
import os
import time
import signal
import logging
import json
import uuid
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Depends, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn

from app.config import settings
from app.auth import verify_api_key
from app.cost_guard import check_budget, estimate_cost, get_budget_usage
from app.rate_limiter import check_rate_limit
from app.redis_store import get_redis, redis_ping

# Mock LLM (thay bằng OpenAI/Anthropic khi có API key)
from app.mock_llm import ask as llm_ask

# ─────────────────────────────────────────────────────────
# Logging — JSON structured
# ─────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format='{"ts":"%(asctime)s","lvl":"%(levelname)s","msg":"%(message)s"}',
)
logger = logging.getLogger(__name__)

START_TIME = time.time()
_is_ready = False
_in_flight_requests = 0
_request_count = 0
_error_count = 0

INSTANCE_ID = os.getenv("INSTANCE_ID", f"agent-{uuid.uuid4().hex[:8]}")

# ─────────────────────────────────────────────────────────
# Lifespan
# ─────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    global _is_ready
    logger.info(json.dumps({
        "event": "startup",
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }))
    if not redis_ping():
        logger.warning(json.dumps({"event": "redis_unavailable_on_startup"}))
    time.sleep(0.1)  # simulate init
    _is_ready = True
    logger.info(json.dumps({"event": "ready"}))

    yield

    _is_ready = False
    logger.info(json.dumps({"event": "shutdown", "in_flight": _in_flight_requests}))

    timeout = 30
    deadline = time.time() + timeout
    while _in_flight_requests > 0 and time.time() < deadline:
        logger.info(json.dumps({"event": "waiting_for_requests", "in_flight": _in_flight_requests}))
        time.sleep(1)

    logger.info(json.dumps({"event": "shutdown_complete"}))

# ─────────────────────────────────────────────────────────
# App
# ─────────────────────────────────────────────────────────
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs" if settings.environment != "production" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key"],
)

@app.middleware("http")
async def request_middleware(request: Request, call_next):
    global _request_count, _error_count, _in_flight_requests
    start = time.time()
    _request_count += 1
    _in_flight_requests += 1
    try:
        response: Response = await call_next(request)
        # Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        if "server" in response.headers:
            del response.headers["server"]
        duration = round((time.time() - start) * 1000, 1)
        logger.info(json.dumps({
            "event": "request",
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "ms": duration,
        }))
        return response
    except Exception as e:
        _error_count += 1
        raise
    finally:
        _in_flight_requests -= 1

# ─────────────────────────────────────────────────────────
# Models
# ─────────────────────────────────────────────────────────
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000,
                          description="Your question for the agent")
    session_id: str | None = Field(
        default=None,
        max_length=120,
        description="Optional conversation session id. Omit to create a new session.",
    )

class AskResponse(BaseModel):
    session_id: str
    question: str
    answer: str
    model: str
    history_messages: int
    served_by: str
    timestamp: str


def _session_key(user_id: str, session_id: str) -> str:
    return f"session:{user_id}:{session_id}"


def _load_history(user_id: str, session_id: str) -> list[dict]:
    raw = get_redis().get(_session_key(user_id, session_id))
    return json.loads(raw) if raw else []


def _save_history(user_id: str, session_id: str, history: list[dict]) -> None:
    history = history[-settings.max_history_messages:]
    get_redis().setex(
        _session_key(user_id, session_id),
        settings.session_ttl_seconds,
        json.dumps(history),
    )

# ─────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────

@app.get("/", tags=["Info"])
def root():
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "endpoints": {
            "ask": "POST /ask (requires X-API-Key)",
            "health": "GET /health",
            "ready": "GET /ready",
        },
    }


@app.post("/ask", response_model=AskResponse, tags=["Agent"])
async def ask_agent(
    body: AskRequest,
    request: Request,
    user_id: str = Depends(check_rate_limit),
):
    """
    Send a question to the AI agent.

    **Authentication:** Include header `X-API-Key: <your-key>`
    """
    if not _is_ready:
        raise HTTPException(503, "Agent not ready")

    session_id = body.session_id or str(uuid.uuid4())
    history = _load_history(user_id, session_id)

    # Reserve a conservative input budget before calling the LLM.
    input_tokens = len(body.question.split()) * 2
    check_budget(user_id, estimate_cost(input_tokens, 0))

    logger.info(json.dumps({
        "event": "agent_call",
        "user_id": user_id,
        "session_id": session_id,
        "q_len": len(body.question),
        "client": str(request.client.host) if request.client else "unknown",
    }))

    answer = llm_ask(body.question)

    output_tokens = len(answer.split()) * 2
    check_budget(user_id, estimate_cost(0, output_tokens))

    now = datetime.now(timezone.utc).isoformat()
    history.extend([
        {"role": "user", "content": body.question, "timestamp": now},
        {"role": "assistant", "content": answer, "timestamp": now},
    ])
    _save_history(user_id, session_id, history)

    return AskResponse(
        session_id=session_id,
        question=body.question,
        answer=answer,
        model=settings.llm_model,
        history_messages=len(history[-settings.max_history_messages:]),
        served_by=INSTANCE_ID,
        timestamp=now,
    )


@app.get("/health", tags=["Operations"])
def health():
    """Liveness probe. Platform restarts container if this fails."""
    status = "ok"
    checks = {"llm": "mock" if not settings.openai_api_key else "openai"}
    return {
        "status": status,
        "version": settings.app_version,
        "environment": settings.environment,
        "instance_id": INSTANCE_ID,
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "total_requests": _request_count,
        "checks": checks,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/ready", tags=["Operations"])
def ready():
    """Readiness probe. Load balancer stops routing here if not ready."""
    if not _is_ready:
        raise HTTPException(503, "Not ready")
    if not redis_ping():
        raise HTTPException(503, "Redis not ready")
    return {"ready": True, "redis": "ok", "in_flight_requests": _in_flight_requests}


@app.get("/sessions/{session_id}/history", tags=["Agent"])
def get_history(
    session_id: str,
    user_id: str = Depends(verify_api_key),
):
    """Return Redis-backed conversation history for this user/session."""
    history = _load_history(user_id, session_id)
    if not history:
        raise HTTPException(404, "Session not found or expired")
    return {"session_id": session_id, "messages": history, "count": len(history)}


@app.delete("/sessions/{session_id}", tags=["Agent"])
def delete_history(
    session_id: str,
    user_id: str = Depends(verify_api_key),
):
    get_redis().delete(_session_key(user_id, session_id))
    return {"deleted": session_id}


@app.get("/metrics", tags=["Operations"])
def metrics(_key: str = Depends(verify_api_key)):
    """Basic metrics (protected)."""
    return {
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "total_requests": _request_count,
        "error_count": _error_count,
        "budget": get_budget_usage(_key),
    }


# ─────────────────────────────────────────────────────────
# Graceful Shutdown
# ─────────────────────────────────────────────────────────
def _handle_signal(signum, _frame):
    logger.info(json.dumps({"event": "signal", "signum": signum}))

signal.signal(signal.SIGTERM, _handle_signal)


if __name__ == "__main__":
    logger.info(f"Starting {settings.app_name} on {settings.host}:{settings.port}")
    logger.info(f"API Key: {settings.agent_api_key[:4]}****")
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        timeout_graceful_shutdown=30,
    )
