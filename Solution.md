# Day 12 Lab - Solution

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found

Trong `01-localhost-vs-production/develop/app.py`, các vấn đề chính là:

1. Hardcoded secrets: `OPENAI_API_KEY` và `DATABASE_URL` nằm trực tiếp trong source code.
2. Secret bị log ra console trong endpoint `/ask`.
3. Config bị hardcode, ví dụ `DEBUG = True`, `MAX_TOKENS = 500`.
4. Không có health check endpoint để cloud platform kiểm tra app còn sống hay không.
5. Port và host bị cố định: `localhost:8000`, không đọc từ biến môi trường `PORT`.
6. `reload=True` bật trong runtime, phù hợp dev nhưng không phù hợp production.
7. Dùng `print()` thay vì structured logging.
8. Không có readiness endpoint để báo app đã sẵn sàng nhận traffic.
9. Không có graceful shutdown rõ ràng.

### Exercise 1.3: Comparison table

| Feature | Basic | Advanced | Tại sao quan trọng? |
|---|---|---|---|
| Config | Hardcode trong code | Đọc từ environment variables | Dễ deploy nhiều môi trường khác nhau mà không sửa code |
| Secrets | API key/database URL nằm trong source | Đọc từ `.env` hoặc cloud secrets | Tránh lộ secrets khi push GitHub |
| Port | Cố định `8000` | Đọc từ `PORT` | Railway/Render/Cloud Run inject port qua env |
| Host | `localhost` | `0.0.0.0` | Container cần bind ra mọi interface để nhận traffic |
| Health check | Không có | `GET /health` | Platform biết khi nào restart service |
| Readiness | Không có | `GET /ready` | Load balancer biết khi nào route traffic |
| Logging | `print()` | JSON structured logging | Dễ search, monitor, debug trên cloud |
| Shutdown | Tắt đột ngột | Lifespan + SIGTERM handler | Hoàn thành request đang chạy trước khi tắt |
| Debug mode | Luôn bật reload | Chỉ bật khi `DEBUG=true` | Production ổn định và ít rủi ro hơn |

### Checkpoint 1

- Hardcoded secrets nguy hiểm vì có thể bị leak qua GitHub, logs hoặc image layers.
- Environment variables giúp tách config khỏi code theo 12-Factor App.
- Health check giúp platform tự restart container lỗi.
- Graceful shutdown giúp service không cắt ngang request đang xử lý.

## Part 2: Docker Containerization

### Exercise 2.1: Dockerfile questions

1. Base image của Dockerfile basic là `python:3.11`.
2. Working directory là `/app`.
3. `COPY requirements.txt` trước `COPY app.py` để tận dụng Docker layer cache. Khi code đổi nhưng dependencies không đổi, Docker không cần cài lại packages.
4. `CMD` là command mặc định có thể override khi `docker run`; `ENTRYPOINT` định nghĩa executable chính, thường khó override hơn và phù hợp khi image luôn chạy một command cố định.

### Exercise 2.2: Build and run observation

Lệnh build basic:

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker run -p 8000:8000 my-agent:develop
```

Image basic dùng `python:3.11` full image nên thường lớn hơn production image.

### Exercise 2.3: Multi-stage build

Trong `02-docker/production/Dockerfile`:

- Stage 1 `builder`: cài build dependencies và Python packages.
- Stage 2 `runtime`: dùng `python:3.11-slim`, copy packages đã cài và source code cần chạy.
- Image nhỏ hơn vì runtime không giữ compiler/build tools/cache không cần thiết.
- Production image cũng chạy non-root user và có `HEALTHCHECK`.

### Exercise 2.4: Docker Compose stack

`docker-compose.yml` production chạy một stack gồm:

- `agent`: FastAPI AI agent.
- `redis` hoặc service cache nếu được cấu hình.
- `nginx`: reverse proxy/load balancer phía trước agent.

Flow:

```text
Client -> Nginx -> Agent service -> Redis/cache
```

Health check:

```bash
curl http://localhost/health
```

Agent endpoint:

```bash
curl http://localhost/ask \
  -X POST \
  -H "Content-Type: application/json" \
  -d '{"question": "Explain microservices"}'
```

### Checkpoint 2

- Dockerfile đóng gói runtime nhất quán.
- Multi-stage build giảm image size và giảm attack surface.
- Docker Compose giúp chạy multi-service stack bằng một lệnh.
- Debug container bằng `docker logs`, `docker exec`, `docker compose ps`.

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment

Railway deployment flow:

```bash
npm i -g @railway/cli
railway login
railway init
railway variables set PORT=8000
railway variables set AGENT_API_KEY=<secret>
railway up
railway domain
```

Public URL: `TBD - requires Railway account/login and active deployment`.

### Exercise 3.2: Render deployment

Render deployment flow:

1. Push code lên GitHub.
2. Render Dashboard -> New -> Blueprint.
3. Connect GitHub repo.
4. Render đọc `render.yaml`.
5. Set/generate environment variables.
6. Deploy service.

So sánh `render.yaml` và `railway.toml`:

| Item | Railway | Render |
|---|---|---|
| Config file | `railway.toml` | `render.yaml` |
| Style | App deploy config | Infrastructure as Code/Blueprint |
| Service definitions | Chủ yếu build/deploy behavior | Khai báo web service, Redis, env vars |
| Secrets | Set qua CLI/dashboard | `sync: false` hoặc `generateValue` |
| Health check | `healthcheckPath` | `healthCheckPath` |

Public URL: `TBD - requires Render account/login and active deployment`.

### Exercise 3.3: GCP Cloud Run

`cloudbuild.yaml` mô tả CI/CD pipeline build container image và deploy lên Cloud Run.
`service.yaml` mô tả Cloud Run service: image, env vars, scaling, port, resource limits.

Cloud Run phù hợp production hơn vì scale-to-zero, IAM, logs/metrics tốt, nhưng cần GCP billing account.

### Checkpoint 3

- Code đã được push lên GitHub.
- Cloud deployment cần tài khoản Railway/Render/GCP và có thể phát sinh phí.
- Public URL sẽ được cập nhật trong `DEPLOYMENT.md` sau khi deploy thật.

## Part 4: API Security

### Exercise 4.1: API key authentication

Trong `04-api-gateway/develop/app.py`, API key được check từ header `X-API-Key`.

- Nếu thiếu/sai key: API trả `401 Unauthorized`.
- Nếu đúng key: request được xử lý.
- Rotate key bằng cách đổi `AGENT_API_KEY` trong environment variables, restart/redeploy service, rồi phát key mới cho client.

Test:

```bash
curl http://localhost:8000/ask \
  -X POST \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
# Expected: 401

curl http://localhost:8000/ask \
  -X POST \
  -H "X-API-Key: secret-key-123" \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
# Expected: 200
```

### Exercise 4.2: JWT authentication

JWT flow trong `04-api-gateway/production/auth.py`:

1. User gửi username/password đến token endpoint.
2. Server validate credential.
3. Server tạo signed JWT có `sub`, `role`, `exp`.
4. Client gửi `Authorization: Bearer <token>`.
5. Server verify signature và expiration trước khi cho gọi API.

Ưu điểm JWT: token có expiration, chứa claims, phù hợp user-based auth hơn shared API key.

### Exercise 4.3: Rate limiting

`04-api-gateway/production/rate_limiter.py` dùng Sliding Window với `deque` timestamps.

- User thường: `10 requests / 60 seconds`.
- Admin: `100 requests / 60 seconds`.
- Khi vượt limit: API trả `429 Too Many Requests`.
- Admin bypass/limit cao hơn bằng cách dùng limiter riêng `rate_limiter_admin`.

### Exercise 4.4: Cost guard

Trong final project, cost guard đã được productionize bằng Redis trong `06-lab-complete/app/cost_guard.py`.

Logic:

- Mỗi user có budget `$10/month`.
- Redis key: `budget:{user_id}:{YYYY-MM}`.
- Trước/sau LLM call, estimate token cost và cộng vào Redis bằng `incrbyfloat`.
- Nếu vượt budget, raise `402 Payment Required`.
- Key có TTL 32 ngày để tự reset theo tháng.

## Part 5: Scaling & Reliability

### Exercise 5.1: Health checks

Health endpoint:

```python
@app.get("/health")
def health():
    return {"status": "ok"}
```

Trong project hoàn chỉnh, `/health` trả thêm version, environment, uptime, request count và timestamp.

Readiness endpoint:

```python
@app.get("/ready")
def ready():
    # Check Redis connection
    # Return 200 nếu ready, 503 nếu dependency fail
```

Trong final project, `/ready` kiểm tra Redis bằng `redis_ping()`.

### Exercise 5.2: Graceful shutdown

Graceful shutdown được xử lý bằng FastAPI lifespan và SIGTERM handler:

- Khi startup: set `_is_ready = True`.
- Khi shutdown: set `_is_ready = False` để load balancer ngừng gửi traffic mới.
- Chờ `_in_flight_requests` về 0 hoặc timeout 30 giây.
- Log structured event `shutdown_complete`.

### Exercise 5.3: Stateless design

Anti-pattern:

```python
conversation_history = {}
```

Vấn đề: khi scale 3 instances, mỗi instance có memory riêng.

Final project dùng Redis:

- Session key: `session:{user_id}:{session_id}`.
- History lưu JSON trong Redis với TTL.
- Bất kỳ agent instance nào cũng đọc/ghi được cùng session.

### Exercise 5.4: Load balancing

Final project dùng Nginx trong `06-lab-complete/nginx.conf`.

Architecture:

```text
Client -> Nginx :80 -> agent:8000 x 3 -> Redis
```

Run:

```bash
cd 06-lab-complete
docker compose up --scale agent=3
```

### Exercise 5.5: Test stateless

Runtime test đã chạy local qua Docker Compose:

- `/health`: `200 OK`
- `/ready`: `200 OK`
- `/ask` không API key: `401`
- `/ask` có API key: `200`
- `/sessions/{session_id}/history`: `200`
- Rate limit: request vượt quota trả `429`

Kết quả rate limit thực tế:

```text
[200, 200, 200, 200, 200, 200, 200, 200, 200, 429, 429]
```

## Final Project Notes

Project trong `06-lab-complete` đã được productionize với:

- Multi-stage Dockerfile.
- API key authentication.
- Redis-backed rate limiting.
- Redis-backed monthly cost guard.
- Redis-backed conversation history.
- Health/readiness endpoints.
- Graceful shutdown.
- Nginx load balancer.
- Render/Railway config files.
- No committed `.env`.

Validation:

```bash
python3 -m py_compile 06-lab-complete/app/*.py
python3 06-lab-complete/check_production_ready.py
```

Result:

```text
20/20 checks passed (100%)
```
