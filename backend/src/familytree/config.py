from __future__ import annotations

import ipaddress
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from familytree.errors import AppError

CRUD_MAX_BYTES: int = 256 * 1024  # 256 KiB
IMPORT_MAX_BYTES: int = 10 * 1024 * 1024  # 10 MiB

DEFAULT_ALLOWED_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)
_UNSET_ALLOWED_ORIGINS: tuple[str, ...] = ("__familytree_unset_origins__",)

DEFAULT_OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL: str = "gemma4:e4b"
DEFAULT_OLLAMA_NUM_CTX: int = 4096
DEFAULT_OLLAMA_NUM_PREDICT: int = 1024
DEFAULT_OLLAMA_TIMEOUT_SECONDS: int = 75
DEFAULT_OLLAMA_KEEP_ALIVE: str = "5m"
DEFAULT_OLLAMA_WARMUP_ON_STARTUP: bool = True
DEFAULT_LOG_DIR: Path = Path("logs")
DEFAULT_LOG_MAX_BYTES: int = 5 * 1024 * 1024  # 5 MiB
DEFAULT_LOG_BACKUP_COUNT: int = 3

_KEEP_ALIVE_RE = re.compile(r"^(0|-1|\d+(?:\.\d+)?(?:ns|us|µs|ms|s|m|h))$")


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


def validate_ollama_base_url(raw_url: str) -> str:
    cleaned = raw_url.strip()
    try:
        parsed = urlsplit(cleaned)
        port = parsed.port
    except ValueError as exc:
        raise AppError(
            "ERR_LOOPBACK_VIOLATION",
            "Ollama base URL must be a valid loopback HTTP(S) URL without credentials.",
            500,
        ) from exc

    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or bool(parsed.query)
        or bool(parsed.fragment)
        or parsed.path not in {"", "/"}
    ):
        raise AppError(
            "ERR_LOOPBACK_VIOLATION",
            "Ollama base URL must be a valid loopback HTTP(S) URL without credentials.",
            500,
        )

    hostname = (parsed.hostname or "").lower()
    if not is_loopback_host(hostname):
        raise AppError(
            "ERR_LOOPBACK_VIOLATION",
            "Ollama base URL must be a valid loopback HTTP(S) URL without credentials.",
            500,
        )

    port_part = f":{port}" if port is not None else ""
    host_display = f"[{hostname}]" if ":" in hostname else hostname
    return f"{parsed.scheme.lower()}://{host_display}{port_part}"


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


def default_allowed_origins(host: str = "127.0.0.1", port: int = 8000) -> tuple[str, ...]:
    origins = [
        *DEFAULT_ALLOWED_ORIGINS,
        f"http://127.0.0.1:{port}",
        f"http://localhost:{port}",
    ]
    normalized_host = host.strip().lower()
    if normalized_host.startswith("[") and normalized_host.endswith("]"):
        normalized_host = normalized_host[1:-1]
    if normalized_host == "::1":
        origins.append(f"http://[::1]:{port}")
    return tuple(dict.fromkeys(origins))


def parse_allowed_origins(
    raw: str | None,
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
) -> tuple[str, ...]:
    if raw is None or not raw.strip():
        return default_allowed_origins(host=host, port=port)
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


def _parse_env_int(env_name: str, default: int) -> int:
    raw = os.getenv(env_name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid integer value for {env_name}.") from exc


_TRUE_BOOL_VALUES: frozenset[str] = frozenset({"1", "true", "yes", "on"})
_FALSE_BOOL_VALUES: frozenset[str] = frozenset({"0", "false", "no", "off"})


def _parse_env_bool(env_name: str, default: bool) -> bool:
    raw = os.getenv(env_name)
    if raw is None or not raw.strip():
        return default
    normalized = raw.strip().lower()
    if normalized in _TRUE_BOOL_VALUES:
        return True
    if normalized in _FALSE_BOOL_VALUES:
        return False
    raise ValueError(
        f"Invalid boolean value for {env_name}; expected one of "
        "1/true/yes/on or 0/false/no/off."
    )


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    db_path: Path = Path("data/personal/personal.db")
    allowed_origins: tuple[str, ...] = _UNSET_ALLOWED_ORIGINS
    ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL
    ollama_model: str = DEFAULT_OLLAMA_MODEL
    ollama_num_ctx: int = DEFAULT_OLLAMA_NUM_CTX
    ollama_num_predict: int = DEFAULT_OLLAMA_NUM_PREDICT
    ollama_timeout_seconds: int = DEFAULT_OLLAMA_TIMEOUT_SECONDS
    ollama_keep_alive: str = DEFAULT_OLLAMA_KEEP_ALIVE
    ollama_warmup_on_startup: bool = DEFAULT_OLLAMA_WARMUP_ON_STARTUP
    log_dir: Path = DEFAULT_LOG_DIR
    log_max_bytes: int = DEFAULT_LOG_MAX_BYTES
    log_backup_count: int = DEFAULT_LOG_BACKUP_COUNT
    static_dir: Path | None = None

    def __post_init__(self) -> None:
        validated_host = validate_loopback_host(self.host)
        object.__setattr__(self, "host", validated_host)
        if not (1 <= self.port <= 65535):
            raise ValueError(f"Port must be between 1 and 65535, got {self.port}.")
        raw_origins = (
            default_allowed_origins(host=validated_host, port=self.port)
            if self.allowed_origins is _UNSET_ALLOWED_ORIGINS
            else self.allowed_origins
        )
        validated_origins = tuple(dict.fromkeys(normalize_origin(o) for o in raw_origins))
        if not validated_origins:
            raise ValueError("allowed_origins must contain at least one loopback origin.")
        object.__setattr__(self, "allowed_origins", validated_origins)

        validated_ollama_url = validate_ollama_base_url(self.ollama_base_url)
        object.__setattr__(self, "ollama_base_url", validated_ollama_url)

        model_trimmed = self.ollama_model.strip()
        if not model_trimmed:
            raise ValueError("ollama_model must be a non-empty model tag.")
        object.__setattr__(self, "ollama_model", model_trimmed)

        if isinstance(self.ollama_num_ctx, bool) or not (2048 <= self.ollama_num_ctx <= 8192):
            raise ValueError("ollama_num_ctx must be between 2048 and 8192.")
        if isinstance(self.ollama_num_predict, bool) or not (
            256 <= self.ollama_num_predict <= 2048
        ):
            raise ValueError("ollama_num_predict must be between 256 and 2048.")
        if isinstance(self.ollama_timeout_seconds, bool) or not (
            15 <= self.ollama_timeout_seconds <= 120
        ):
            raise ValueError("ollama_timeout_seconds must be between 15 and 120.")

        keep_alive_trimmed = self.ollama_keep_alive.strip()
        if not _KEEP_ALIVE_RE.match(keep_alive_trimmed):
            raise ValueError("ollama_keep_alive must be a valid Ollama duration string.")
        object.__setattr__(self, "ollama_keep_alive", keep_alive_trimmed)

        if not isinstance(self.ollama_warmup_on_startup, bool):
            raise ValueError("ollama_warmup_on_startup must be a boolean.")

        resolved_log_dir = (
            self.log_dir if isinstance(self.log_dir, Path) else Path(self.log_dir)
        )
        if not str(resolved_log_dir).strip():
            raise ValueError("log_dir must not be empty.")
        object.__setattr__(self, "log_dir", resolved_log_dir)

        if isinstance(self.log_max_bytes, bool) or self.log_max_bytes < 1024:
            raise ValueError("log_max_bytes must be an integer >= 1024.")
        if isinstance(self.log_backup_count, bool) or not (0 <= self.log_backup_count <= 20):
            raise ValueError("log_backup_count must be an integer between 0 and 20.")

        if self.static_dir is not None:
            if isinstance(self.static_dir, str) and not self.static_dir.strip():
                raise ValueError("static_dir must not be empty when provided.")
            resolved_static_dir = (
                self.static_dir if isinstance(self.static_dir, Path) else Path(self.static_dir)
            )
            object.__setattr__(self, "static_dir", resolved_static_dir)

    @classmethod
    def from_env(cls) -> Settings:
        host = os.getenv("FAMILYTREE_HOST", "127.0.0.1")
        port_raw = os.getenv("FAMILYTREE_PORT", "8000")
        try:
            port = int(port_raw)
        except ValueError as exc:
            raise ValueError(f"Invalid FAMILYTREE_PORT: {port_raw!r}") from exc
        db_path = Path(os.getenv("FAMILYTREE_DB_PATH", "data/personal/personal.db"))
        allowed_origins = parse_allowed_origins(
            os.getenv("FAMILYTREE_ALLOWED_ORIGINS"),
            host=host,
            port=port,
        )

        ollama_base_url = os.getenv("FAMILYTREE_OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)
        ollama_model = os.getenv("FAMILYTREE_OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
        ollama_num_ctx = _parse_env_int("FAMILYTREE_OLLAMA_NUM_CTX", DEFAULT_OLLAMA_NUM_CTX)
        ollama_num_predict = _parse_env_int(
            "FAMILYTREE_OLLAMA_NUM_PREDICT", DEFAULT_OLLAMA_NUM_PREDICT
        )
        ollama_timeout_seconds = _parse_env_int(
            "FAMILYTREE_OLLAMA_TIMEOUT_SECONDS", DEFAULT_OLLAMA_TIMEOUT_SECONDS
        )
        ollama_keep_alive = os.getenv("FAMILYTREE_OLLAMA_KEEP_ALIVE", DEFAULT_OLLAMA_KEEP_ALIVE)
        ollama_warmup_on_startup = _parse_env_bool(
            "FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP", DEFAULT_OLLAMA_WARMUP_ON_STARTUP
        )
        log_dir = Path(os.getenv("FAMILYTREE_LOG_DIR", str(DEFAULT_LOG_DIR)))
        log_max_bytes = _parse_env_int("FAMILYTREE_LOG_MAX_BYTES", DEFAULT_LOG_MAX_BYTES)
        log_backup_count = _parse_env_int(
            "FAMILYTREE_LOG_BACKUP_COUNT", DEFAULT_LOG_BACKUP_COUNT
        )
        raw_static_dir = os.getenv("FAMILYTREE_STATIC_DIR")
        static_dir = (
            Path(raw_static_dir.strip())
            if raw_static_dir is not None and raw_static_dir.strip()
            else None
        )

        return cls(
            host=host,
            port=port,
            db_path=db_path,
            allowed_origins=allowed_origins,
            ollama_base_url=ollama_base_url,
            ollama_model=ollama_model,
            ollama_num_ctx=ollama_num_ctx,
            ollama_num_predict=ollama_num_predict,
            ollama_timeout_seconds=ollama_timeout_seconds,
            ollama_keep_alive=ollama_keep_alive,
            ollama_warmup_on_startup=ollama_warmup_on_startup,
            log_dir=log_dir,
            log_max_bytes=log_max_bytes,
            log_backup_count=log_backup_count,
            static_dir=static_dir,
        )
