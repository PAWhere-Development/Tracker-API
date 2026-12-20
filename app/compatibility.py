from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Request
from .proxy import upstream_json
from .security import require_api_key

router = APIRouter(dependencies=[Depends(require_api_key)], tags=["V2 of PAWhere API"])
CAMBODIA_TZ = ZoneInfo("Asia/Phnom_Penh")


def kh_now() -> datetime:
    return datetime.now(CAMBODIA_TZ)


def to_cambodia_time(value):
    if not value:
        return value
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(CAMBODIA_TZ).strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return value


def to_utc_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


async def devices(request: Request):
    return await upstream_json(request, "/devices")


async def find_device(request: Request, unique_id: str):
    return next((d for d in await devices(request) if d.get("uniqueId") == unique_id), None)


async def history(request: Request, unique_id: str, from_time: str, to_time: str):
    device = await find_device(request, unique_id)
    if not device:
        return []
    return await upstream_json(
        request,
        "/positions",
        {"deviceId": device["id"], "from": from_time, "to": to_time},
    )


@router.get("/devices")
async def list_devices(request: Request):
    return [
        {key: d.get(key) for key in ("id", "name", "uniqueId", "status", "lastUpdate", "positionId")}
        for d in await devices(request)
    ]


@router.get("/device/{unique_id}/location")
async def current_location(unique_id: str, request: Request):
    device = await find_device(request, unique_id)
    if not device:
        raise HTTPException(status_code=404, detail="No location found")
    positions = await upstream_json(request, "/positions", {"deviceId": device["id"]})
    if not positions:
        raise HTTPException(status_code=404, detail="No location found")
    p = positions[0]
    attributes = p.get("attributes", {})
    return {
        "id": p.get("id"),
        "batteryLevel": attributes.get("batteryLevel"),
        "versionFw": attributes.get("versionFw"),
        "rssi": attributes.get("rssi"),
        "deviceId": p.get("deviceId"),
        "serverTime": to_cambodia_time(p.get("serverTime")),
        "deviceTime": to_cambodia_time(p.get("deviceTime")),
        "fixTime": to_cambodia_time(p.get("fixTime")),
        "latitude": p.get("latitude"),
        "longitude": p.get("longitude"),
        "speed": p.get("speed"),
    }


@router.get("/device/{unique_id}/history")
async def full_history(unique_id: str, from_time: str, to_time: str, request: Request):
    rows = await history(request, unique_id, from_time, to_time)
    if not rows:
        raise HTTPException(status_code=404, detail="No history found")
    for row in rows:
        for key in ("deviceTime", "fixTime", "serverTime"):
            row[key] = to_cambodia_time(row.get(key))
    return rows


@router.get("/device/{unique_id}/history/latlng")
async def history_latlng(unique_id: str, from_time: str, to_time: str, request: Request):
    rows = await history(request, unique_id, from_time, to_time)
    if not rows:
        raise HTTPException(status_code=404, detail="No history found")
    return {
        "uniqueId": unique_id,
        "points": len(rows),
        "data": [
            {"lat": p.get("latitude"), "lng": p.get("longitude"), "time": to_cambodia_time(p.get("fixTime"))}
            for p in rows
        ],
    }


@router.get("/devices/current-locations")
async def all_current_locations(request: Request):
    all_devices = await devices(request)
    positions = await upstream_json(request, "/positions")
    position_map = {p.get("deviceId"): p for p in positions}
    result = []
    for d in all_devices:
        p = position_map.get(d.get("id"))
        if not p:
            continue
        attributes = p.get("attributes", {})
        result.append({
            "id": d.get("id"), "name": d.get("name"), "uniqueId": d.get("uniqueId"),
            "status": d.get("status"), "lastUpdate": d.get("lastUpdate"),
            "location": {
                "latitude": p.get("latitude"), "longitude": p.get("longitude"),
                "speed": p.get("speed"), "batteryLevel": attributes.get("batteryLevel"),
                "rssi": attributes.get("rssi"),
                "deviceTime": to_cambodia_time(p.get("deviceTime")),
                "fixTime": to_cambodia_time(p.get("fixTime")),
                "serverTime": to_cambodia_time(p.get("serverTime")),
            },
        })
    return {
        "timezone": "Asia/Phnom_Penh", "generated_at": kh_now().strftime("%Y-%m-%d %H:%M:%S"),
        "count": len(result), "devices": result,
    }


def _ranges(now: datetime):
    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday = now - timedelta(days=1)
    return {
        "today": (start_today, now),
        "yesterday": (yesterday.replace(hour=0, minute=0, second=0, microsecond=0),
                      yesterday.replace(hour=23, minute=59, second=59, microsecond=0)),
        "last_7_days": (now - timedelta(days=7), now),
        "last_30_days": (now - timedelta(days=30), now),
        "last_year": (now - timedelta(days=365), now),
        "all": (datetime(1970, 1, 1, tzinfo=CAMBODIA_TZ), now),
    }


@router.get("/devices/history/latlng-lite")
async def all_history_lite(request: Request, range: str = "today"):
    now = kh_now()
    ranges = _ranges(now)
    if range not in ranges:
        raise HTTPException(status_code=400, detail=f"Invalid range. Use one of {list(ranges)}")
    start, end = ranges[range]
    all_devices = await devices(request)
    if not all_devices:
        raise HTTPException(status_code=404, detail="No devices found")
    result = []
    for d in all_devices:
        uid = d.get("uniqueId")
        if not uid:
            continue
        rows = await history(request, uid, to_utc_iso(start), to_utc_iso(end))
        if not rows:
            continue
        data = [{
            "lat": p.get("latitude"), "lng": p.get("longitude"),
            "serverTime": to_cambodia_time(p.get("serverTime")),
            "deviceTime": to_cambodia_time(p.get("deviceTime")),
            "batteryLevel": p.get("attributes", {}).get("batteryLevel"),
            "speed": p.get("speed"), "rssi": p.get("attributes", {}).get("rssi"),
        } for p in rows]
        result.append({"id": d.get("id"), "name": d.get("name"), "uniqueId": uid,
                       "points": len(data), "data": data})
    return {"range": range, "timezone": "Asia/Phnom_Penh",
            "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"), "devices": result}


@router.get("/devices/history/summary-only")
async def history_summary(request: Request):
    now = kh_now()
    available_ranges = _ranges(now)
    ranges = {
        "today": available_ranges["today"],
        "yesterday": available_ranges["yesterday"],
        "last_7_days": available_ranges["last_7_days"],
        "last_month": available_ranges["last_30_days"],
        "last_year": available_ranges["last_year"],
    }
    result = []
    for d in await devices(request):
        uid = d.get("uniqueId")
        if not uid:
            continue
        summary = {"id": d.get("id"), "name": d.get("name"), "uniqueId": uid,
                   "summary": {}, "last_seen": None}
        last_seen = None
        for label, (start, end) in ranges.items():
            rows = await history(request, uid, to_utc_iso(start), to_utc_iso(end))
            summary["summary"][label] = {"points": len(rows)}
            if rows:
                fix_time = rows[-1].get("fixTime")
                if fix_time:
                    kh_time = to_cambodia_time(fix_time)
                    if not last_seen or kh_time > last_seen:
                        last_seen = kh_time
        summary["last_seen"] = last_seen
        result.append(summary)
    return {"timezone": "Asia/Phnom_Penh", "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
            "devices": result}
