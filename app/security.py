import secrets
from fastapi import Header, HTTPException, Request
from .config import settings


def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> str:
    if not settings.api_keys:
        raise HTTPException(status_code=503, detail="PAWhere API keys are not configured")

    if not x_api_key or not any(secrets.compare_digest(x_api_key, key) for key in settings.api_keys):
        raise HTTPException(status_code=401, detail="Invalid or missing PAWhere API key")

    is_admin = any(secrets.compare_digest(x_api_key, key) for key in settings.admin_api_keys)
    request.state.role = "admin" if is_admin else "user"
    return request.state.role


def ensure_admin(request: Request) -> None:
    if getattr(request.state, "role", None) != "admin":
        raise HTTPException(status_code=403, detail="PAWhere administrator access required")
