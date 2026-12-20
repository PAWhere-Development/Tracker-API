"""Traccar 6.17 operation registry exposed through PAWhere `/api` routes."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Operation:
    method: str
    path: str
    tag: str
    admin_only: bool = False
    public: bool = False

    @property
    def public_path(self) -> str:
        return "/api" + self.path


OPERATIONS: list[Operation] = []


def add(method: str, path: str, tag: str, admin: bool = False, public: bool = False) -> None:
    OPERATIONS.append(Operation(method, path, tag, admin, public))


def crud(collection: str, tag: str, admin: bool = False) -> None:
    add("GET", collection, tag, admin)
    add("POST", collection, tag, admin)
    add("GET", collection + "/{id}", tag, admin)
    add("PUT", collection + "/{id}", tag, admin)
    add("DELETE", collection + "/{id}", tag, admin)


# Server (10)
add("GET", "/server", "Server", public=True)
add("PUT", "/server", "Server", admin=True)
add("GET", "/server/cache", "Server", admin=True)
add("GET", "/server/file", "Server", admin=True)
add("POST", "/server/file/{path}", "Server", admin=True)
add("DELETE", "/server/file/{path}", "Server", admin=True)
add("GET", "/server/gc", "Server", admin=True)
add("GET", "/server/geocode", "Server")
add("POST", "/server/reboot", "Server", admin=True)
add("GET", "/server/timezones", "Server")

# Session (8)
add("GET", "/session", "Session")
add("POST", "/session", "Session")
add("DELETE", "/session", "Session")
add("GET", "/session/{id}", "Session")
add("POST", "/session/token", "Session")
add("POST", "/session/token/revoke", "Session")
add("GET", "/session/openid/auth", "Session")
add("GET", "/session/openid/callback", "Session")

# Devices (8)
crud("/devices", "Devices")
add("PUT", "/devices/{id}/accumulators", "Devices")
add("POST", "/devices/{id}/icon", "Devices")
add("POST", "/devices/{id}/image", "Devices")

# Groups, sharing, users, permissions
crud("/groups", "Groups")
add("GET", "/share/device", "Share")
add("POST", "/share/device", "Share")
add("DELETE", "/share/device/{id}", "Share")
add("GET", "/share/group", "Share")
add("POST", "/share/group", "Share")
add("DELETE", "/share/group/{id}", "Share")
crud("/users", "Users")
add("POST", "/users/totp", "Users")
add("GET", "/permissions", "Permissions")
add("POST", "/permissions", "Permissions")
add("DELETE", "/permissions", "Permissions")
add("POST", "/permissions/bulk", "Permissions")
add("DELETE", "/permissions/bulk", "Permissions")

# Positions (7), events (1), reports (13)
add("GET", "/positions", "Positions")
add("DELETE", "/positions", "Positions", admin=True)
add("DELETE", "/positions/{id}", "Positions", admin=True)
add("PUT", "/positions/{id}/business", "Positions")
add("GET", "/positions/csv", "Positions")
add("GET", "/positions/gpx", "Positions")
add("GET", "/positions/kml", "Positions")
add("GET", "/events/{id}", "Events")
for report in ("combined", "geofences"):
    add("GET", "/reports/" + report, "Reports")
add("GET", "/reports/devices/{type}", "Reports")
for report in ("events", "route", "stops", "summary", "trips"):
    add("GET", "/reports/" + report, "Reports")
    add("GET", "/reports/" + report + "/{type}", "Reports")

# Notifications (10)
crud("/notifications", "Notifications")
add("GET", "/notifications/types", "Notifications")
add("GET", "/notifications/notificators", "Notifications")
add("POST", "/notifications/test", "Notifications")
add("POST", "/notifications/test/{notificator}", "Notifications")
add("POST", "/notifications/send/{notificator}", "Notifications")

# Points, geofences, commands, computed attributes
crud("/points", "Points")
add("GET", "/points/kml", "Points")
crud("/geofences", "Geofences")
crud("/commands", "Commands")
add("GET", "/commands/send", "Commands")
add("POST", "/commands/send", "Commands")
add("GET", "/commands/types", "Commands")
crud("/attributes/computed", "Attributes")
add("POST", "/attributes/computed/test", "Attributes", admin=True)

# Remaining resources
crud("/drivers", "Drivers")
crud("/maintenance", "Maintenance")
crud("/calendars", "Calendars")
add("GET", "/statistics", "Statistics", admin=True)
add("GET", "/health", "Health", public=True)
crud("/orders", "Orders")
add("GET", "/audit", "Audit", admin=True)
add("POST", "/password/reset", "Password", public=True)
add("POST", "/password/update", "Password")
add("GET", "/stream/{deviceId}/{channel}/live.m3u8", "Stream")
add("GET", "/stream/{deviceId}/{channel}/{index}.ts", "Stream")


_unique = {(op.method, op.path) for op in OPERATIONS}
assert len(OPERATIONS) == 131, f"Expected 131 operations, found {len(OPERATIONS)}"
assert len(_unique) == 131, "Duplicate operation in registry"
