from app.pw_mirror import CORE_SOURCES, _select_expressions


def test_custom_core_tables_are_not_generic_mirrored():
    assert CORE_SOURCES == {"tc_devices", "tc_positions", "tc_users", "tc_geofences", "tc_events"}


def test_private_key_is_replaced_with_redacted_bytes():
    query = _select_expressions("tc_keystore", ["id", "publickey", "privatekey"]).as_string()
    assert "decode('5245444143544544', 'hex')" in query
    assert '"publickey"' in query


def test_third_party_server_key_is_not_duplicated():
    query = _select_expressions("tc_servers", ["id", "bingkey", "map"]).as_string()
    assert "NULL" in query
    assert '"map"' in query
