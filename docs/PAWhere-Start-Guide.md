# PAWhere Startup Guide

Start the complete local system in this order:

**Docker Desktop → Traccar → PAWhere sync worker → PAWhere API → Neon test dashboard**

## 1. Start Docker Desktop

Open **Docker Desktop** on Windows and wait until it is ready.

## 2. Start Traccar and Neon

Open **Windows PowerShell**:

```powershell
wsl -d Ubuntu-24.04 -- docker compose -f /home/ponareaysr/pawhere/docker-compose.yml up -d
wsl -d Ubuntu-24.04 -- docker ps --filter name=traccar
```

You should see `traccar` with status `Up`.

Traccar reads its Neon configuration from:

```text
/home/ponareaysr/pawhere/traccar.xml
```

Open Traccar at **http://localhost:8082**.

## 3. Start the PAWhere Sync Worker

The worker reads all Traccar `tc_` tables and maintains your complete PAWhere `pw_` copy:

- 5 customized core tables synchronize every **10 seconds**.
- 45 exact-structure mirror tables synchronize every **5 minutes**.
- All 50 Traccar tables have a corresponding PAWhere table.

Open a **new PowerShell window**:

```powershell
cd "E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3"
.\.venv\Scripts\python.exe -m app.pw_sync
```

**Keep this window open.** The first full backfill can take several minutes; unchanged tables are later skipped using fingerprints.

For an immediate one-time core and full-mirror refresh:

```powershell
.\.venv\Scripts\python.exe -m app.pw_sync --once
```

## 4. Start PAWhere API

Open another **new PowerShell window**:

```powershell
& "E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3\.venv\Scripts\python.exe" -m uvicorn --app-dir "E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3" --env-file "E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3\.env" app.main:app --host 0.0.0.0 --port 8000
```

**Keep this window open.** The `--env-file` option loads database credentials, API keys, and `PAWHERE_READ_SOURCE=pawhere`.

Open Swagger at **http://localhost:8000/docs**:

- **V2 of PAWhere API** — original partner endpoints, unchanged
- **V3 of PAWhere API** — full `/api/...` tracking endpoints

## 5. Start the Neon Test Dashboard

Open another **new PowerShell window**:

```powershell
wsl -d Ubuntu-24.04 -- node /home/ponareaysr/db-test-app/server.js
```

**Keep this window open**, then visit **http://localhost:3000**.

Do not open the dashboard using `file:///E:/PonareayFolder/PAWhere/db-test-app/index.html`. The page needs its Node server to load `/api/status` and `/api/traccar`.

## 6. Verify Everything

Run these checks in another PowerShell window:

```powershell
curl.exe http://localhost:8000/api/health
curl.exe http://localhost:3000/api/status
curl.exe -H "X-API-Key: YOUR_API_KEY" http://localhost:8000/api/devices
```

Expected results:

- Health returns `"status":"ok"`.
- Health returns `"trackingEngine":"reachable"`.
- Health returns `"paWhereDatabase":"connected"` and `"readSource":"pawhere"`.
- Dashboard status returns `"connected":true` under `db`.
- The devices request returns HTTP `200` with your devices and PAWhere internal IDs.

To verify complete table coverage in Neon SQL Editor:

```sql
SELECT
    (SELECT COUNT(*) FROM pg_tables
     WHERE schemaname = 'public' AND tablename LIKE 'tc\_%') AS traccar_tables,
    (SELECT COUNT(*) FROM pg_tables
     WHERE schemaname = 'public' AND tablename LIKE 'pw\_%'
       AND tablename <> 'pw_sync_state') AS pawhere_counterparts;
```

Both counts should be **50**. `pw_sync_state` is the additional synchronization-health table.

## First-Time Installation Only

If this is a new machine or the virtual environment is not ready:

```powershell
cd "E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.pw_sync --migrate-only
.\.venv\Scripts\python.exe -m app.pw_sync --once
```

Then follow the normal startup steps above. Do not run `--migrate-only` every day; the continuous worker also checks the schema at startup.

## Main URLs

| Service | URL |
|---|---|
| PAWhere Swagger | http://localhost:8000/docs |
| PAWhere health | http://localhost:8000/api/health |
| Neon test dashboard | http://localhost:3000 |
| Private Traccar interface | http://localhost:8082 |

## Stop the System

1. Press `Ctrl+C` in the PAWhere API window.
2. Press `Ctrl+C` in the sync worker window.
3. Press `Ctrl+C` in the dashboard window.
4. Optionally stop Traccar:

```powershell
wsl -d Ubuntu-24.04 -- docker compose -f /home/ponareaysr/pawhere/docker-compose.yml stop
```

To restart, follow Steps 2–5 again.

## Quick Troubleshooting

- **Dashboard stays on “Loading…”:** Start the Node server and use `http://localhost:3000`, not `file:///`.
- **API returns `401`:** Check `X-API-Key` and the keys in `.env`.
- **API returns `503` with Traccar unavailable:** Start Docker Desktop and Traccar.
- **API returns `503` with PAWhere database unavailable:** Check `PAWHERE_DATABASE_URL` and Neon.
- **A new device/geofence is not immediately visible:** Wait for the 10-second core sync, then retry.
- **A new group/permission/other mirrored record is not immediately visible:** Wait up to five minutes or run `python -m app.pw_sync --once`.
- **PAWhere tables are empty:** Run `python -m app.pw_sync --once` from the API project and inspect the output.
- **Only some `pw_` tables exist:** Run `--migrate-only`; the worker creates counterparts for all current `tc_` tables automatically.
- **“Address already in use”:** That service is probably already running; do not start a second copy.
- **Positions are `0`:** The database is connected, but no GPS position has been reported yet.
- **Docker command is unavailable:** Wait for Docker Desktop to finish starting.

See **PAWhere-Database-Architecture.md** for table mapping, security, verification SQL, and rollback instructions.
