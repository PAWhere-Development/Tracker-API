"""Read PAWhere pw_ tables using Traccar-compatible V3 response shapes."""
import asyncio
from datetime import timezone

import psycopg
from fastapi import HTTPException

from .pw_database import connect


_COLLECTION_QUERIES = {
    "/devices": {"id", "uniqueId", "all"},
    "/geofences": {"id", "all"},
    "/users": {"id", "all"},
    "/positions": {"deviceId", "id", "from", "to", "limit"},
}
_READ_PATHS = set(_COLLECTION_QUERIES) | {
    "/devices/{id}", "/geofences/{id}", "/users/{id}", "/events/{id}"
}


def supports(method: str, path: str, query_keys) -> bool:
    if method != "GET" or path not in _READ_PATHS:
        return False
    allowed = _COLLECTION_QUERIES.get(path, set())
    return all(key in allowed for key in query_keys)


def _iso(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _ints(query, key: str) -> list[int]:
    try:
        return [int(value) for value in query.getlist(key)]
    except ValueError as error:
        raise HTTPException(status_code=400, detail=f"{key} must contain numeric IDs") from error


def _device(row) -> dict:
    return {
        "id": row["traccar_id"], "paWhereId": row["id"], "name": row["name"],
        "uniqueId": row["unique_id"], "lastUpdate": _iso(row["last_update"]),
        "positionId": row["position_id"], "groupId": row["group_id"],
        "attributes": row["attributes"], "phone": row["phone"], "model": row["model"],
        "contact": row["contact"], "category": row["category"], "disabled": row["disabled"],
        "status": row["status"].strip() if row["status"] else None,
        "expirationTime": _iso(row["expiration_time"]), "motionState": row["motion_state"],
        "motionTime": _iso(row["motion_time"]), "motionDistance": row["motion_distance"],
        "overspeedState": row["overspeed_state"], "overspeedTime": _iso(row["overspeed_time"]),
        "overspeedGeofenceId": row["overspeed_geofence_id"], "motionStreak": row["motion_streak"],
        "calendarId": row["calendar_id"], "motionPositionId": row["motion_position_id"],
        "motionLatitude": row["motion_latitude"], "motionLongitude": row["motion_longitude"],
    }


def _user(row) -> dict:
    return {
        "id": row["traccar_id"], "paWhereId": row["id"], "name": row["name"],
        "email": row["email"], "readonly": row["readonly"],
        "administrator": row["administrator"], "map": row["map"],
        "latitude": row["latitude"], "longitude": row["longitude"], "zoom": row["zoom"],
        "attributes": row["attributes"], "coordinateFormat": row["coordinate_format"],
        "disabled": row["disabled"], "expirationTime": _iso(row["expiration_time"]),
        "deviceLimit": row["device_limit"], "userLimit": row["user_limit"],
        "deviceReadonly": row["device_readonly"], "phone": row["phone"],
        "limitCommands": row["limit_commands"], "login": row["login"],
        "poiLayer": row["poi_layer"], "disableReports": row["disable_reports"],
        "fixedEmail": row["fixed_email"], "temporary": row["temporary"],
    }


def _geofence(row) -> dict:
    return {
        "id": row["traccar_id"], "paWhereId": row["id"], "name": row["name"],
        "description": row["description"], "area": row["area"],
        "attributes": row["attributes"], "calendarId": row["calendar_id"],
    }


def _position(row) -> dict:
    return {
        "id": row["traccar_id"], "paWhereId": row["id"], "protocol": row["protocol"],
        "deviceId": row["traccar_device_id"], "serverTime": _iso(row["server_time"]),
        "deviceTime": _iso(row["device_time"]), "fixTime": _iso(row["fix_time"]),
        "valid": row["valid"], "latitude": row["latitude"], "longitude": row["longitude"],
        "altitude": row["altitude"], "speed": row["speed"], "course": row["course"],
        "address": row["address"], "attributes": row["attributes"],
        "accuracy": row["accuracy"], "network": row["network"],
        "geofenceIds": row["geofence_ids"],
    }


def _event(row) -> dict:
    return {
        "id": row["traccar_id"], "paWhereId": row["id"], "type": row["type"],
        "eventTime": _iso(row["event_time"]), "deviceId": row["traccar_device_id"],
        "positionId": row["traccar_position_id"], "geofenceId": row["traccar_geofence_id"],
        "maintenanceId": row["maintenance_id"], "attributes": row["attributes"],
    }


def _list_devices(query) -> list[dict]:
    ids = set(_ints(query, "id"))
    unique_ids = set(query.getlist("uniqueId"))
    with connect() as connection:
        rows = connection.execute("SELECT * FROM pw_devices WHERE is_active=TRUE ORDER BY traccar_id").fetchall()
    return [
        _device(row) for row in rows
        if (not ids or row["traccar_id"] in ids)
        and (not unique_ids or row["unique_id"] in unique_ids)
    ]


def _list_users(query) -> list[dict]:
    ids = set(_ints(query, "id"))
    with connect() as connection:
        rows = connection.execute("SELECT * FROM pw_users WHERE is_active=TRUE ORDER BY traccar_id").fetchall()
    return [_user(row) for row in rows if not ids or row["traccar_id"] in ids]


def _list_geofences(query) -> list[dict]:
    ids = set(_ints(query, "id"))
    with connect() as connection:
        rows = connection.execute("SELECT * FROM pw_geofences WHERE is_active=TRUE ORDER BY traccar_id").fetchall()
    return [_geofence(row) for row in rows if not ids or row["traccar_id"] in ids]


def _list_positions(query) -> list[dict]:
    ids = _ints(query, "id")
    device_ids = _ints(query, "deviceId")
    from_time = query.get("from")
    to_time = query.get("to")
    clauses = []
    params = []
    if ids:
        clauses.append("p.traccar_id=ANY(%s)")
        params.append(ids)
    if device_ids:
        clauses.append("d.traccar_id=ANY(%s)")
        params.append(device_ids)
    if from_time:
        clauses.append("p.fix_time >= %s")
        params.append(from_time)
    if to_time:
        clauses.append("p.fix_time <= %s")
        params.append(to_time)
    if not ids and not from_time and not to_time:
        clauses.append("p.traccar_id=d.position_id")
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    order = "ASC" if from_time or to_time else "DESC"
    limit = query.get("limit")
    limit_sql = ""
    if limit:
        try:
            limit_value = max(1, min(int(limit), 10000))
        except ValueError as error:
            raise HTTPException(status_code=400, detail="limit must be numeric") from error
        limit_sql = " LIMIT %s"
        params.append(limit_value)
    sql = f"""
        SELECT p.*, d.traccar_id AS traccar_device_id
        FROM pw_positions AS p
        JOIN pw_devices AS d ON d.id=p.device_id
        {where}
        ORDER BY p.fix_time {order}, p.traccar_id {order}
        {limit_sql}
    """
    with connect() as connection:
        rows = connection.execute(sql, params).fetchall()
    return [_position(row) for row in rows]


def _get_one(table: str, traccar_id: int, mapper) -> dict:
    with connect() as connection:
        row = connection.execute(
            f"SELECT * FROM {table} WHERE traccar_id=%s AND is_active=TRUE", (traccar_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Not found")
    return mapper(row)


def _get_event(traccar_id: int) -> dict:
    with connect() as connection:
        row = connection.execute("SELECT * FROM pw_events WHERE traccar_id=%s", (traccar_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Not found")
    return _event(row)


def _sync_status() -> list[dict]:
    with connect() as connection:
        rows = connection.execute("SELECT * FROM pw_sync_state ORDER BY resource").fetchall()
    return [
        {
            "resource": row["resource"], "lastId": row["last_id"],
            "lastRunAt": _iso(row["last_run_at"]), "lastSuccessAt": _iso(row["last_success_at"]),
            "recordsSynced": row["records_synced"], "lastError": row["last_error"],
        }
        for row in rows
    ]


async def read(path: str, path_params: dict, query):
    # psycopg is intentionally run off the event loop; Neon queries are short and infrequent.
    try:
        return await asyncio.to_thread(_read_sync, path, path_params, query)
    except (psycopg.Error, RuntimeError, OSError) as error:
        raise HTTPException(status_code=503, detail="PAWhere database is unavailable") from error


def _read_sync(path: str, path_params: dict, query):
    if path == "/devices":
        return _list_devices(query)
    if path == "/users":
        return _list_users(query)
    if path == "/geofences":
        return _list_geofences(query)
    if path == "/positions":
        return _list_positions(query)
    if path == "/devices/{id}":
        return _get_one("pw_devices", int(path_params["id"]), _device)
    if path == "/users/{id}":
        return _get_one("pw_users", int(path_params["id"]), _user)
    if path == "/geofences/{id}":
        return _get_one("pw_geofences", int(path_params["id"]), _geofence)
    if path == "/events/{id}":
        return _get_event(int(path_params["id"]))
    raise HTTPException(status_code=404, detail="Not found")


async def sync_status():
    return await asyncio.to_thread(_sync_status)
