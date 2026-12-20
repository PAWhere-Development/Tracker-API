# PAWhere API V3

FastAPI facade exposing **131 Traccar 6.17-compatible operations** under PAWhere `/api` routes, plus the existing PAWhere V2 compatibility endpoints.

## Features

- Device, group, geofence, user, permission, notification, command, report, maintenance, calendar, point, order, audit, and streaming routes
- PAWhere `X-API-Key` authentication and administrator checks
- Private upstream Traccar connection through environment variables
- Streaming responses for exports, uploads, and video routes
- Server reboot disabled by default
- Existing V2 routes retained
- Complete PAWhere `pw_` counterparts for all 50 Traccar `tc_` tables, plus synchronization state
- Five customized core tables synchronized every 10 seconds and 45 exact-structure mirrors every 5 minutes
- Optional PAWhere-backed reads with Traccar-compatible response IDs
- Credential exclusion and private/server-key redaction
- Automated OpenAPI coverage, mirror-safety, and safe live integration tests

> This is the initial single-admin testing version. Add PAWhere JWT users and per-user resource authorization before exposing it to real app users.

## Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# Linux/WSL: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # then edit the values
```

Required environment values:

```dotenv
TRACCAR_URL=http://localhost:8082
TRACCAR_USER=YOUR_TRACCAR_ADMIN_EMAIL
TRACCAR_PASSWORD=YOUR_TRACCAR_ADMIN_PASSWORD
PAWHERE_API_KEYS=YOUR_LONG_RANDOM_PAWHERE_KEY
PAWHERE_ADMIN_API_KEYS=YOUR_LONG_RANDOM_PAWHERE_KEY
PAWHERE_PUBLIC_URL=http://localhost:8000
ENABLE_SERVER_REBOOT=false
PAWHERE_DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/neondb?sslmode=require
PAWHERE_READ_SOURCE=pawhere
PAWHERE_SYNC_INTERVAL_SECONDS=10
PAWHERE_FULL_SYNC_INTERVAL_SECONDS=300
PAWHERE_SYNC_BATCH_SIZE=1000
```

Do not commit `.env` or use the local demonstration key in production.

## Run

Create the PAWhere tables and perform the initial synchronization:

```bash
python -m app.pw_sync --once
```

Keep the continuous sync worker running in a separate terminal:

```bash
python -m app.pw_sync
```

Start the API:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

On Windows, use the explicit startup command in `PAWhere-Start-Guide.md` so the API loads `.env` correctly.

- PAWhere docs: http://localhost:8000/docs
- OpenAPI JSON: http://localhost:8000/openapi.json
- Health: http://localhost:8000/api/health

## Example requests

List devices:

```bash
curl -H "X-API-Key: pawhere-local-admin-key" http://localhost:8000/api/devices
```

Create a device:

```bash
curl -X POST http://localhost:8000/api/devices \
  -H "X-API-Key: pawhere-local-admin-key" \
  -H "Content-Type: application/json" \
  -d '{"name":"My GPS","uniqueId":"123456789012345"}'
```

Create a geofence:

```bash
curl -X POST http://localhost:8000/api/geofences \
  -H "X-API-Key: pawhere-local-admin-key" \
  -H "Content-Type: application/json" \
  -d '{"name":"Office","description":"Office zone","area":"CIRCLE (104.9282 11.5564, 500)","calendarId":0,"attributes":{}}'
```

Link geofence ID `7` to device ID `42`:

```bash
curl -X POST http://localhost:8000/api/permissions \
  -H "X-API-Key: pawhere-local-admin-key" \
  -H "Content-Type: application/json" \
  -d '{"deviceId":42,"geofenceId":7}'
```

## Tests

Offline route/authentication tests:

```bash
pytest -q
```

Safe live integration test (requires the API and Traccar to be running). For immediate CRUD verification, temporarily set `PAWHERE_READ_SOURCE=traccar`; PAWhere-backed reads are eventually consistent through the sync worker:

```bash
python tests/integration_test.py
```

The integration test creates uniquely named resources and cleans them up. It does not test destructive actions, hardware command delivery, external notifications, OpenID, password changes, or video streaming.

Reports are written to:

- `tests/test-results/integration-report.md`
- `tests/test-results/integration-report.json`
