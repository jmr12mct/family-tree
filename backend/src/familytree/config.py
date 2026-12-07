from __future__ import annotations

import ipaddress
import json
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

CRUD_MAX_BYTES: int = 256 * 1024  # 256 KiB
IMPORT_MAX_BYTES: int = 10 * 1024 * 1024  # 10 MiB

DEFAULT_ALLOWED_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def is_loopback_host(host: str) -> bool:
    normalized = host.strip().lower()
    if not normalized:
        return False
    if normalized.startswith("[") and normalized.endswith("]"):
        normalized = normalized[1:-1]
    if normalized == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(normalized)
    except ValueError:
        return False
    return ip.is_loopback


def validate_loopback_host(host: str) -> str:
    cleaned = host.strip()
    if not is_loopback_host(cleaned):
        raise ValueError(
            f"Refusing non-loopback bind host {cleaned!r}; only loopback hosts "
            "('127.0.0.1', 'localhost', '::1') are permitted."
        )
    return cleaned


def normalize_origin(origin: str) -> str:
    cleaned = origin.strip().rstrip("/")
    if not cleaned or cleaned == "*":
        raise ValueError("Wildcard or empty CORS origins are forbidden.")
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"Invalid origin format: {origin!r}")
    if parsed.path or parsed.query or parsed.fragment:
        raise ValueError(f"Origin must not contain path, query, or fragment: {origin!r}")
    if parsed.username or parsed.password:
        raise ValueError(f"Origin must not contain credentials: {origin!r}")
    hostname = parsed.hostname or ""
    if not is_loopback_host(hostname):
        raise ValueError(
            f"Non-loopback origin {origin!r} is forbidden; only loopback origins are permitted."
        )
    port_part = f":{parsed.port}" if parsed.port is not None else ""
    host_display = f"[{hostname}]" if ":" in hostname else hostname
    return f"{parsed.scheme.lower()}://{host_display.lower()}{port_part}"


def parse_allowed_origins(raw: str | None) -> tuple[str, ...]:
    if raw is None or not raw.strip():
        return DEFAULT_ALLOWED_ORIGINS
    stripped = raw.strip()
    items: list[str]
    if stripped.startswith("["):
        parsed = json.loads(stripped)
        if not isinstance(parsed, list) or not all(isinstance(x, str) for x in parsed):
            raise ValueError("FAMILYTREE_ALLOWED_ORIGINS JSON must be a list of origin strings.")
        items = list(parsed)
    else:
        items = [part.strip() for part in stripped.split(",") if part.strip()]
    if not items:
        raise ValueError("FAMILYTREE_ALLOWED_ORIGINS must not be empty.")
    return tuple(dict.fromkeys(normalize_origin(item) for item in items))


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    db_path: Path = Path("data/personal/personal.db")
    allowed_origins: tuple[str, ...] = DEFAULT_ALLOWED_ORIGINS

    def __post_init__(self) -> None:
        validated_host = validate_loopback_host(self.host)
        object.__setattr__(self, "host", validated_host)
        if not (1 <= self.port <= 65535):
            raise ValueError(f"Port must be between 1 and 65535, got {self.port}.")
        validated_origins = tuple(dict.fromkeys(normalize_origin(o) for o in self.allowed_origins))
        if not validated_origins:
            raise ValueError("allowed_origins must contain at least one loopback origin.")
        object.__setattr__(self, "allowed_origins", validated_origins)

    @classmethod
    def from_env(cls) -> Settings:
        host = os.getenv("FAMILYTREE_HOST", "127.0.0.1")
        port_raw = os.getenv("FAMILYTREE_PORT", "8000")
        try:
            port = int(port_raw)
        except ValueError as exc:
            raise ValueError(f"Invalid FAMILYTREE_PORT: {port_raw!r}") from exc
        db_path = Path(os.getenv("FAMILYTREE_DB_PATH", "data/personal/personal.db"))
        allowed_origins = parse_allowed_origins(os.getenv("FAMILYTREE_ALLOWED_ORIGINS"))
        return cls(
            host=host,
            port=port,
            db_path=db_path,
            allowed_origins=allowed_origins,
        )
