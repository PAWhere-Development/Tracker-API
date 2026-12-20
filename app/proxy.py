import httpx
from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from .config import settings
from .registry import Operation
from .security import ensure_admin

_HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "transfer-encoding", "upgrade", "server", "date",
}
_FORWARD_REQUEST_HEADERS = {"accept", "content-type", "accept-language"}


def _upstream_url(path: str) -> str:
    return f"{settings.traccar_url}/api{path}"


async def upstream_json(request: Request, path: str, params=None):
    """Small non-streaming helper used by the V2 compatibility routes."""
    client: httpx.AsyncClient = request.app.state.http
    try:
        response = await client.get(_upstream_url(path), params=params)
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="Private tracking service timed out") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Private tracking service is unavailable") from exc

    if response.status_code >= 400:
        detail = response.text[:500] if response.text else "Tracking service request failed"
        raise HTTPException(status_code=response.status_code, detail=detail)
    return response.json()


async def forward(request: Request, operation: Operation) -> StreamingResponse:
    if operation.admin_only:
        ensure_admin(request)
    if operation.path == "/server/reboot" and not settings.enable_server_reboot:
        raise HTTPException(status_code=403, detail="Server reboot is disabled by PAWhere policy")

    upstream_path = operation.path.format(**request.path_params)
    body = await request.body()
    headers = {
        name: value for name, value in request.headers.items()
        if name.lower() in _FORWARD_REQUEST_HEADERS
    }
    headers["user-agent"] = "PAWhere-API/3.0"

    client: httpx.AsyncClient = request.app.state.http
    upstream_request = client.build_request(
        operation.method,
        _upstream_url(upstream_path),
        params=list(request.query_params.multi_items()),
        content=body if body else None,
        headers=headers,
    )

    try:
        upstream = await client.send(upstream_request, stream=True)
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="Private tracking service timed out") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Private tracking service is unavailable") from exc

    response_headers = {}
    for name, value in upstream.headers.items():
        lower = name.lower()
        if lower in _HOP_BY_HOP:
            continue
        if lower == "location" and settings.public_url:
            value = value.replace(settings.traccar_url, settings.public_url)
        response_headers[name] = value

    async def body_iterator():
        try:
            async for chunk in upstream.aiter_raw():
                yield chunk
        finally:
            await upstream.aclose()

    return StreamingResponse(
        body_iterator(),
        status_code=upstream.status_code,
        headers=response_headers,
    )
