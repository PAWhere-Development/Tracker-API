"""Safe live integration test for PAWhere API V3.

Run with the API and private Traccar running:
    python tests/integration_test.py

Creates uniquely named test resources and removes them in a finally block.
Never tests reboot, position deletion, password changes, notification delivery,
OpenID, commands to physical trackers, or video streaming.
"""
import base64
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

BASE_URL = os.getenv("PAWHERE_TEST_URL", "http://localhost:8000")
API_KEY = os.getenv("PAWHERE_TEST_API_KEY", "pawhere-local-admin-key")
HEADERS = {"X-API-Key": API_KEY, "Accept": "application/json"}
SUFFIX = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
RESULTS = []
CREATED = {}


def record(name, response, expected=(200,)):
    passed = response is not None and response.status_code in expected
    content_type = response.headers.get("content-type", "") if response is not None else ""
    if response is None:
        raw_detail = "Connection error"
    elif name == "Create session token" and passed:
        raw_detail = "Token generated; revoked later in the test"
    elif content_type and "json" not in content_type and not content_type.startswith("text/"):
        raw_detail = f"Binary response ({content_type})"
    else:
        raw_detail = response.text[:350]
    detail = "".join(ch if ch.isprintable() or ch in "\n\r\t" else " " for ch in raw_detail)
    RESULTS.append({
        "name": name,
        "passed": passed,
        "status": response.status_code if response is not None else None,
        "expected": list(expected),
        "detail": detail,
    })
    return response if passed else None


def call(client, name, method, path, expected=(200,), **kwargs):
    try:
        response = client.request(method, path, headers=HEADERS, **kwargs)
    except httpx.HTTPError as exc:
        RESULTS.append({"name": name, "passed": False, "status": None,
                        "expected": list(expected), "detail": str(exc)})
        return None
    return record(name, response, expected)


def main():
    client = httpx.Client(base_url=BASE_URL, timeout=90)
    now = datetime.now(timezone.utc)
    from_time = (now - timedelta(days=1)).isoformat().replace("+00:00", "Z")
    to_time = now.isoformat().replace("+00:00", "Z")
    current_user_id = None

    try:
        call(client, "Public root", "GET", "/")
        unauth = httpx.Client(base_url=BASE_URL, timeout=20)
        record("Missing API key rejected", unauth.get("/api/devices"), (401,))
        record("Invalid API key rejected", unauth.get("/api/devices", headers={"X-API-Key": "bad"}), (401,))
        unauth.close()

        docs = call(client, "OpenAPI document", "GET", "/openapi.json")
        if docs:
            spec = docs.json()
            count = sum(
                1 for path, item in spec["paths"].items() if path.startswith("/api")
                for method in item if method in {"get", "post", "put", "delete", "patch"}
            )
            RESULTS.append({"name": "131 operations documented", "passed": count == 131,
                            "status": 200, "expected": [131], "detail": f"Found {count}"})

        call(client, "PAWhere health", "GET", "/api/health")
        call(client, "Server information", "GET", "/api/server")
        call(client, "Server timezones", "GET", "/api/server/timezones")
        call(client, "Server cache (read-only)", "GET", "/api/server/cache")
        call(client, "Reboot blocked by policy", "POST", "/api/server/reboot", (403,))
        call(client, "List existing devices", "GET", "/api/devices")
        call(client, "List users", "GET", "/api/users")
        call(client, "Permission links query", "GET", "/api/permissions", params={"userId": 1, "deviceId": 0})
        call(client, "Notification types", "GET", "/api/notifications/types")
        call(client, "Notification channels", "GET", "/api/notifications/notificators")
        call(client, "Points capability (200 supported / 404 unavailable)", "GET", "/api/points", (200, 404))
        call(client, "Orders", "GET", "/api/orders")
        call(client, "Statistics", "GET", "/api/statistics", params={"from": from_time, "to": to_time})
        call(client, "Audit log", "GET", "/api/audit", params={"from": from_time, "to": to_time})

        response = call(client, "Create test device", "POST", "/api/devices", json={
            "name": f"PAWhere Test Device {SUFFIX}", "uniqueId": f"pawhere-test-{SUFFIX}",
        })
        if response:
            CREATED["device"] = response.json()
            device_id = CREATED["device"]["id"]
            call(client, "Get test device", "GET", f"/api/devices/{device_id}")
            updated = dict(CREATED["device"])
            updated["name"] += " Updated"
            call(client, "Update test device", "PUT", f"/api/devices/{device_id}", json=updated)
            call(client, "Test device positions", "GET", "/api/positions", params={"deviceId": device_id})
            call(client, "Route report", "GET", "/api/reports/route",
                 params={"deviceId": device_id, "from": from_time, "to": to_time})
            call(client, "Summary report", "GET", "/api/reports/summary",
                 params={"deviceId": device_id, "from": from_time, "to": to_time})

        response = call(client, "Create geofence", "POST", "/api/geofences", json={
            "name": f"PAWhere Test Zone {SUFFIX}", "description": "Automated safe test",
            "area": "CIRCLE (104.9282 11.5564, 100)", "calendarId": 0, "attributes": {},
        })
        if response:
            CREATED["geofence"] = response.json()
            geofence_id = CREATED["geofence"]["id"]
            call(client, "Get geofence", "GET", f"/api/geofences/{geofence_id}")
            updated = dict(CREATED["geofence"])
            updated["description"] = "Updated by integration test"
            call(client, "Update geofence", "PUT", f"/api/geofences/{geofence_id}", json=updated)
            if "device" in CREATED:
                call(client, "Link geofence to device", "POST", "/api/permissions", (200, 204), json={
                    "deviceId": CREATED["device"]["id"], "geofenceId": geofence_id,
                })

        token_response = call(client, "Create session token", "POST", "/api/session/token",
                              data={"expiration": (now + timedelta(hours=1)).isoformat().replace("+00:00", "Z")})
        if token_response:
            session_token = token_response.text.strip()
            session = call(client, "Current session by token", "GET", "/api/session", params={"token": session_token})
            if session:
                current_user_id = session.json().get("id")
            call(client, "Revoke session token", "POST", "/api/session/token/revoke", (204,),
                 data={"token": session_token})

        response = call(client, "Create geofence notification", "POST", "/api/notifications", json={
            "type": "geofenceEnter", "description": f"PAWhere Test {SUFFIX}", "always": True,
            "commandId": 0, "notificators": "web", "calendarId": 0, "attributes": {},
        })
        if response:
            CREATED["notification"] = response.json()
            if current_user_id is not None:
                call(client, "Link notification to user", "POST", "/api/permissions", (200, 204), json={
                    "userId": current_user_id, "notificationId": CREATED["notification"]["id"],
                })

        for key, path, payload in [
            ("group", "/api/groups", {"name": f"PAWhere Test Group {SUFFIX}", "attributes": {}}),
            ("driver", "/api/drivers", {"name": f"PAWhere Test Driver {SUFFIX}",
                                        "uniqueId": f"driver-{SUFFIX}", "attributes": {}}),
            ("maintenance", "/api/maintenance", {"name": f"PAWhere Test Service {SUFFIX}",
                                                 "type": "odometer", "start": 0, "period": 10000, "attributes": {}}),
            ("attribute", "/api/attributes/computed", {"description": f"PAWhere Test {SUFFIX}",
                                                       "attribute": "pawhereTest", "expression": "1", "type": "Number"}),
        ]:
            response = call(client, f"Create {key}", "POST", path, json=payload)
            if response:
                CREATED[key] = response.json()

        calendar_text = (
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//PAWhere//Test//EN\r\n"
            "BEGIN:VEVENT\r\nUID:pawhere-test-" + SUFFIX + "\r\n"
            "DTSTAMP:20261127T000000Z\r\nDTSTART:20261127T000000Z\r\n"
            "DTEND:20261127T010000Z\r\nSUMMARY:PAWhere test\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
        )
        response = call(client, "Create calendar", "POST", "/api/calendars", json={
            "name": f"PAWhere Test Calendar {SUFFIX}",
            "data": base64.b64encode(calendar_text.encode()).decode(), "attributes": {},
        })
        if response:
            CREATED["calendar"] = response.json()

        if "device" in CREATED:
            response = call(client, "Create saved command", "POST", "/api/commands", json={
                "deviceId": CREATED["device"]["id"], "description": f"PAWhere Test {SUFFIX}",
                "type": "positionSingle", "textChannel": False, "attributes": {},
            })
            if response:
                CREATED["command"] = response.json()

        call(client, "V2 device compatibility", "GET", "/devices")
        call(client, "V2 current-location compatibility", "GET", "/devices/current-locations")

    finally:
        # Remove links before their resources.
        if "device" in CREATED and "geofence" in CREATED:
            call(client, "Cleanup device-geofence link", "DELETE", "/api/permissions", (200, 204), json={
                "deviceId": CREATED["device"]["id"], "geofenceId": CREATED["geofence"]["id"]})
        if "notification" in CREATED and current_user_id is not None:
            call(client, "Cleanup user-notification link", "DELETE", "/api/permissions", (200, 204), json={
                "userId": current_user_id, "notificationId": CREATED["notification"]["id"]})

        paths = {
            "command": "/api/commands/{id}", "attribute": "/api/attributes/computed/{id}",
            "calendar": "/api/calendars/{id}", "maintenance": "/api/maintenance/{id}",
            "driver": "/api/drivers/{id}", "group": "/api/groups/{id}",
            "notification": "/api/notifications/{id}", "geofence": "/api/geofences/{id}",
            "device": "/api/devices/{id}",
        }
        for key, template in paths.items():
            if key in CREATED:
                call(client, f"Cleanup {key}", "DELETE", template.format(id=CREATED[key]["id"]), (200, 204))
        client.close()

    passed = sum(1 for r in RESULTS if r["passed"])
    failed = len(RESULTS) - passed
    report = {
        "timestampUtc": datetime.now(timezone.utc).isoformat(),
        "baseUrl": BASE_URL,
        "passed": passed,
        "failed": failed,
        "results": RESULTS,
        "notTested": [
            "Server reboot and GC", "Position deletion", "Password changes", "OpenID login",
            "Actual command delivery to hardware", "Email/SMS/push delivery", "File upload",
            "Live video stream", "Sharing URLs", "Paid-server connectivity",
        ],
    }
    out = Path(__file__).parent / "test-results"
    out.mkdir(exist_ok=True)
    (out / "integration-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    lines = [
        "# PAWhere API V3 — Live Integration Test", "",
        f"- Base URL: `{BASE_URL}`", f"- Passed: **{passed}**", f"- Failed: **{failed}**", "",
        "| Result | Test | HTTP | Detail |", "|---|---|---:|---|",
    ]
    for r in RESULTS:
        detail = r["detail"].replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {'PASS' if r['passed'] else 'FAIL'} | {r['name']} | {r['status']} | {detail} |")
    lines += ["", "## Not tested (requires hardware/provider configuration or destructive action)", ""]
    lines += [f"- {item}" for item in report["notTested"]]
    (out / "integration-report.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({"passed": passed, "failed": failed, "report": str(out / 'integration-report.md')}, indent=2))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
