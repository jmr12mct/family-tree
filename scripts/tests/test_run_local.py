"""Unit tests for scripts/run_local.py."""

from __future__ import annotations

import sys
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import run_local  # noqa: E402  # pyright: ignore[reportMissingImports]


def test_parse_args_defaults_and_flags() -> None:
    parser = run_local.build_parser()

    defaults = parser.parse_args([])
    assert defaults.db is None
    assert defaults.port == 8000
    assert defaults.host == "127.0.0.1"
    assert defaults.rebuild is False
    assert defaults.no_build is False
    assert defaults.open is False

    custom = parser.parse_args(
        ["--db", "custom.db", "--port", "8080", "--host", "localhost", "--rebuild", "--open"]
    )
    assert custom.db == "custom.db"
    assert custom.port == 8080
    assert custom.host == "localhost"
    assert custom.rebuild is True
    assert custom.no_build is False
    assert custom.open is True

    with pytest.raises(SystemExit):
        parser.parse_args(["--rebuild", "--no-build"])


def test_rejects_non_loopback_hosts_and_invalid_ports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for ok_host in ("127.0.0.1", "localhost", "::1", "[::1]"):
        assert run_local.is_loopback_host(ok_host) is True

    for bad_host in ("0.0.0.0", "::", "192.168.1.50", "example.com", ""):
        assert run_local.is_loopback_host(bad_host) is False
        rc = run_local.main(["--host", bad_host, "--no-build"], repo_root=tmp_path)
        assert rc == 2
        assert "non-loopback" in capsys.readouterr().err.lower()

    for bad_port in ("0", "65536", "-1"):
        rc = run_local.main(["--port", bad_port, "--no-build"], repo_root=tmp_path)
        assert rc == 2
        assert "port" in capsys.readouterr().err.lower()


def test_build_needed_detection_and_node_modules_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    frontend_dir = tmp_path / "frontend"
    dist_dir = frontend_dir / "dist"

    assert run_local.needs_frontend_build(dist_dir) is True
    assert run_local.needs_frontend_build(dist_dir, no_build=True) is False

    dist_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    assert run_local.needs_frontend_build(dist_dir) is False
    assert run_local.needs_frontend_build(dist_dir, rebuild=True) is True
    assert run_local.needs_frontend_build(dist_dir, rebuild=True, no_build=True) is False

    # Missing node_modules exits cleanly with npm install instructions and does not invoke npm.
    with patch.object(run_local.subprocess, "run") as mock_run:
        ok = run_local.ensure_frontend_build(frontend_dir, rebuild=True)
    assert ok is False
    mock_run.assert_not_called()
    assert "cd frontend && npm install" in capsys.readouterr().err

    # Present node_modules runs npm run build with shell=False.
    (frontend_dir / "node_modules").mkdir()
    with (
        patch.object(run_local, "resolve_npm_executable", return_value="/usr/bin/npm"),
        patch.object(
            run_local.subprocess, "run", return_value=SimpleNamespace(returncode=0)
        ) as mock_run,
    ):
        ok_built = run_local.ensure_frontend_build(frontend_dir, rebuild=True)
    assert ok_built is True
    mock_run.assert_called_once_with(
        ["/usr/bin/npm", "run", "build"],
        cwd=frontend_dir,
        shell=False,
        check=False,
    )


def test_probe_ollama_mocked_and_never_spawns_ollama(tmp_path: Path) -> None:
    class _OkResp:
        status = 200

        def __enter__(self) -> _OkResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    captured_urls: list[str] = []

    class _FakeOpener:
        def open(self, req: object, timeout: float = 0.0) -> _OkResp:
            captured_urls.append(getattr(req, "full_url", ""))
            assert timeout == 1.5
            return _OkResp()

    with patch.object(
        run_local.urllib.request, "build_opener", return_value=_FakeOpener()
    ) as mock_opener:
        assert run_local.probe_ollama() is True
    assert captured_urls == ["http://127.0.0.1:11434/api/tags"]
    assert isinstance(mock_opener.call_args.args[0], run_local.urllib.request.ProxyHandler)
    assert mock_opener.call_args.args[0].proxies == {}

    class _FailOpener:
        def open(self, req: object, timeout: float = 0.0) -> object:
            raise urllib.error.URLError("connection refused")

    with patch.object(run_local.urllib.request, "build_opener", return_value=_FailOpener()):
        assert run_local.probe_ollama() is False

    # Full main() invocation with --no-build never spawns ollama serve and passes expected env.
    (tmp_path / "frontend" / "dist").mkdir(parents=True)
    (tmp_path / "frontend" / "dist" / "index.html").write_text("<html></html>", encoding="utf-8")
    db_override = tmp_path / "custom.db"

    with (
        patch.object(run_local, "probe_ollama", return_value=False),
        patch.object(run_local.shutil, "which", return_value="uv"),
        patch.object(
            run_local.subprocess, "run", return_value=SimpleNamespace(returncode=0)
        ) as mock_run,
    ):
        rc = run_local.main(
            ["--no-build", "--port", "8123", "--host", "localhost", "--db", str(db_override)],
            repo_root=tmp_path,
        )

    assert rc == 0
    mock_run.assert_called_once()
    cmd = mock_run.call_args.args[0]
    assert cmd == ["uv", "run", "--project", "backend", "python", "-m", "familytree.main"]
    assert all("ollama" not in str(part).lower() for part in cmd)
    passed_env = mock_run.call_args.kwargs["env"]
    assert passed_env["FAMILYTREE_HOST"] == "localhost"
    assert passed_env["FAMILYTREE_PORT"] == "8123"
    assert passed_env["FAMILYTREE_STATIC_DIR"] == str(tmp_path / "frontend" / "dist")
    assert passed_env["FAMILYTREE_DB_PATH"] == str(db_override.resolve())
