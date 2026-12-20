# PAWhere Database Architecture

## Overview

PAWhere has a complete `pw_` counterpart for every Traccar `tc_` table in Neon. Traccar remains unchanged and continues to use its original tables.

```mermaid
flowchart LR
    GPS[GPS Trackers] --> TR[Traccar 6.17]
    TR --> TC[(50 Neon tc_ tables)]
    TC -->|Read-only extraction| SYNC[PAWhere Sync Worker]
    SYNC -->|Core sync: 10 seconds| CORE[(5 customized pw_ tables)]
    SYNC -->|Full mirror: 5 minutes| MIRROR[(45 exact-structure pw_ mirrors)]
    CORE --> PW[(50 PAWhere tables + sync state)]
    MIRROR --> PW
    PW -->|Selected V3 reads| API[PAWhere API V3]
    TR -->|Writes and other V3 operations| API
    TR -->|Unchanged compatibility| V2[PAWhere API V2 Routes]
    API --> APP[PAWhere Applications]
    V2 --> PARTNER[Existing Partner]
```

The synchronization is **one-way**: Traccar `tc_` tables are the source, and PAWhere `pw_` tables are the application-owned copy. The worker never writes to `tc_` tables.

## Table Coverage

- **50** Traccar tables have a corresponding PAWhere table.
- **5** core tables use a PAWhere-designed structure and internal IDs.
- **45** remaining tables preserve the Traccar column names, types, defaults, primary keys, and indexes.
- `pw_sync_state` stores checkpoints and synchronization health, giving **51 PAWhere-owned tables** in total.
- All original `tc_` tables remain in place for Traccar.

### Five customized core tables

| Table | Source | Purpose | Important PAWhere fields |
|---|---|---|---|
| `pw_devices` | `tc_devices` | Device records | `id`, `traccar_id`, `unique_id`, `position_id`, `is_active` |
| `pw_positions` | `tc_positions` | GPS history | `id`, `traccar_id`, `device_id`, `fix_time`, `latitude`, `longitude` |
| `pw_users` | `tc_users` | Traccar-linked users | `id`, `traccar_id`, `email`, `is_active` |
| `pw_geofences` | `tc_geofences` | Geofence definitions | `id`, `traccar_id`, `name`, `area`, `is_active` |
| `pw_events` | `tc_events` | Events and alerts | `id`, `traccar_id`, `device_id`, `position_id`, `geofence_id` |

These five tables use their own `BIGSERIAL id`, exposed as `paWhereId` by selected API responses. The original Traccar ID remains the public `id`, so existing URLs such as `/api/devices/7` remain compatible.

### Forty-five exact-structure mirrors

Examples include:

| PAWhere table | Source table | Purpose |
|---|---|---|
| `pw_groups` | `tc_groups` | Device groups |
| `pw_notifications` | `tc_notifications` | Notification configuration |
| `pw_calendars` | `tc_calendars` | Calendars |
| `pw_drivers` | `tc_drivers` | Drivers |
| `pw_maintenance` | `tc_maintenance` | Maintenance rules |
| `pw_commands` | `tc_commands` | Saved commands |
| `pw_user_device` | `tc_user_device` | User-device relationships |
| `pw_user_group` | `tc_user_group` | User-group relationships |
| `pw_device_geofence` | `tc_device_geofence` | Device-geofence relationships |
| `pw_group_geofence` | `tc_group_geofence` | Group-geofence relationships |
| `pw_orders` | `tc_orders` | Orders |
| `pw_reports` | `tc_reports` | Combined report data |

The mirror automatically handles other current and future `tc_` tables except the five customized core tables. Generic mirrors keep source IDs and columns; they do not use `paWhereId`.

## Relationships

Core PAWhere relationships use PAWhere internal IDs:

```mermaid
erDiagram
    pw_devices ||--o{ pw_positions : contains
    pw_devices ||--o{ pw_events : generates
    pw_positions ||--o{ pw_events : references
    pw_geofences ||--o{ pw_events : references

    pw_devices {
        bigint id PK
        integer traccar_id UK
        text unique_id
        boolean is_active
    }
    pw_positions {
        bigint id PK
        integer traccar_id UK
        bigint device_id FK
        timestamptz fix_time
    }
    pw_events {
        bigint id PK
        integer traccar_id UK
        bigint device_id FK
        bigint position_id FK
        bigint geofence_id FK
    }
    pw_geofences {
        bigint id PK
        integer traccar_id UK
        boolean is_active
    }
```

Generic relationship tables preserve the original Traccar IDs. For example, `pw_user_group.userid` and `pw_user_group.groupid` correspond to `tc_user_group.userid` and `tc_user_group.groupid`. Source foreign-key constraints are not copied into generic mirrors, avoiding creation-order and cross-schema dependency problems while preserving the relationship data.

## Synchronization Behavior

### Core synchronization — every 10 seconds

- Devices, users, and geofences are fully upserted.
- Positions and events use incremental ID checkpoints and batches of 1,000 records.
- `INSERT … ON CONFLICT` prevents duplicates and allows safe reruns.
- Deleted Traccar devices, users, and geofences become `is_active=false`; PAWhere history is preserved.

### Full generic mirror — every 5 minutes

- New Traccar tables are created with `CREATE TABLE … LIKE … INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES`.
- Source and target row fingerprints allow unchanged tables to be skipped.
- Tables with primary keys use upserts and deletion of records removed from the source.
- Relationship tables without a primary key are replaced inside a transaction, preserving exact source rows without duplication.
- A source relationship may legitimately contain duplicate rows; the target mirrors the exact source count.

New or changed records in the 45 generic tables can therefore take up to five minutes to appear. Run `python -m app.pw_sync --once` when an immediate full refresh is required.

## Credential and Secret Protection

- Traccar password hashes, salts, and TOTP secrets are not present in `pw_users`.
- `pw_keystore.privatekey` contains the fixed bytes `REDACTED`, not the Traccar private key.
- Third-party server API-key fields are nulled during generic mirroring.
- Real Neon and Traccar credentials remain only in server configuration and are excluded from source archives.

## API Read and Write Routing

### Reads currently served from customized `pw_` tables

- `GET /api/devices`
- `GET /api/devices/{id}`
- `GET /api/positions`
- `GET /api/geofences`
- `GET /api/geofences/{id}`
- `GET /api/users`
- `GET /api/users/{id}`
- `GET /api/events/{id}`

Common filters are supported; unsupported filters fall back to Traccar. The other mirrored tables are available for direct PAWhere application queries, but their V3 routes have not yet been switched to PAWhere-backed reads.

### Operations that continue through Traccar

- All create, update, and delete operations
- Permissions and sharing
- Reports and exports
- Commands and notifications
- Server administration
- Streaming and other non-migrated operations
- All seven original V2 partner endpoints

```text
Application → PAWhere API → Traccar → tc_ table → sync worker → pw_ table
```

## Configuration

The local `.env` contains real credentials and is never included in the source ZIP.

```dotenv
PAWHERE_DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/neondb?sslmode=require
PAWHERE_DB_CONNECT_TIMEOUT=10
PAWHERE_READ_SOURCE=pawhere
PAWHERE_SYNC_INTERVAL_SECONDS=10
PAWHERE_FULL_SYNC_INTERVAL_SECONDS=300
PAWHERE_SYNC_BATCH_SIZE=1000
```

Use `PAWHERE_READ_SOURCE=traccar` to roll back selected V3 reads without deleting PAWhere tables.

## Migration and Worker Commands

Run from `E:\PonareayFolder\PAWhere\PAWhere-API-V3\pawhere-api-v3` in PowerShell.

```powershell
# Install dependencies on a new machine
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Create or update all PAWhere tables without copying records
.\.venv\Scripts\python.exe -m app.pw_sync --migrate-only

# Run one core + full-mirror synchronization cycle
.\.venv\Scripts\python.exe -m app.pw_sync --once

# Run continuously
.\.venv\Scripts\python.exe -m app.pw_sync
```

The first full backfill can take several minutes on a remote Neon database. Later unchanged-table checks are much faster because fingerprints skip unnecessary writes.

## Verification Queries

Count all Traccar and PAWhere counterparts:

```sql
SELECT
    (SELECT COUNT(*) FROM pg_tables
     WHERE schemaname = 'public' AND tablename LIKE 'tc\_%') AS traccar_tables,
    (SELECT COUNT(*) FROM pg_tables
     WHERE schemaname = 'public' AND tablename LIKE 'pw\_%'
       AND tablename <> 'pw_sync_state') AS pawhere_counterparts;
```

Read PAWhere devices:

```sql
SELECT id AS pa_where_id, traccar_id, name, unique_id, status, is_active, last_update
FROM pw_devices
ORDER BY traccar_id;
```

Read a mirrored user-group relationship:

```sql
SELECT userid, groupid
FROM pw_user_group
ORDER BY userid, groupid;
```

Read PAWhere locations with device names:

```sql
SELECT p.id AS pa_where_position_id, p.traccar_id AS traccar_position_id,
       d.name AS device_name, p.latitude, p.longitude, p.speed, p.fix_time
FROM pw_positions AS p
JOIN pw_devices AS d ON d.id = p.device_id
ORDER BY p.fix_time DESC
LIMIT 20;
```

Check synchronization health:

```sql
SELECT resource, last_id, last_run_at, last_success_at, records_synced, last_error
FROM pw_sync_state
ORDER BY resource;
```

## Source Files

- `app/pw_schema.sql` — customized core table definitions and indexes
- `app/pw_database.py` — connection, core migration, and health check
- `app/pw_sync.py` — core sync, full-mirror scheduling, checkpoints, and worker CLI
- `app/pw_mirror.py` — generic schema creation, fingerprints, upserts, and relationship mirroring
- `app/pw_repository.py` — Traccar-compatible PAWhere read mappings
- `app/main.py` — optional read routing and database health reporting
- `tests/test_pw_repository.py` — core routing, mapping, and schema-safety tests
- `tests/test_pw_mirror.py` — generic mirror and credential-redaction tests

## Validation Results

- Offline regression tests: **12/12 passed**.
- Final targeted live checks: **10/10 passed**.
- All **50** source/target table counts match after initial backfill and final cleanup.
- All 45 generic mirrors have matching columns and primary keys.
- User-group creation and relationship copying passed with exact source/target counts.
- Private-key, server-key, password, salt, and TOTP redaction checks passed.
- All **131 V3 operations** remain registered; V2 partner paths remain unchanged.
- Temporary test groups and relationships were removed after validation.

No real GPS position has been received yet, so live position ingestion still requires a tracker to report data.

## Rollback and Boundaries

1. Set `PAWHERE_READ_SOURCE=traccar` in `.env` and restart PAWhere API to restore previous V3 reads.
2. Stop the sync worker if desired; Traccar continues operating normally.
3. Do not drop `pw_` tables unless deleting PAWhere-owned data is separately approved.

This release creates and synchronizes the complete database copy. It does not yet route every V3 operation through `pw_`, copy generic foreign-key constraints, or provide bidirectional writes.
