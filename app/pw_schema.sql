-- PAWhere-owned tables. Traccar tc_ tables are never renamed or modified.
CREATE TABLE IF NOT EXISTS pw_devices (
    id BIGSERIAL PRIMARY KEY,
    traccar_id INTEGER NOT NULL UNIQUE,
    name TEXT NOT NULL,
    unique_id TEXT NOT NULL,
    last_update TIMESTAMPTZ,
    position_id INTEGER,
    group_id INTEGER,
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
    phone TEXT,
    model TEXT,
    contact TEXT,
    category TEXT,
    disabled BOOLEAN NOT NULL DEFAULT FALSE,
    status TEXT,
    expiration_time TIMESTAMPTZ,
    motion_state BOOLEAN,
    motion_time TIMESTAMPTZ,
    motion_distance DOUBLE PRECISION,
    overspeed_state BOOLEAN,
    overspeed_time TIMESTAMPTZ,
    overspeed_geofence_id INTEGER,
    motion_streak BOOLEAN,
    calendar_id INTEGER,
    motion_position_id INTEGER,
    motion_latitude DOUBLE PRECISION,
    motion_longitude DOUBLE PRECISION,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pw_devices_unique_id ON pw_devices(unique_id);
CREATE INDEX IF NOT EXISTS idx_pw_devices_active ON pw_devices(is_active);

CREATE TABLE IF NOT EXISTS pw_users (
    id BIGSERIAL PRIMARY KEY,
    traccar_id INTEGER NOT NULL UNIQUE,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    readonly BOOLEAN NOT NULL DEFAULT FALSE,
    administrator BOOLEAN NOT NULL DEFAULT FALSE,
    map TEXT,
    latitude DOUBLE PRECISION NOT NULL DEFAULT 0,
    longitude DOUBLE PRECISION NOT NULL DEFAULT 0,
    zoom INTEGER NOT NULL DEFAULT 0,
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
    coordinate_format TEXT,
    disabled BOOLEAN NOT NULL DEFAULT FALSE,
    expiration_time TIMESTAMPTZ,
    device_limit INTEGER,
    user_limit INTEGER,
    device_readonly BOOLEAN,
    phone TEXT,
    limit_commands BOOLEAN,
    login TEXT,
    poi_layer TEXT,
    disable_reports BOOLEAN,
    fixed_email BOOLEAN,
    temporary BOOLEAN,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pw_users_email ON pw_users(email);

CREATE TABLE IF NOT EXISTS pw_geofences (
    id BIGSERIAL PRIMARY KEY,
    traccar_id INTEGER NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    area TEXT NOT NULL,
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
    calendar_id INTEGER,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS pw_positions (
    id BIGSERIAL PRIMARY KEY,
    traccar_id INTEGER NOT NULL UNIQUE,
    device_id BIGINT NOT NULL REFERENCES pw_devices(id),
    protocol TEXT,
    server_time TIMESTAMPTZ NOT NULL,
    device_time TIMESTAMPTZ NOT NULL,
    fix_time TIMESTAMPTZ NOT NULL,
    valid BOOLEAN NOT NULL DEFAULT FALSE,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    altitude DOUBLE PRECISION NOT NULL DEFAULT 0,
    speed DOUBLE PRECISION NOT NULL DEFAULT 0,
    course DOUBLE PRECISION NOT NULL DEFAULT 0,
    address TEXT,
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
    accuracy DOUBLE PRECISION NOT NULL DEFAULT 0,
    network JSONB NOT NULL DEFAULT '{}'::jsonb,
    geofence_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pw_positions_device_fix ON pw_positions(device_id, fix_time);
CREATE INDEX IF NOT EXISTS idx_pw_positions_server_time ON pw_positions(server_time);

CREATE TABLE IF NOT EXISTS pw_events (
    id BIGSERIAL PRIMARY KEY,
    traccar_id INTEGER NOT NULL UNIQUE,
    type TEXT NOT NULL,
    event_time TIMESTAMPTZ NOT NULL,
    device_id BIGINT REFERENCES pw_devices(id),
    position_id BIGINT REFERENCES pw_positions(id),
    geofence_id BIGINT REFERENCES pw_geofences(id),
    traccar_device_id INTEGER,
    traccar_position_id INTEGER,
    traccar_geofence_id INTEGER,
    maintenance_id INTEGER,
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pw_events_device_time ON pw_events(device_id, event_time);
CREATE INDEX IF NOT EXISTS idx_pw_events_time ON pw_events(event_time);

CREATE TABLE IF NOT EXISTS pw_sync_state (
    resource TEXT PRIMARY KEY,
    last_id BIGINT NOT NULL DEFAULT 0,
    last_run_at TIMESTAMPTZ,
    last_success_at TIMESTAMPTZ,
    records_synced BIGINT NOT NULL DEFAULT 0,
    last_error TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
