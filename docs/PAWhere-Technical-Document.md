# PAWhere Technical Document

**Project:** PAWhere GPS Tracking Platform

**Version:** 1.0

**Date:** 2026-11-27

**Scope:** Traccar server, Docker, Neon PostgreSQL, PAWhere API V3, test dashboard, verification, and troubleshooting



***

## Table of Contents



1. [System Overview](#1-system-overview)

2. [Technology Stack](#2-technology-stack)

3. [Project Locations](#3-project-locations)

4. [Prerequisites](#4-prerequisites)

5. [Neon PostgreSQL Setup](#5-neon-postgresql-setup)

6. [Traccar Server with Docker](#6-traccar-server-with-docker)

7. [Database Verification](#7-database-verification)

8. [PAWhere API V3](#8-pawhere-api-v3)

9. [API Coverage and Usage](#9-api-coverage-and-usage)

10. [Optional Database Test Dashboard](#10-optional-database-test-dashboard)

11. [Testing and Results](#11-testing-and-results)

12. [GPS Device Connection](#12-gps-device-connection)

13. [Security and Production Deployment](#13-security-and-production-deployment)

14. Troubleshooting

15. [Command Reference](#15-command-reference)

16. [Implementation Status and Next Steps](#16-implementation-status-and-next-steps)



***

## 1. System Overview

PAWhere uses Traccar as its private GPS tracking engine, Neon PostgreSQL as the cloud database, and a custom FastAPI application as the public PAWhere API.

### 1.1 Implemented Architecture



```mermaid
flowchart LR
    GPS[GPS Trackers] -->|TCP/UDP protocol ports| TRACCAR[Traccar Server in Docker]
    TRACCAR -->|SQL over SSL| NEON[(Neon PostgreSQL)]

    APP[PAWhere Web / Mobile App] -->|HTTPS + X-API-Key| API[PAWhere FastAPI V3]
    API -->|Private REST API| TRACCAR

    DASH[Optional DB Test Dashboard] -->|Read-only test queries| NEON
    API -->|Health request| TRACCAR
```

### 1.2 Responsibility of Each Component



| Component         | Responsibility                                                                                                               |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Traccar           | Receives GPS packets, decodes device protocols, manages devices, geofences, commands, reports, users, and permissions        |
| Neon PostgreSQL   | Stores Traccar tables and tracking data in the cloud                                                                         |
| PAWhere API V3    | Exposes PAWhere-branded endpoints, API-key authentication, administrator checks, upstream proxying, and compatibility routes |
| DB Test Dashboard | Independently proves that Traccar data can be read from Neon                                                                 |
| PAWhere App       | Uses PAWhere endpoints; it does not connect directly to Neon or require Traccar credentials                                  |

### 1.3 Add-Device Flow



```mermaid
sequenceDiagram
    actor User
    participant App as PAWhere App
    participant API as PAWhere API
    participant T as Private Traccar
    participant DB as Neon

    User->>App: Enter device name and uniqueId/IMEI
    App->>API: POST /api/devices with X-API-Key
    API->>API: Validate API key and request
    API->>T: Private POST /api/devices
    T->>DB: Insert into tc_devices
    T-->>API: Created device
    API-->>App: Device JSON response
```

Adding a device registers it on the server. The physical tracker must still be configured with the correct server address, protocol port, and SIM APN.



***

## 2. Technology Stack



| Layer                                      | Technology                                   |
| ------------------------------------------ | -------------------------------------------- |
| Host development environment               | Windows + WSL2 Ubuntu 24.04                  |
| Container platform                         | Docker Desktop / Docker Compose              |
| GPS server                                 | Traccar 6.17.0                               |
| Database                                   | Neon serverless PostgreSQL                   |
| Database connection                        | PostgreSQL JDBC with `sslmode=require`       |
| API language                               | Python 3.13                                  |
| API framework                              | FastAPI                                      |
| ASGI server                                | Uvicorn                                      |
| Upstream HTTP client                       | HTTPX asynchronous client                    |
| API authentication in current test version | `X-API-Key`                                  |
| Test tools                                 | Pytest and a custom live integration script  |
| Optional test dashboard                    | Node.js, Express, and PostgreSQL `pg` driver |

### 2.1 Current PAWhere-Owned Database Layer

The database now contains a `pw_` counterpart for every Traccar `tc_` table: 50 corresponding tables in total, plus `pw_sync_state`. Five core tables use PAWhere-designed structures and internal IDs; the other 45 preserve Traccar columns, primary keys, defaults, and indexes. The original `tc_` tables remain unchanged for Traccar.

The synchronization worker refreshes customized core data every 10 seconds and the full generic mirror every 5 minutes. It reads `tc_` tables only and writes `pw_` tables. Sensitive user credentials are not copied, and private/server keys are redacted. See **PAWhere-Database-Architecture.md** and **PAWhere-Start-Guide.md** for the complete mapping and operating procedure.

***

## 3. Project Locations

### 3.1 Traccar Docker Project in WSL



```
/home/ponareaysr/pawhere/
├── docker-compose.yml
├── docker-compose.yml.bak
└── traccar.xml
```

From Windows, this WSL directory can be accessed as:



```
\\wsl$\Ubuntu-24.04\home\ponareaysr\pawhere
```

### 3.2 PAWhere API V3 on Windows



```
E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3
```

Source package without credentials or virtual environment:



```
E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3-source.zip
```

### 3.3 Existing V2 API



```
E:\PonareayFolder\PAWhere\PAWhere-API-V2\pawhere-tracker-api
```

The V2 project was inspected for compatibility. Its paid-server credentials were not copied into the new V3 source package.

### 3.4 Design and Test Documents



```
E:\PonareayFolder\PAWhere\PAWhere-API-V3-Design.md
E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3\README.md
E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3\tests\test-results\integration-report.md
```



***

## 4. Prerequisites

### 4.1 Required Software



* Docker Desktop with WSL2 backend

* WSL2 with Ubuntu 24.04

* Python 3.13 or a compatible Python 3 version

* A Neon account

* Git, optional for source management

* PostgreSQL client, optional but recommended for database verification

### 4.2 Useful WSL/Ubuntu Packages

Run inside Ubuntu/WSL:



```
sudo apt update
sudo apt install -y postgresql-client python3 python3-venv python3-pip curl
```

### 4.3 Optional Native Ubuntu Docker Installation

This is **not required** when Docker Desktop already supplies Docker to WSL. For a standalone Ubuntu server:



```
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER
newgrp docker
docker --version
docker compose version
```

### 4.4 Optional Neon CLI and Node.js in WSL

The Neon CLI is not required by Traccar or the PAWhere API. If needed:



```
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt install -y nodejs
node -v
npm -v
npm install -g neon@latest
neon login
```



***

## 5. Neon PostgreSQL Setup

### 5.1 Create the Project



1. Sign in to the Neon console.

2. Create a new project and select a region.

3. Use the default database and owner, or create dedicated ones.

4. Open **Connect / Connection Details**.

5. Copy the PostgreSQL connection string.

Example format:



```
postgresql://neondb_owner:<NEON_PASSWORD>@ep-xxxxxxxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require
```

### 5.2 Extract Connection Values



| Setting  | Example placeholder                        |
| -------- | ------------------------------------------ |
| Host     | `ep-xxxxxxxx.ap-southeast-1.aws.neon.tech` |
| Port     | `5432`                                     |
| Database | `neondb`                                   |
| User     | `neondb_owner`                             |
| Password | `<NEON_PASSWORD>`                          |
| SSL      | `require`                                  |

**Password parsing warning:** the password is only the part between `user:` and `@`. Do not accidentally include the beginning of the hostname, such as `@ep`, in the password.

### 5.3 Direct Endpoint vs Pooler

Use the **direct endpoint** for Traccar, without `-pooler`, especially during the initial Liquibase migration. Traccar uses a long-lived connection pool and performs many schema operations on first startup.

### 5.4 Test Neon from Ubuntu/WSL



```
PGPASSWORD='<NEON_PASSWORD>' psql \
  'host=<NEON_HOST> port=5432 dbname=neondb user=neondb_owner sslmode=require' \
  -c '\dt'
```

Use a backslash for the psql table command: `\dt`, not `/dt`.

Before Traccar connects, the database may contain only Neon's sample table. After Traccar connects, it should contain approximately 50 tables, including `tc_devices`, `tc_positions`, and `tc_users`.

### 5.5 Security Rule

Never put the Neon password in Flutter, browser JavaScript, public source code, or a mobile application package. Only server-side services should hold database credentials.



***

## 6. Traccar Server with Docker

### 6.1 Create the Server Directory

Inside WSL/Ubuntu:



```
mkdir -p ~/pawhere
cd ~/pawhere
```

### 6.2 Create `traccar.xml`



```
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE properties SYSTEM 'http://java.sun.com/dtd/properties.dtd'>
<properties>
    <entry key='database.driver'>org.postgresql.Driver</entry>
    <entry key='database.url'>jdbc:postgresql://<NEON_HOST>:5432/neondb?sslmode=require</entry>
    <entry key='database.user'>neondb_owner</entry>
    <entry key='database.password'><NEON_PASSWORD></entry>
</properties>
```

When writing the real file, replace `<NEON_HOST>` and `<NEON_PASSWORD>` directly with the real values; do not retain XML angle brackets.

The Traccar image already includes the PostgreSQL JDBC driver.

### 6.3 Create `docker-compose.yml`



```
services:
  traccar:
    image: traccar/traccar:latest
    container_name: traccar
    restart: unless-stopped
    volumes:
      - ./traccar.xml:/opt/traccar/conf/traccar.xml:ro
    ports:
      - "8082:8082"
      - "5000-5150:5000-5150/udp"
      - "5000-5150:5000-5150/tcp"
```

For production, publish only the web/API interface privately and open only the GPS protocol ports actually required by your trackers.

### 6.4 Why the XML File Is Mounted

Plain variables such as `DB_TYPE`, `DB_HOST`, and `DB_NAME` were ignored by the Traccar image used in this project. Traccar environment-based configuration requires `CONFIG_USE_ENVIRONMENT_VARIABLES=true` and Traccar-style names such as `DATABASE_URL`.

Mounting `traccar.xml` is direct, explicit, and avoids this naming problem.

### 6.5 Start Traccar



```
cd ~/pawhere
docker compose up -d
docker ps
docker logs -f traccar
```

Expected first-start messages include:



```
Running Changeset: ...
Liquibase: Update has been successful. Rows affected: 1
```

Neon serverless round-trips make the first migration slower than a local database. Wait for the migration to finish. Press `Ctrl+C` to stop following logs; this does not stop the container.

### 6.6 Verify the Active Configuration



```
docker exec traccar cat /opt/traccar/conf/traccar.xml
docker logs --tail 100 traccar
```

The active configuration must show `org.postgresql.Driver` and the Neon JDBC URL, not `org.h2.Driver`.

### 6.7 Web Interface



```
http://localhost:8082
```

A new Traccar installation normally starts with an administrator account. Change default credentials immediately and use a separate service account for API automation where practical.



***

## 7. Database Verification

### 7.1 Check Tables in Neon



```
PGPASSWORD='<NEON_PASSWORD>' psql \
  'host=<NEON_HOST> port=5432 dbname=neondb user=neondb_owner sslmode=require' \
  -c '\dt'
```

Expected Traccar tables include:



```
tc_devices
tc_positions
tc_users
tc_events
tc_groups
tc_geofences
tc_notifications
tc_commands
databasechangelog
databasechangeloglock
```

### 7.2 Functional Write Test



1. Open Traccar at `http://localhost:8082`.

2. Add a test device.

3. Query Neon:



```
SELECT id, name, uniqueid FROM tc_devices ORDER BY id DESC;
```



1. Confirm that the new device appears.

2. Remove the test device when finished.

### 7.3 The H2 Fallback Problem

A misleading symptom was:



* Traccar logs said Liquibase succeeded.

* Neon still had no Traccar tables.

The reason was that Liquibase had migrated Traccar's local **H2** database, not Neon. The solution was to mount an explicit PostgreSQL `traccar.xml` and prevent the container from silently reusing the old H2 configuration/data.



***

## 8. PAWhere API V3

### 8.1 Purpose

PAWhere API V3 is a FastAPI facade over the private Traccar API. It exposes **131 registered operations**, retains the old V2 compatibility routes, and uses PAWhere authentication before forwarding requests.

The current implementation is a **single-admin API-key testing version**. JWT user registration and per-user device ownership are planned production requirements, not yet implemented.

### 8.2 Project Structure



```
pawhere-api-v3/
├── app/
│   ├── main.py              # FastAPI app, lifespan, health, route registration
│   ├── registry.py          # 131-operation registry
│   ├── proxy.py             # Private Traccar forwarding and streaming
│   ├── security.py          # API-key and administrator checks
│   ├── config.py            # Environment configuration
│   └── compatibility.py     # Existing PAWhere V2 routes
├── tests/
│   ├── test_registry.py
│   ├── test_openapi.py
│   ├── integration_test.py
│   └── test-results/
│       ├── integration-report.md
│       └── integration-report.json
├── .env                     # Local secrets; never commit or share
├── .env.example             # Safe configuration template
├── .gitignore
├── requirements.txt
└── README.md
```

### 8.3 Install on Windows



```
cd E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 8.4 Install on Ubuntu/WSL



```
cd ~/pawhere-api-v3
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 8.5 Environment Configuration

Copy `.env.example` to `.env` and configure:



```
TRACCAR_URL=http://localhost:8082
TRACCAR_USER=<TRACCAR_ADMIN_EMAIL>
TRACCAR_PASSWORD=<TRACCAR_ADMIN_PASSWORD>

PAWHERE_API_KEYS=<LONG_RANDOM_PAWHERE_KEY>
PAWHERE_ADMIN_API_KEYS=<LONG_RANDOM_PAWHERE_KEY>

PAWHERE_PUBLIC_URL=http://localhost:8000
REQUEST_TIMEOUT_SECONDS=60
STREAM_TIMEOUT_SECONDS=300
ENABLE_SERVER_REBOOT=false
```

Multiple keys can be comma-separated. Production keys must be long, random, rotated, and stored only in server-side secret configuration.

### 8.6 Run the API

With the virtual environment active:



```
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

For development with automatic reload:



```
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Available addresses:



| Resource           | URL                                  |
| ------------------ | ------------------------------------ |
| PAWhere Swagger UI | `http://localhost:8000/docs`         |
| ReDoc              | `http://localhost:8000/redoc`        |
| OpenAPI JSON       | `http://localhost:8000/openapi.json` |
| Health             | `http://localhost:8000/api/health`   |
| API base           | `http://localhost:8000/api`          |

### 8.7 Proxy Behavior

The API:



* Validates the PAWhere API key before forwarding.

* Uses private Traccar credentials only on the server side.

* Preserves query parameters and request bodies.

* Streams upstream responses for reports, files, and video routes.

* Filters connection-specific and upstream-identifying headers.

* Returns `502` for upstream connection failures and `504` for timeouts.

* Blocks `/api/server/reboot` unless explicitly enabled.

* Restricts dangerous operations to administrator keys.



***

## 9. API Coverage and Usage

### 9.1 Operation Coverage



| Group               | Operations | Main route coverage                                                |
| ------------------- | ---------- | ------------------------------------------------------------------ |
| Server              | 10         | Server information, cache, files, geocode, GC, reboot, timezones   |
| Session             | 8          | Session CRUD, token creation/revocation, OpenID routes             |
| Devices             | 8          | Device CRUD, accumulators, icon, image                             |
| Groups              | 5          | Full group CRUD                                                    |
| Share               | 6          | Device/group share create, lookup, delete                          |
| Users               | 6          | User CRUD and TOTP                                                 |
| Permissions         | 5          | Object linking and bulk linking                                    |
| Positions           | 7          | Query/delete positions, business data, CSV/GPX/KML                 |
| Events              | 1          | Event lookup                                                       |
| Reports             | 13         | Combined, devices, events, geofences, route, stops, summary, trips |
| Notifications       | 10         | CRUD, types, channels, tests, custom send                          |
| Points              | 6          | Point CRUD and KML; upstream returned 404 in this build            |
| Geofences           | 5          | Full geofence CRUD                                                 |
| Commands            | 8          | Saved commands, supported commands, dispatch, types                |
| Computed Attributes | 6          | CRUD and expression test                                           |
| Drivers             | 5          | Full driver CRUD                                                   |
| Maintenance         | 5          | Full maintenance CRUD                                              |
| Calendars           | 5          | Full calendar CRUD                                                 |
| Statistics          | 1          | Time-ranged server statistics                                      |
| Health              | 1          | PAWhere and tracking-engine health                                 |
| Orders              | 5          | Full order CRUD                                                    |
| Audit               | 1          | Time-ranged audit log                                              |
| Password            | 2          | Reset and update                                                   |
| Stream              | 2          | HLS playlist and stream segments                                   |
| **Total**           | **131**    | All registered in PAWhere OpenAPI documentation                    |

The complete route-by-route design is also available in `PAWhere-API-V3-Design.md`.

### 9.2 Authentication Header



```
X-API-Key: <PAWHERE_API_KEY>
```

### 9.3 List Devices



```
curl -H "X-API-Key: <PAWHERE_API_KEY>" \
  http://localhost:8000/api/devices
```

### 9.4 Add a Device



```
curl -X POST http://localhost:8000/api/devices \
  -H "X-API-Key: <PAWHERE_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"name":"My GPS","uniqueId":"123456789012345"}'
```

### 9.5 Update a Device

Send the complete device object returned by Traccar with the desired fields changed:



```
PUT /api/devices/{id}
X-API-Key: <PAWHERE_API_KEY>
Content-Type: application/json
```

### 9.6 Create a Geofence



```
curl -X POST http://localhost:8000/api/geofences \
  -H "X-API-Key: <PAWHERE_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{
    "name":"Office Zone",
    "description":"500 metre office boundary",
    "area":"CIRCLE (104.9282 11.5564, 500)",
    "calendarId":0,
    "attributes":{}
  }'
```

### 9.7 Link a Geofence to a Device



```
curl -X POST http://localhost:8000/api/permissions \
  -H "X-API-Key: <PAWHERE_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"deviceId":42,"geofenceId":7}'
```

### 9.8 Create a Geofence-Entry Notification



```
POST /api/notifications
X-API-Key: <PAWHERE_API_KEY>
Content-Type: application/json

{
  "type": "geofenceEnter",
  "description": "Entered Office Zone",
  "always": true,
  "commandId": 0,
  "notificators": "web",
  "calendarId": 0,
  "attributes": {}
}
```

Link the notification to the appropriate user/device through `/api/permissions`.

### 9.9 Query Positions and Reports



```
GET /api/positions?deviceId=42
GET /api/positions?deviceId=42&from=<UTC_ISO>&to=<UTC_ISO>
GET /api/reports/route?deviceId=42&from=<UTC_ISO>&to=<UTC_ISO>
GET /api/reports/summary?deviceId=42&from=<UTC_ISO>&to=<UTC_ISO>
GET /api/reports/trips?deviceId=42&from=<UTC_ISO>&to=<UTC_ISO>
```

Use `Accept: application/json` when JSON is required instead of a spreadsheet or other export representation.

### 9.10 Existing V2 Compatibility Routes

The following old PAWhere routes are retained:



```
GET /devices
GET /device/{unique_id}/location
GET /device/{unique_id}/history
GET /device/{unique_id}/history/latlng
GET /devices/history/summary-only
GET /devices/history/latlng-lite
GET /devices/current-locations
```



***

## 10. Optional Database Test Dashboard

A small independent Node.js dashboard was built to prove that Traccar data is readable from Neon.

### Locations



```
Windows source:
E:\PonareayFolder\PAWhere\db-test-app

WSL running copy:
/home/ponareaysr/db-test-app
```

### Endpoints



| Endpoint       | Purpose                                                 |
| -------------- | ------------------------------------------------------- |
| `/`            | Visual dashboard                                        |
| `/api/status`  | Neon connectivity, table counts, devices, and positions |
| `/api/traccar` | Traccar server health/version check                     |

### Run in WSL



```
cd ~/db-test-app
npm install
node server.js
```

Open:



```
http://localhost:3000
```

The dashboard successfully confirmed Neon connectivity, approximately 50 Traccar tables, and live device/user records. This dashboard is a test utility, not the production PAWhere API.



***

## 11. Testing and Results

### 11.1 Offline Tests

Run from the API project:



```
pytest -q
```

Result:



```
4 passed
```

Coverage includes:



* Exactly 131 unique registered operations.

* Required geofence, permission, report, command, and stream routes.

* OpenAPI documentation matches the registry.

* Missing and invalid keys return `401`.

* Disabled server reboot returns `403`.

### 11.2 Live Integration Test

Start Traccar and the PAWhere API first, then run:



```
python tests/integration_test.py
```

Result:



```
53 passed
0 failed
```

Successfully tested:



* Public root and health endpoints.

* API-key rejection behavior.

* All 131 operations present in OpenAPI.

* Device create, read, update, and delete.

* Geofence create, read, update, delete, and device linking.

* Geofence-entry notification creation and user linking.

* Session token creation, token-based session lookup, and revocation.

* Groups, drivers, maintenance, calendars, and computed attributes.

* Saved command creation and deletion.

* Position queries and route/summary reports.

* Users, permissions, statistics, and audit.

* V2 device and current-location compatibility.

* Cleanup of every created test resource.

### 11.3 Test Report



```
tests/test-results/integration-report.md
tests/test-results/integration-report.json
```

### 11.4 Not Functionally Tested

The following require hardware, external providers, or destructive actions:



* Actual GPS command delivery to a tracker.

* Live video streaming.

* Email, SMS, and push notification delivery.

* OpenID provider login.

* Password reset/update.

* Server reboot and garbage collection.

* Position deletion.

* File upload.

* Sharing URLs.

### 11.5 Known Upstream Limitation

The points-of-interest route `/api/points` returned `404` from this particular Traccar build. The PAWhere route exists for contract coverage, but the upstream feature is unavailable. Geofences and the other tested resources work.



***

## 12. GPS Device Connection

### 12.1 Required Tracker Settings

Configure the physical tracker with:



| Setting           | Value                                              |
| ----------------- | -------------------------------------------------- |
| Server/IP         | Public Traccar ingestion IP or domain              |
| Port              | Port assigned to the tracker's protocol by Traccar |
| APN               | SIM provider's APN                                 |
| Device identifier | Same IMEI/unique ID registered through PAWhere     |

The exact protocol port depends on the tracker model and protocol. It should be confirmed from the device documentation rather than guessed.

### 12.2 [Localhost](https://Localhost) Limitation

A physical GPS tracker using mobile data cannot reach a server running only on `localhost`. [Localhost](https://Localhost) works for local browser/API testing, not real-world tracker ingestion.

Production requires:



* A VPS/cloud server with a public IP, or a suitable public tunnel.

* DNS such as `gps.pawhere.com`.

* Firewall rules for the required protocol port.

* Traccar running persistently.

* Neon accessible over SSL.

### 12.3 Verify Incoming Data

After the tracker reports:



```
SELECT id, deviceid, latitude, longitude, speed, servertime
FROM tc_positions
ORDER BY id DESC
LIMIT 10;
```

The same data should be available through:



```
GET /api/devices
GET /api/positions?deviceId=<ID>
GET /devices/current-locations
```



***

## 13. Security and Production Deployment

### 13.1 Current Security Controls



* PAWhere API key required for private endpoints.

* Administrator-only checks for dangerous operations.

* Server reboot disabled by default.

* Traccar credentials held only in `.env`.

* `.env` excluded from the source ZIP and Git ignore rules.

* Neon requires SSL.

* Test integration avoids destructive operations.

### 13.2 Required Before Real Users



1. Add PAWhere JWT user registration/login.

2. Add per-user device/resource ownership checks.

3. Replace the local demonstration API key with long random production secrets.

4. Do not embed API administrator keys in the mobile app.

5. Serve PAWhere API through HTTPS.

6. Keep Traccar's web/API interface private; expose only required GPS ingestion ports.

7. Add rate limiting, audit logging, monitoring, and backup policies.

8. Configure mail/SMS providers only if required.

9. Use a dedicated least-privilege service account where practical.

10. Keep Neon credentials out of all client applications and public repositories.

### 13.3 Recommended Production Architecture



```mermaid
flowchart LR
    GPS[GPS Devices] -->|gps.pawhere.com:protocol-port| LB[Firewall / VPS]
    LB --> T[Private Traccar Service]
    T -->|SSL| N[(Neon PostgreSQL)]
    U[PAWhere Users] -->|HTTPS api.pawhere.com| R[Reverse Proxy]
    R --> A[PAWhere FastAPI]
    A -->|Private network| T
```



***

## 14. Troubleshooting



| Symptom                                                       | Cause                                                                   | Solution                                                                                     |
| ------------------------------------------------------------- | ----------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `ports are not available ... 5069`                            | Another process, often native Windows Traccar `java.exe`, owns the port | Identify with `netstat -ano \| findstr :5069`; stop one server or remap ports                |
| `taskkill /F /PID ...` returns Access Denied                  | Process runs as a Windows service                                       | Stop the service from elevated PowerShell/services management, or use different Docker ports |
| `exec: node: not found` for Neon CLI                          | CLI installed using Windows npm but invoked in WSL                      | Install Node.js and Neon CLI inside WSL                                                      |
| psql `syntax error at or near "/"`                            | Used `/dt`                                                              | Use `\dt`                                                                                    |
| Neon empty despite successful Liquibase logs                  | Traccar used local H2 because `DB_*` variables were ignored             | Mount explicit PostgreSQL `traccar.xml`                                                      |
| Neon `password authentication failed`                         | Wrong password or hostname fragment appended to password                | Copy only the password before `@`                                                            |
| PostgreSQL connection rejected without SSL                    | Missing `sslmode=require`                                               | Add it to the JDBC URL/psql connection                                                       |
| Pooler connection unstable during migration                   | Long-lived Traccar connections and schema migration                     | Use Neon's direct endpoint                                                                   |
| `Permission denied` deleting Docker data directory            | Files owned by root                                                     | Use `sudo rm -rf ./traccar-data` only when intentional                                       |
| `curl` from WSL returns `000`                                 | WSL loopback/Docker networking behavior                                 | Test from Windows `localhost` and check Docker port mapping                                  |
| Docker container is missing                                   | Container/Docker state was reset or removed                             | Run `docker compose up -d` from the Traccar project                                          |
| Traccar API returns `401`                                     | Wrong administrator email/password or changed default account           | Use the current local admin or a dedicated service account                                   |
| PAWhere upstream returns `502`                                | Traccar stopped or wrong `TRACCAR_URL`                                  | Start Traccar and verify `http://localhost:8082/api/health`                                  |
| PAWhere returns `401` before upstream access                  | Missing/invalid `X-API-Key`                                             | Supply the configured PAWhere key                                                            |
| PAWhere admin route returns `403`                             | Non-admin key or operation disabled by policy                           | Use an admin key; reboot also requires explicit enablement                                   |
| `GET /api/permissions` returns `400`                          | Traccar expects exactly two permission ID query parameters              | Example: `/api/permissions?userId=1&deviceId=0`                                              |
| `GET /api/session` returns `404`                              | No session token/cookie available under Basic upstream authentication   | Create a session token, then call `/api/session?token=<TOKEN>`                               |
| Session token creation returns `400` about form content type  | Request was not `application/x-www-form-urlencoded`                     | Send form data, including a valid optional `expiration`                                      |
| Summary report downloads binary content                       | Content negotiation selected a spreadsheet representation               | Send `Accept: application/json` when JSON is required                                        |
| `/api/points` returns `404`                                   | Current Traccar build does not implement that upstream feature          | Treat points as unavailable; other resources remain functional                               |
| Windows API startup lacks `Asia/Phnom_Penh`                   | Windows Python has no system timezone database                          | Install the `tzdata` Python package                                                          |
| Slow first Traccar startup                                    | Neon serverless migration latency                                       | Wait for `Liquibase: Update has been successful`                                             |
| Physical GPS cannot connect to [localhost](https://localhost) | [Localhost](https://Localhost) is private to the development machine    | Deploy Traccar to a public VPS/domain and open only required ports                           |



***

## 15. Command Reference

### 15.1 Traccar / Docker in WSL



```
cd ~/pawhere
docker compose up -d
docker compose down
docker compose restart
docker ps -a
docker logs --tail 100 traccar
docker logs -f traccar
docker exec traccar cat /opt/traccar/conf/traccar.xml
```

### 15.2 Neon / PostgreSQL



```
PGPASSWORD='<NEON_PASSWORD>' psql \
  'host=<NEON_HOST> port=5432 dbname=neondb user=neondb_owner sslmode=require'
```

Inside psql:



```
\dt
SELECT * FROM tc_devices;
SELECT * FROM tc_positions ORDER BY id DESC LIMIT 10;
\q
```

### 15.3 PAWhere API on Windows



```
cd E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8000
pytest -q
python tests/integration_test.py
```

### 15.4 PAWhere API on Ubuntu



```
cd ~/pawhere-api-v3
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
pytest -q
python tests/integration_test.py
```

### 15.5 Windows Port Diagnostics



```
netstat -ano | findstr :5069
netstat -ano | findstr :8082
tasklist | findstr <PID>
```



***

## 16. Implementation Status and Next Steps

### 16.1 Completed



* Neon PostgreSQL project and connection.

* Traccar Docker deployment with mounted PostgreSQL configuration.

* Liquibase schema creation in Neon.

* Database connection verification.

* Independent Node.js database test dashboard.

* PAWhere FastAPI V3 with 131 documented operations.

* PAWhere API-key and administrator controls.

* V2 compatibility endpoints.

* Automated offline and live integration tests.

* Source package and detailed test report.

### 16.2 Recommended Next Development Phase



1. JWT user registration/login and secure token storage.

2. PAWhere user-to-device/resource ownership tables and enforcement.

3. Public VPS deployment for real GPS tracker ingestion.

4. HTTPS reverse proxy and production domain configuration.

5. PAWhere web/mobile device and geofence management screens.

6. Notification provider configuration.

7. Production monitoring, backups, rate limiting, and secret rotation.

8. Optional replacement or custom implementation for points of interest if required.



***

**End of PAWhere Technical Document**