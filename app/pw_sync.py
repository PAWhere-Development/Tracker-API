"""One-way synchronization from Traccar tc_ tables to PAWhere pw_ tables."""
import argparse
import json
import time
from pathlib import Path

import psycopg
from dotenv import load_dotenv

# Allow `python -m app.pw_sync` to load the project .env without shell exports.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from .config import settings
from .pw_database import connect, migrate
from .pw_mirror import migrate_mirror, sync_all_mirrors


def _json(column: str, empty: str = "{}") -> str:
    return f"COALESCE(NULLIF({column}, ''), '{empty}')::jsonb"


def _utc(column: str) -> str:
    return f"{column} AT TIME ZONE 'UTC'"


def _checkpoint(connection, resource: str) -> int:
    row = connection.execute(
        "SELECT last_id FROM pw_sync_state WHERE resource=%s", (resource,)
    ).fetchone()
    return int(row["last_id"]) if row else 0


def _success(connection, resource: str, count: int, last_id: int) -> None:
    connection.execute(
        """
        INSERT INTO pw_sync_state(
            resource, last_id, last_run_at, last_success_at,
            records_synced, last_error, updated_at
        ) VALUES (%s, %s, NOW(), NOW(), %s, NULL, NOW())
        ON CONFLICT (resource) DO UPDATE SET
            last_id=EXCLUDED.last_id,
            last_run_at=NOW(),
            last_success_at=NOW(),
            records_synced=pw_sync_state.records_synced + EXCLUDED.records_synced,
            last_error=NULL,
            updated_at=NOW()
        """,
        (resource, last_id, count),
    )


def _error(resource: str, error: Exception) -> None:
    try:
        with connect() as connection:
            connection.execute(
                """
                INSERT INTO pw_sync_state(resource, last_run_at, last_error, updated_at)
                VALUES (%s, NOW(), %s, NOW())
                ON CONFLICT (resource) DO UPDATE SET
                    last_run_at=NOW(), last_error=EXCLUDED.last_error, updated_at=NOW()
                """,
                (resource, f"{type(error).__name__}: {error}"[:2000]),
            )
    except Exception:
        # The original synchronization error is more important than a logging failure.
        pass


def _max_id(connection, table: str) -> int:
    return int(connection.execute(f"SELECT COALESCE(MAX(id), 0) AS value FROM {table}").fetchone()["value"])


def sync_devices() -> int:
    with connect() as connection:
        result = connection.execute(
            f"""
            INSERT INTO pw_devices(
                traccar_id, name, unique_id, last_update, position_id, group_id,
                attributes, phone, model, contact, category, disabled, status,
                expiration_time, motion_state, motion_time, motion_distance,
                overspeed_state, overspeed_time, overspeed_geofence_id,
                motion_streak, calendar_id, motion_position_id,
                motion_latitude, motion_longitude
            )
            SELECT
                id, name, uniqueid, {_utc('lastupdate')}, positionid, groupid,
                {_json('attributes')}, phone, model, contact, category,
                COALESCE(disabled, FALSE), NULLIF(TRIM(status::text), ''),
                {_utc('expirationtime')}, motionstate, {_utc('motiontime')},
                motiondistance, overspeedstate, {_utc('overspeedtime')},
                overspeedgeofenceid, motionstreak, calendarid, motionpositionid,
                motionlatitude, motionlongitude
            FROM tc_devices
            ON CONFLICT (traccar_id) DO UPDATE SET
                name=EXCLUDED.name, unique_id=EXCLUDED.unique_id,
                last_update=EXCLUDED.last_update, position_id=EXCLUDED.position_id,
                group_id=EXCLUDED.group_id, attributes=EXCLUDED.attributes,
                phone=EXCLUDED.phone, model=EXCLUDED.model, contact=EXCLUDED.contact,
                category=EXCLUDED.category, disabled=EXCLUDED.disabled,
                status=EXCLUDED.status, expiration_time=EXCLUDED.expiration_time,
                motion_state=EXCLUDED.motion_state, motion_time=EXCLUDED.motion_time,
                motion_distance=EXCLUDED.motion_distance,
                overspeed_state=EXCLUDED.overspeed_state,
                overspeed_time=EXCLUDED.overspeed_time,
                overspeed_geofence_id=EXCLUDED.overspeed_geofence_id,
                motion_streak=EXCLUDED.motion_streak, calendar_id=EXCLUDED.calendar_id,
                motion_position_id=EXCLUDED.motion_position_id,
                motion_latitude=EXCLUDED.motion_latitude,
                motion_longitude=EXCLUDED.motion_longitude,
                is_active=TRUE, synced_at=NOW(), updated_at=NOW()
            """
        )
        count = result.rowcount
        connection.execute(
            """
            UPDATE pw_devices AS d SET is_active=FALSE, updated_at=NOW()
            WHERE d.is_active=TRUE
              AND NOT EXISTS (SELECT 1 FROM tc_devices AS t WHERE t.id=d.traccar_id)
            """
        )
        _success(connection, "devices", count, _max_id(connection, "tc_devices"))
        return count


def sync_users() -> int:
    with connect() as connection:
        result = connection.execute(
            f"""
            INSERT INTO pw_users(
                traccar_id, name, email, readonly, administrator, map,
                latitude, longitude, zoom, attributes, coordinate_format,
                disabled, expiration_time, device_limit, user_limit,
                device_readonly, phone, limit_commands, login, poi_layer,
                disable_reports, fixed_email, temporary
            )
            SELECT
                id, name, email, readonly, COALESCE(administrator, FALSE), map,
                latitude, longitude, zoom, {_json('attributes')}, coordinateformat,
                COALESCE(disabled, FALSE), {_utc('expirationtime')}, devicelimit,
                userlimit, devicereadonly, phone, limitcommands, login, poilayer,
                disablereports, fixedemail, temporary
            FROM tc_users
            ON CONFLICT (traccar_id) DO UPDATE SET
                name=EXCLUDED.name, email=EXCLUDED.email, readonly=EXCLUDED.readonly,
                administrator=EXCLUDED.administrator, map=EXCLUDED.map,
                latitude=EXCLUDED.latitude, longitude=EXCLUDED.longitude,
                zoom=EXCLUDED.zoom, attributes=EXCLUDED.attributes,
                coordinate_format=EXCLUDED.coordinate_format,
                disabled=EXCLUDED.disabled, expiration_time=EXCLUDED.expiration_time,
                device_limit=EXCLUDED.device_limit, user_limit=EXCLUDED.user_limit,
                device_readonly=EXCLUDED.device_readonly, phone=EXCLUDED.phone,
                limit_commands=EXCLUDED.limit_commands, login=EXCLUDED.login,
                poi_layer=EXCLUDED.poi_layer, disable_reports=EXCLUDED.disable_reports,
                fixed_email=EXCLUDED.fixed_email, temporary=EXCLUDED.temporary,
                is_active=TRUE, synced_at=NOW(), updated_at=NOW()
            """
        )
        count = result.rowcount
        connection.execute(
            """
            UPDATE pw_users AS u SET is_active=FALSE, updated_at=NOW()
            WHERE u.is_active=TRUE
              AND NOT EXISTS (SELECT 1 FROM tc_users AS t WHERE t.id=u.traccar_id)
            """
        )
        _success(connection, "users", count, _max_id(connection, "tc_users"))
        return count


def sync_geofences() -> int:
    with connect() as connection:
        result = connection.execute(
            f"""
            INSERT INTO pw_geofences(
                traccar_id, name, description, area, attributes, calendar_id
            )
            SELECT id, name, description, area, {_json('attributes')}, calendarid
            FROM tc_geofences
            ON CONFLICT (traccar_id) DO UPDATE SET
                name=EXCLUDED.name, description=EXCLUDED.description,
                area=EXCLUDED.area, attributes=EXCLUDED.attributes,
                calendar_id=EXCLUDED.calendar_id, is_active=TRUE,
                synced_at=NOW(), updated_at=NOW()
            """
        )
        count = result.rowcount
        connection.execute(
            """
            UPDATE pw_geofences AS g SET is_active=FALSE, updated_at=NOW()
            WHERE g.is_active=TRUE
              AND NOT EXISTS (SELECT 1 FROM tc_geofences AS t WHERE t.id=g.traccar_id)
            """
        )
        _success(connection, "geofences", count, _max_id(connection, "tc_geofences"))
        return count


POSITION_INSERT = f"""
    INSERT INTO pw_positions(
        traccar_id, device_id, protocol, server_time, device_time, fix_time,
        valid, latitude, longitude, altitude, speed, course, address,
        attributes, accuracy, network, geofence_ids
    )
    SELECT
        p.id, d.id, p.protocol, {_utc('p.servertime')}, {_utc('p.devicetime')},
        {_utc('p.fixtime')}, p.valid, p.latitude, p.longitude, p.altitude,
        p.speed, p.course, p.address, {_json('p.attributes')}, p.accuracy,
        {_json('p.network')}, {_json('p.geofenceids', '[]')}
    FROM tc_positions AS p
    JOIN pw_devices AS d ON d.traccar_id=p.deviceid
    WHERE p.id > %s AND p.id <= %s
    ON CONFLICT (traccar_id) DO UPDATE SET
        device_id=EXCLUDED.device_id, protocol=EXCLUDED.protocol,
        server_time=EXCLUDED.server_time, device_time=EXCLUDED.device_time,
        fix_time=EXCLUDED.fix_time, valid=EXCLUDED.valid,
        latitude=EXCLUDED.latitude, longitude=EXCLUDED.longitude,
        altitude=EXCLUDED.altitude, speed=EXCLUDED.speed, course=EXCLUDED.course,
        address=EXCLUDED.address, attributes=EXCLUDED.attributes,
        accuracy=EXCLUDED.accuracy, network=EXCLUDED.network,
        geofence_ids=EXCLUDED.geofence_ids, synced_at=NOW()
"""


EVENT_INSERT = f"""
    INSERT INTO pw_events(
        traccar_id, type, event_time, device_id, position_id, geofence_id,
        traccar_device_id, traccar_position_id, traccar_geofence_id,
        maintenance_id, attributes
    )
    SELECT
        e.id, e.type, {_utc('e.eventtime')}, d.id, p.id, g.id,
        e.deviceid, e.positionid, e.geofenceid, e.maintenanceid,
        {_json('e.attributes')}
    FROM tc_events AS e
    LEFT JOIN pw_devices AS d ON d.traccar_id=e.deviceid
    LEFT JOIN pw_positions AS p ON p.traccar_id=e.positionid
    LEFT JOIN pw_geofences AS g ON g.traccar_id=e.geofenceid
    WHERE e.id > %s AND e.id <= %s
    ON CONFLICT (traccar_id) DO UPDATE SET
        type=EXCLUDED.type, event_time=EXCLUDED.event_time,
        device_id=EXCLUDED.device_id, position_id=EXCLUDED.position_id,
        geofence_id=EXCLUDED.geofence_id,
        traccar_device_id=EXCLUDED.traccar_device_id,
        traccar_position_id=EXCLUDED.traccar_position_id,
        traccar_geofence_id=EXCLUDED.traccar_geofence_id,
        maintenance_id=EXCLUDED.maintenance_id, attributes=EXCLUDED.attributes,
        synced_at=NOW()
"""


def _sync_incremental(resource: str, source_table: str, insert_sql: str) -> int:
    total = 0
    while True:
        with connect() as connection:
            checkpoint = _checkpoint(connection, resource)
            ids = [
                row["id"]
                for row in connection.execute(
                    f"SELECT id FROM {source_table} WHERE id > %s ORDER BY id LIMIT %s",
                    (checkpoint, settings.sync_batch_size),
                ).fetchall()
            ]
            if not ids:
                _success(connection, resource, 0, checkpoint)
                break
            last_id = int(ids[-1])
            result = connection.execute(insert_sql, (checkpoint, last_id))
            count = result.rowcount
            _success(connection, resource, count, last_id)
            total += count
            if len(ids) < settings.sync_batch_size:
                break
    return total


def sync_core() -> dict:
    operations = (
        ("devices", sync_devices),
        ("users", sync_users),
        ("geofences", sync_geofences),
        ("positions", lambda: _sync_incremental("positions", "tc_positions", POSITION_INSERT)),
        ("events", lambda: _sync_incremental("events", "tc_events", EVENT_INSERT)),
    )
    results = {}
    for resource, operation in operations:
        try:
            results[resource] = operation()
        except (psycopg.Error, RuntimeError, OSError) as error:
            _error(resource, error)
            results[resource] = f"ERROR: {error}"
    return results


def sync_once() -> dict:
    results = sync_core()
    results.update(sync_all_mirrors())
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Synchronize Traccar data into PAWhere pw_ tables")
    parser.add_argument("--once", action="store_true", help="Run one synchronization cycle")
    parser.add_argument("--migrate-only", action="store_true", help="Create tables without copying data")
    args = parser.parse_args()

    migrate()
    mirror_tables = migrate_mirror()
    if args.migrate_only:
        print(json.dumps({"migration": "complete", "customCoreTables": 5, "mirroredTables": mirror_tables}))
        return

    if args.once:
        print(json.dumps(sync_once(), default=str))
        return

    print(
        f"PAWhere full sync worker started; core={settings.sync_interval_seconds}s, "
        f"mirrors={settings.full_sync_interval_seconds}s",
        flush=True,
    )
    next_mirror_sync = 0.0
    while True:
        results = sync_core()
        if time.monotonic() >= next_mirror_sync:
            results.update(sync_all_mirrors())
            next_mirror_sync = time.monotonic() + settings.full_sync_interval_seconds
        print(json.dumps(results, default=str), flush=True)
        time.sleep(settings.sync_interval_seconds)


if __name__ == "__main__":
    main()
