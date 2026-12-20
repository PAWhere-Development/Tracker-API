import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _csv(name: str) -> frozenset[str]:
    return frozenset(v.strip() for v in os.getenv(name, "").split(",") if v.strip())


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    traccar_url: str = os.getenv("TRACCAR_URL", "http://localhost:8082").rstrip("/")
    traccar_user: str = os.getenv("TRACCAR_USER", "")
    traccar_password: str = os.getenv("TRACCAR_PASSWORD", "")
    api_keys: frozenset[str] = _csv("PAWHERE_API_KEYS")
    admin_api_keys: frozenset[str] = _csv("PAWHERE_ADMIN_API_KEYS")
    public_url: str = os.getenv("PAWHERE_PUBLIC_URL", "http://localhost:8000").rstrip("/")
    request_timeout: float = float(os.getenv("REQUEST_TIMEOUT_SECONDS", "60"))
    stream_timeout: float = float(os.getenv("STREAM_TIMEOUT_SECONDS", "300"))
    enable_server_reboot: bool = _bool("ENABLE_SERVER_REBOOT", False)
    database_url: str = os.getenv("PAWHERE_DATABASE_URL", "")
    database_connect_timeout: int = int(os.getenv("PAWHERE_DB_CONNECT_TIMEOUT", "10"))
    read_source: str = os.getenv("PAWHERE_READ_SOURCE", "traccar").strip().lower()
    sync_interval_seconds: int = int(os.getenv("PAWHERE_SYNC_INTERVAL_SECONDS", "10"))
    sync_batch_size: int = int(os.getenv("PAWHERE_SYNC_BATCH_SIZE", "1000"))
    full_sync_interval_seconds: int = int(os.getenv("PAWHERE_FULL_SYNC_INTERVAL_SECONDS", "300"))


settings = Settings()
