# Deployment Information

## Public URL

TBD - the project is ready to deploy, but a public URL requires logging in to Railway, Render, or another cloud platform. These platforms may require trial credits, billing, or a paid Redis service.

## Platform

Recommended options:

- Render Blueprint using `06-lab-complete/render.yaml`
- Railway using `06-lab-complete/railway.toml`

## Repository

https://github.com/Datghb/day12_ha-tang-cloud_va_deployment

## Local Production Test

Run locally:

```bash
cd 06-lab-complete
docker compose up --scale agent=3
```

### Health Check

```bash
curl http://localhost/health
```

Expected: `200 OK` with `"status": "ok"`.

### Readiness Check

```bash
curl http://localhost/ready
```

Expected: `200 OK` with `"ready": true`.

### Authentication Required

```bash
curl -X POST http://localhost/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
```

Expected: `401 Unauthorized`.

### API Test With Authentication

```bash
curl -X POST http://localhost/ask \
  -H "X-API-Key: dev-key-change-me-in-production" \
  -H "X-User-ID: student1" \
  -H "Content-Type: application/json" \
  -d '{"question": "What is Docker?"}'
```

Expected: `200 OK` with `session_id`, `answer`, and `served_by`.

### History Test

```bash
curl http://localhost/sessions/<session_id>/history \
  -H "X-API-Key: dev-key-change-me-in-production" \
  -H "X-User-ID: student1"
```

Expected: `200 OK` with Redis-backed conversation messages.

### Rate Limit Test

```bash
for i in $(seq 1 15); do
  curl -s -X POST http://localhost/ask \
    -H "X-API-Key: dev-key-change-me-in-production" \
    -H "X-User-ID: student-rate-test" \
    -H "Content-Type: application/json" \
    -d "{\"question\":\"test $i\"}"
  echo
done
```

Expected: requests eventually return `429 Too Many Requests`.

## Environment Variables

- `PORT`
- `REDIS_URL`
- `AGENT_API_KEY`
- `RATE_LIMIT_PER_MINUTE`
- `MONTHLY_BUDGET_USD`
- `SESSION_TTL_SECONDS`
- `MAX_HISTORY_MESSAGES`
- `ENVIRONMENT`
- `APP_NAME`
- `APP_VERSION`

## Deployment Notes

To complete the public deployment requirement:

1. Create/login to a Render or Railway account.
2. Connect this GitHub repository.
3. Deploy the `06-lab-complete` service.
4. Add the public URL to this file.
5. Re-run the health/auth/rate-limit tests against the public URL.
