from datetime import datetime, timezone
from pathlib import Path

from app import pw_repository


def test_pa_where_read_routing_is_limited_to_safe_get_operations():
    assert pw_repository.supports("GET", "/devices", ["id", "uniqueId"])
    assert pw_repository.supports("GET", "/positions", ["deviceId", "from", "to"])
    assert pw_repository.supports("GET", "/events/{id}", [])
    assert not pw_repository.supports("GET", "/devices", ["userId"])
    assert not pw_repository.supports("POST", "/devices", [])
    assert not pw_repository.supports("GET", "/reports/route", [])


def test_device_mapping_preserves_public_id_and_adds_pa_where_id():
    row = {
        "id": 99, "traccar_id": 7, "name": "Bike", "unique_id": "IMEI-7",
        "last_update": datetime(2026, 11, 29, tzinfo=timezone.utc),
        "position_id": 100, "group_id": 0, "attributes": {}, "phone": None,
        "model": None, "contact": None, "category": None, "disabled": False,
        "status": "online", "expiration_time": None, "motion_state": None,
        "motion_time": None, "motion_distance": None, "overspeed_state": None,
        "overspeed_time": None, "overspeed_geofence_id": None,
        "motion_streak": None, "calendar_id": 0, "motion_position_id": None,
        "motion_latitude": None, "motion_longitude": None,
    }
    result = pw_repository._device(row)
    assert result["id"] == 7
    assert result["paWhereId"] == 99
    assert result["uniqueId"] == "IMEI-7"
    assert result["lastUpdate"] == "2026-11-29T00:00:00Z"


def test_schema_does_not_modify_traccar_tables_or_copy_password_columns():
    schema = Path(__file__).parents[1].joinpath("app", "pw_schema.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS pw_devices" in schema
    assert "CREATE TABLE IF NOT EXISTS pw_positions" in schema
    assert "ALTER TABLE tc_" not in schema
    assert "RENAME TO" not in schema.upper()
    assert "hashedpassword" not in schema
    assert "totpkey" not in schema
