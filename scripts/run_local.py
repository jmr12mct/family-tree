"""One-command cross-platform local launcher for FamilyTree."""

from __future__ import annotations

import argparse
import ipaddress
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Mapping, Sequence
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_DB_PATH = Path("data") / "personal" / "personal.db"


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


def validate_host(host: str) -> str:
    cleaned = host.strip()
    if not is_loopback_host(cleaned):
        raise ValueError(
            f"Refusing non-loopback host {cleaned!r}; only loopback hosts "
            "('127.0.0.1', 'localhost', '::1') are permitted."
        )
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]
    return cleaned


def validate_port(port: int) -> int:
    if isinstance(port, bool) or not (1 <= port <= 65535):
        raise ValueError(f"Port must be between 1 and 65535, got {port}.")
    return port


def format_http_url(host: str, port: int) -> str:
    clean_host = host.strip()
    if clean_host.startswith("[") and clean_host.endswith("]"):
        clean_host = clean_host[1:-1]
    host_display = f"[{clean_host}]" if ":" in clean_host else clean_host
    return f"http://{host_display}:{port}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build (if needed) and launch FamilyTree locally on a loopback address.",
    )
    parser.add_argument(
        "--db",
        type=str,
        default=None,
        help="Optional SQLite database path override (sets FAMILYTREE_DB_PATH).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Loopback TCP port to listen on (default: 8000).",
    )
    parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="Loopback bind host: 127.0.0.1, localhost, or ::1 (default: 127.0.0.1).",
    )
    build_group = parser.add_mutually_exclusive_group()
    build_group.add_argument(
        "--rebuild",
        action="store_true",
        help="Force rebuilding frontend/dist even if index.html already exists.",
    )
    build_group.add_argument(
        "--no-build",
        action="store_true",
        help="Skip frontend build check and start the backend directly.",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Open the default web browser once the server is listening.",
    )
    return parser


def needs_frontend_build(
    dist_dir: Path,
    *,
    rebuild: bool = False,
    no_build: bool = False,
) -> bool:
    if no_build:
        return False
    if rebuild:
        return True
    return not (dist_dir / "index.html").is_file()


def resolve_npm_executable() -> str | None:
    if os.name == "nt":
        return shutil.which("npm.cmd") or shutil.which("npm")
    return shutil.which("npm")


def ensure_frontend_build(
    frontend_dir: Path,
    *,
    rebuild: bool = False,
    no_build: bool = False,
) -> bool:
    dist_dir = frontend_dir / "dist"
    if not needs_frontend_build(dist_dir, rebuild=rebuild, no_build=no_build):
        if no_build and not (dist_dir / "index.html").is_file():
            print("Note: frontend/dist/index.html not found (--no-build); serving API only.")
        return True

    if not (frontend_dir / "node_modules").is_dir():
        print(
            "Frontend dependencies are not installed (missing frontend/node_modules).\n"
            "Run:\n"
            "  cd frontend && npm install",
            file=sys.stderr,
        )
        return False

    npm_exe = resolve_npm_executable()
    if npm_exe is None:
        print(
            "Could not find 'npm' on PATH. Install Node.js/npm to build frontend/dist.",
            file=sys.stderr,
        )
        return False

    print("Building frontend/dist...")
    result = subprocess.run(
        [npm_exe, "run", "build"],
        cwd=frontend_dir,
        shell=False,
        check=False,
    )
    if result.returncode != 0:
        print(
            f"Frontend build failed with exit code {result.returncode}.",
            file=sys.stderr,
        )
        return False
    return True


def probe_ollama(
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
    timeout: float = 1.5,
) -> bool:
    url = f"{base_url.rstrip('/')}/api/tags"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(url, method="GET")
    try:
        with opener.open(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            return 200 <= int(status) < 300
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def format_ollama_status(ready: bool) -> str:
    if ready:
        return "Local Ollama ready"
    return (
        "Local Ollama not running — manual tree editing works; "
        "start Ollama separately for AI Note Import"
    )


def build_backend_env(
    base_env: Mapping[str, str],
    *,
    host: str,
    port: int,
    static_dir: Path,
    db_path: str | None = None,
) -> dict[str, str]:
    env = dict(base_env)
    env["FAMILYTREE_HOST"] = host
    env["FAMILYTREE_PORT"] = str(port)
    env["FAMILYTREE_STATIC_DIR"] = str(static_dir)
    if db_path is not None:
        env["FAMILYTREE_DB_PATH"] = str(Path(db_path).expanduser().resolve())
    return env


def _open_browser_when_ready(
    host: str,
    port: int,
    url: str,
    stop_event: threading.Event,
    timeout_seconds: float = 15.0,
) -> None:
    connect_host = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    deadline = time.monotonic() + timeout_seconds
    while not stop_event.is_set() and time.monotonic() < deadline:
        try:
            with socket.create_connection((connect_host, port), timeout=0.5):
                if not stop_event.is_set():
                    webbrowser.open(url)
                return
        except OSError:
            stop_event.wait(0.15)


def main(argv: Sequence[str] | None = None, *, repo_root: Path = REPO_ROOT) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        host = validate_host(args.host)
        port = validate_port(args.port)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    frontend_dir = repo_root / "frontend"
    dist_dir = frontend_dir / "dist"
    if not ensure_frontend_build(
        frontend_dir,
        rebuild=args.rebuild,
        no_build=args.no_build,
    ):
        return 1

    ollama_ready = probe_ollama(DEFAULT_OLLAMA_BASE_URL, timeout=1.5)
    print(format_ollama_status(ollama_ready))

    env = build_backend_env(
        os.environ,
        host=host,
        port=port,
        static_dir=dist_dir,
        db_path=args.db,
    )
    db_display = env.get("FAMILYTREE_DB_PATH") or str(repo_root / DEFAULT_DB_PATH)
    url = format_http_url(host, port)
    print(f"FamilyTree URL: {url}")
    print(f"Database: {db_display}")

    uv_exe = shutil.which("uv")
    if uv_exe is None:
        print("Could not find 'uv' on PATH. Install uv to run the backend.", file=sys.stderr)
        return 1

    stop_event = threading.Event()
    if args.open:
        opener_thread = threading.Thread(
            target=_open_browser_when_ready,
            args=(host, port, url, stop_event),
            daemon=True,
        )
        opener_thread.start()

    try:
        proc = subprocess.run(
            [uv_exe, "run", "--project", "backend", "python", "-m", "familytree.main"],
            cwd=repo_root,
            env=env,
            shell=False,
            check=False,
        )
        return proc.returncode
    except KeyboardInterrupt:
        return 0
    finally:
        stop_event.set()


if __name__ == "__main__":
    raise SystemExit(main())
