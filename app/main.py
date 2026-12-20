from contextlib import asynccontextmanager
import asyncio
import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from . import pw_repository
from .compatibility import router as compatibility_router
from .config import settings
from .proxy import forward
from .pw_database import ping
from .registry import OPERATIONS, Operation
from .security import require_api_key


@asynccontextmanager
async def lifespan(app: FastAPI):
    auth = (settings.traccar_user, settings.traccar_password) if settings.traccar_user else None
    timeout = httpx.Timeout(settings.request_timeout, read=settings.stream_timeout)
    limits = httpx.Limits(max_connections=50, max_keepalive_connections=20)
    app.state.http = httpx.AsyncClient(auth=auth, timeout=timeout, limits=limits, follow_redirects=False)
    try:
        yield
    finally:
        await app.state.http.aclose()


app = FastAPI(
    title="PAWhere API",
    description="""
## V2 of PAWhere API
Original partner integration endpoints. These routes are preserved for existing applications without a version prefix.

## V3 of PAWhere API
Full PAWhere tracking API, including devices, geofences, reports, notifications, commands, permissions, and administration under `/api`.
""",
    version="3.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    openapi_tags=[
        {
            "name": "V2 of PAWhere API",
            "description": "Original partner endpoints, preserved without changes to their paths.",
        }
    ],
    lifespan=lifespan,
)


@app.get("/", tags=["PAWhere"])
async def root():
    return {
        "message": "PAWhere API is running",
        "version": "3.0.0",
        "documentation": "/docs",
        "compatibleOperations": len(OPERATIONS),
        "paWhereReadSource": settings.read_source,
    }


async def health(request: Request):
    client: httpx.AsyncClient = request.app.state.http
    try:
        response = await client.get(f"{settings.traccar_url}/api/health")
        traccar_healthy = response.status_code == 200
        status = response.status_code
    except httpx.HTTPError:
        traccar_healthy = False
        status = 503
    database_healthy = await asyncio.to_thread(ping) if settings.database_url else False
    healthy = traccar_healthy and (database_healthy or settings.read_source != "pawhere")
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={
            "service": "PAWhere API",
            "status": "ok" if healthy else "degraded",
            "trackingEngine": "reachable" if traccar_healthy else f"unavailable ({status})",
            "paWhereDatabase": (
                "connected" if database_healthy
                else "unavailable" if settings.database_url
                else "not-configured"
            ),
            "readSource": settings.read_source,
        },
    )


def make_endpoint(operation: Operation):
    async def endpoint(request: Request):
        if operation.path == "/health":
            return await health(request)
        if settings.read_source == "pawhere" and pw_repository.supports(
            operation.method, operation.path, request.query_params.keys()
        ):
            result = await pw_repository.read(
                operation.path, request.path_params, request.query_params
            )
            return JSONResponse(content=result)
        return await forward(request, operation)

    endpoint.__name__ = f"pawhere_{operation.method.lower()}_{operation.path}"
    return endpoint


# Static paths must be registered before paths containing variables.
for op in sorted(OPERATIONS, key=lambda item: item.path.count("{")):
    dependencies = [] if op.public else [Depends(require_api_key)]
    app.add_api_route(
        op.public_path,
        make_endpoint(op),
        methods=[op.method],
        tags=[f"V3 of PAWhere API — {op.tag}"],
        summary=f"{op.tag}: {op.method} {op.path}",
        dependencies=dependencies,
        response_model=None,
    )

app.include_router(compatibility_router)
