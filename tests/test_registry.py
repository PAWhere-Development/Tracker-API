from app.registry import OPERATIONS


def test_full_operation_count_and_uniqueness():
    keys = {(op.method, op.path) for op in OPERATIONS}
    assert len(OPERATIONS) == 131
    assert len(keys) == 131


def test_required_resource_groups_present():
    keys = {(op.method, op.path) for op in OPERATIONS}
    assert ("POST", "/geofences") in keys
    assert ("PUT", "/geofences/{id}") in keys
    assert ("POST", "/permissions") in keys
    assert ("GET", "/reports/trips/{type}") in keys
    assert ("POST", "/commands/send") in keys
    assert ("GET", "/stream/{deviceId}/{channel}/live.m3u8") in keys
