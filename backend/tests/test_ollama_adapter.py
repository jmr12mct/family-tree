from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import BaseModel, ConfigDict, Field

from familytree.config import Settings, validate_ollama_base_url
from familytree.errors import AppError
from familytree.ingestion.schemas import Stage1Extraction
from familytree.llm import AdapterCallFailedError, OllamaAdapter


class _SimpleSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    count: int = Field(ge=0)


def test_validate_ollama_base_url_and_settings_bounds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert validate_ollama_base_url("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    assert validate_ollama_base_url("http://localhost:11434") == "http://localhost:11434"
    assert validate_ollama_base_url("https://[::1]:11434") == "https://[::1]:11434"

    bad_urls = [
        "http://192.168.1.20:11434",
        "https://api.example.com",
        "ftp://127.0.0.1:11434",
        "http://secretuser:secretpass@127.0.0.1:11434",
        "http://127.0.0.1:11434/api",
        "http://127.0.0.1:11434?x=1",
        "http://127.0.0.1:11434#frag",
        "http://[::1",
        "",
    ]
    for bad in bad_urls:
        with pytest.raises(AppError) as exc_info:
            validate_ollama_base_url(bad)
        assert exc_info.value.code == "ERR_LOOPBACK_VIOLATION"
        assert exc_info.value.status_code == 500
        assert "secretuser" not in exc_info.value.message
        assert "secretpass" not in exc_info.value.message
        assert "api.example.com" not in exc_info.value.message

    # Backward-compatible M1 Settings signature
    s_default = Settings(db_path=tmp_path / "m1.db")
    assert s_default.ollama_base_url == "http://127.0.0.1:11434"
    assert s_default.ollama_num_ctx == 4096

    with pytest.raises(ValueError):
        Settings(db_path=tmp_path / "bad.db", ollama_num_ctx=1024)
    with pytest.raises(ValueError):
        Settings(db_path=tmp_path / "bad.db", ollama_num_predict=64)
    with pytest.raises(ValueError):
        Settings(db_path=tmp_path / "bad.db", ollama_timeout_seconds=5)
    with pytest.raises(ValueError):
        Settings(db_path=tmp_path / "bad.db", ollama_keep_alive="forever")

    monkeypatch.setenv("FAMILYTREE_OLLAMA_BASE_URL", "http://localhost:11434")
    monkeypatch.setenv("FAMILYTREE_OLLAMA_MODEL", "qwen3.5:4b")
    monkeypatch.setenv("FAMILYTREE_OLLAMA_NUM_CTX", "4096")
    monkeypatch.setenv("FAMILYTREE_OLLAMA_NUM_PREDICT", "512")
    monkeypatch.setenv("FAMILYTREE_OLLAMA_TIMEOUT_SECONDS", "45")
    monkeypatch.setenv("FAMILYTREE_OLLAMA_KEEP_ALIVE", "0")
    monkeypatch.setenv("FAMILYTREE_LOG_DIR", str(tmp_path / "logs"))
    s_env = Settings.from_env()
    assert s_env.ollama_base_url == "http://localhost:11434"
    assert s_env.ollama_model == "qwen3.5:4b"
    assert s_env.ollama_num_predict == 512
    assert s_env.ollama_timeout_seconds == 45
    assert s_env.ollama_keep_alive == "0"
    assert s_env.log_dir == tmp_path / "logs"


def test_check_status_states_and_vram_offload(tmp_path: Path) -> None:
    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "status.db", ollama_model="gemma4:e4b")

        # 1. Offline Ollama
        def offline_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Connection refused", request=request)

        offline_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(offline_handler))
        status_off = await offline_adapter.check_status()
        assert status_off.ollamaReachable is False
        assert status_off.modelAvailable is False
        assert status_off.modelLoaded is False
        assert "Start Ollama" in status_off.guidance

        # 2. Online, model missing
        def missing_handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "other:latest"}]})
            if request.url.path == "/api/ps":
                return httpx.Response(200, json={"models": []})
            return httpx.Response(404)

        missing_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(missing_handler))
        status_missing = await missing_adapter.check_status()
        assert status_missing.ollamaReachable is True
        assert status_missing.modelAvailable is False
        assert "ollama pull gemma4:e4b" in status_missing.guidance

        # 3. Online, partial RAM offload in /api/ps
        def offload_handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            if request.url.path == "/api/ps":
                return httpx.Response(
                    200,
                    json={
                        "models": [
                            {
                                "name": "gemma4:e4b",
                                "size": 5_000_000_000,
                                "size_vram": 3_500_000_000,
                            }
                        ]
                    },
                )
            return httpx.Response(404)

        offload_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(offload_handler))
        status_offload = await offload_adapter.check_status()
        assert status_offload.ollamaReachable is True
        assert status_offload.modelAvailable is True
        assert status_offload.modelLoaded is True
        assert status_offload.vramFullyResident is False
        assert status_offload.sizeBytes == 5_000_000_000
        assert status_offload.sizeVramBytes == 3_500_000_000
        assert [w.code for w in status_offload.warnings] == ["WARN_VRAM_OFFLOAD"]

        # 4. Online, /api/ps returns malformed/bool values -> degrades cleanly
        def bad_ps_handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            if request.url.path == "/api/ps":
                return httpx.Response(
                    200,
                    json={"models": [{"name": "gemma4:e4b", "size": True, "size_vram": 123}]},
                )
            return httpx.Response(404)

        bad_ps_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(bad_ps_handler))
        status_bad_ps = await bad_ps_adapter.check_status()
        assert status_bad_ps.ollamaReachable is True
        assert status_bad_ps.modelAvailable is True
        assert status_bad_ps.modelLoaded is False
        assert status_bad_ps.vramFullyResident is None
        assert status_bad_ps.warnings == []

        # 5. Model without explicit tag matches :latest
        untagged_settings = Settings(db_path=tmp_path / "untagged.db", ollama_model="gemma4")
        untagged_adapter = OllamaAdapter(
            untagged_settings,
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, json={"models": [{"model": "gemma4:latest"}]})
                if req.url.path == "/api/tags"
                else httpx.Response(200, json={"models": []})
            ),
        )
        status_untagged = await untagged_adapter.check_status()
        assert status_untagged.modelAvailable is True

    asyncio.run(_run())


def test_extract_structured_strips_think_and_fences_and_sends_controls(
    tmp_path: Path,
) -> None:
    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "ok.db")
        captured_payloads: list[dict[str, Any]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/api/chat"
            captured_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(
                200,
                json={
                    "prompt_eval_count": 120,
                    "eval_count": 45,
                    "message": {
                        "role": "assistant",
                        "content": (
                            "<think>Reasoning about note</think>\n"
                            "```json\n"
                            '{"name": "Anand", "count": 2}\n'
                            "```\n"
                            "<think>trailing unclosed"
                        ),
                    },
                },
            )

        adapter = OllamaAdapter(settings, transport=httpx.MockTransport(handler))
        result = await adapter.extract_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SimpleSchema,
        )

        assert result.parsed == _SimpleSchema(name="Anand", count=2)
        assert result.metrics.schemaValid is True
        assert result.metrics.retryTriggered is False
        assert result.metrics.errorType == "none"
        assert result.metrics.promptTokens == 120
        assert result.metrics.completionTokens == 45

        sent = captured_payloads[0]
        assert sent["model"] == "gemma4:e4b"
        assert sent["stream"] is False
        assert sent["think"] is False
        assert sent["keep_alive"] == "5m"
        assert sent["options"] == {"temperature": 0, "num_ctx": 4096, "num_predict": 2048}
        assert sent["format"] == _SimpleSchema.model_json_schema()

    asyncio.run(_run())


def test_sanitize_ollama_format_schema_adds_ref_patterns() -> None:
    from familytree.ingestion.schemas import Stage1Extraction
    from familytree.llm.ollama_adapter import _sanitize_ollama_format_schema

    sanitized = _sanitize_ollama_format_schema(Stage1Extraction.model_json_schema())
    defs = sanitized["$defs"]
    assert defs["ExtractedPerson"]["properties"]["tempId"]["pattern"] == "^p[1-9][0-9]*$"
    claim_props = defs["ExtractedClaim"]["properties"]
    assert claim_props["subjectRef"]["pattern"] == "^(ANCHOR|p[1-9][0-9]*)$"
    assert claim_props["objectRef"]["pattern"] == "^(ANCHOR|p[1-9][0-9]*)$"


def test_extract_structured_same_model_retry_recovery_and_pii_safety(
    tmp_path: Path,
) -> None:
    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "retry.db")
        canary = "CanarySecretPersonName"
        calls: list[dict[str, Any]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            calls.append(body)
            if len(calls) == 1:
                return httpx.Response(
                    200,
                    json={
                        "prompt_eval_count": 100,
                        "eval_count": 25,
                        "message": {
                            "role": "assistant",
                            "content": json.dumps({"name": canary, "count": "not_an_int"}),
                        },
                    },
                )
            return httpx.Response(
                200,
                json={
                    "prompt_eval_count": 140,
                    "eval_count": 30,
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({"name": "Arun", "count": 1}),
                    },
                },
            )

        adapter = OllamaAdapter(settings, transport=httpx.MockTransport(handler))
        res = await adapter.extract_structured(
            system_prompt="sys",
            user_prompt="<USER_NOTE>Arun</USER_NOTE>",
            response_model=_SimpleSchema,
        )
        assert len(calls) == 2
        assert res.parsed == _SimpleSchema(name="Arun", count=1)
        assert res.metrics.retryTriggered is True
        assert res.metrics.schemaValid is True
        assert res.metrics.promptTokens == 240
        assert res.metrics.completionTokens == 55
        # Attempt 2 corrective message must not echo Canary raw output from Attempt 1
        retry_msg = calls[1]["messages"][-1]["content"]
        assert canary not in retry_msg
        assert "count" in retry_msg

    asyncio.run(_run())


def test_extract_structured_retry_exhaustion_and_error_paths(tmp_path: Path) -> None:
    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "fail.db")
        canary = "CanaryLeakTrap999"

        # 1. Schema retry exhaustion -> 502 ERR_LLM_SCHEMA_FAILED without canary leak
        def bad_json_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "prompt_eval_count": 50,
                    "eval_count": 10,
                    "message": {"role": "assistant", "content": f"{{broken {canary}"},
                },
            )

        bad_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(bad_json_handler))
        with pytest.raises(AdapterCallFailedError) as exc_502:
            await bad_adapter.extract_structured(
                system_prompt="sys",
                user_prompt="usr",
                response_model=Stage1Extraction,
            )
        assert exc_502.value.code == "ERR_LLM_SCHEMA_FAILED"
        assert exc_502.value.status_code == 502
        assert exc_502.value.metrics.retryTriggered is True
        assert exc_502.value.metrics.schemaValid is False
        assert exc_502.value.metrics.errorType == "schema_validation"
        assert canary not in exc_502.value.message
        assert canary not in json.dumps([d.model_dump() for d in exc_502.value.details])

        # 2. Timeout -> 503 ERR_OLLAMA_UNAVAILABLE (timeout)
        def timeout_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        timeout_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(timeout_handler))
        with pytest.raises(AdapterCallFailedError) as exc_timeout:
            await timeout_adapter.extract_structured(
                system_prompt="sys", user_prompt="usr", response_model=_SimpleSchema
            )
        assert exc_timeout.value.code == "ERR_OLLAMA_UNAVAILABLE"
        assert exc_timeout.value.status_code == 503
        assert exc_timeout.value.metrics.errorType == "timeout"

        # 3. 3xx redirect -> 500 ERR_LOOPBACK_VIOLATION
        def redirect_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"Location": "https://evil.example/leak"})

        redir_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(redirect_handler))
        with pytest.raises(AdapterCallFailedError) as exc_redir:
            await redir_adapter.extract_structured(
                system_prompt="sys", user_prompt="usr", response_model=_SimpleSchema
            )
        assert exc_redir.value.code == "ERR_LOOPBACK_VIOLATION"
        assert exc_redir.value.status_code == 500
        assert exc_redir.value.metrics.errorType == "loopback_violation"

        # 4. Mutated non-loopback URL makes zero network requests
        called = False

        def should_not_run(request: httpx.Request) -> httpx.Response:
            nonlocal called
            called = True
            return httpx.Response(200)

        mutated_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(should_not_run))
        mutated_adapter._base_url = "https://remote.example:11434"
        with pytest.raises(AdapterCallFailedError) as exc_loop:
            await mutated_adapter.extract_structured(
                system_prompt="sys", user_prompt="usr", response_model=_SimpleSchema
            )
        assert called is False
        assert exc_loop.value.code == "ERR_LOOPBACK_VIOLATION"
        assert exc_loop.value.metrics.errorType == "loopback_violation"

    asyncio.run(_run())


def test_extract_structured_single_flight_lock_returns_429(tmp_path: Path) -> None:
    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "busy.db")
        entered = asyncio.Event()
        release = asyncio.Event()

        async def slow_handler(request: httpx.Request) -> httpx.Response:
            entered.set()
            await release.wait()
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": '{"name":"Meena","count":1}'}},
            )

        adapter = OllamaAdapter(settings, transport=httpx.MockTransport(slow_handler))
        first_task = asyncio.create_task(
            adapter.extract_structured(
                system_prompt="sys", user_prompt="usr", response_model=_SimpleSchema
            )
        )
        await entered.wait()

        with pytest.raises(AdapterCallFailedError) as exc_busy:
            await adapter.extract_structured(
                system_prompt="sys", user_prompt="usr", response_model=_SimpleSchema
            )
        assert exc_busy.value.code == "ERR_INGESTION_BUSY"
        assert exc_busy.value.status_code == 429
        assert exc_busy.value.metrics.errorType == "busy"

        release.set()
        res = await first_task
        assert res.parsed == _SimpleSchema(name="Meena", count=1)

    asyncio.run(_run())


def test_extract_structured_strips_grammar_breaking_max_bounds_for_stage1(
    tmp_path: Path,
) -> None:
    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "stage1.db")
        captured: list[dict[str, Any]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": '{"people": [], "claims": [], "ambiguityNotes": []}',
                    }
                },
            )

        adapter = OllamaAdapter(settings, transport=httpx.MockTransport(handler))
        res = await adapter.extract_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=Stage1Extraction,
        )
        assert res.parsed == Stage1Extraction(people=[], claims=[], ambiguityNotes=[])
        sent_schema_text = json.dumps(captured[0]["format"])
        assert '"maxLength"' not in sent_schema_text
        assert '"maxItems"' not in sent_schema_text

    asyncio.run(_run())


def test_settings_warmup_on_startup_env_parsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s_default = Settings(db_path=tmp_path / "warmup_default.db")
    assert s_default.ollama_warmup_on_startup is True

    monkeypatch.delenv("FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP", raising=False)
    assert Settings.from_env().ollama_warmup_on_startup is True

    for raw in ("1", "true", "TRUE", " yes ", "On"):
        monkeypatch.setenv("FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP", raw)
        assert Settings.from_env().ollama_warmup_on_startup is True

    for raw in ("0", "false", "FALSE", " no ", "Off"):
        monkeypatch.setenv("FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP", raw)
        assert Settings.from_env().ollama_warmup_on_startup is False

    for invalid in ("maybe", "2", "y", "n"):
        monkeypatch.setenv("FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP", invalid)
        with pytest.raises(ValueError, match="FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP"):
            Settings.from_env()

    with pytest.raises(ValueError, match="ollama_warmup_on_startup"):
        Settings(db_path=tmp_path / "bad_bool.db", ollama_warmup_on_startup=1)  # type: ignore[arg-type]


def test_warmup_lifecycle_inflight_completion_idempotency_and_lock(tmp_path: Path) -> None:
    async def _run() -> None:
        settings = Settings(
            db_path=tmp_path / "warmup.db",
            ollama_model="gemma4:e4b",
            ollama_keep_alive="5m",
            ollama_timeout_seconds=60,
        )
        preload_started = asyncio.Event()
        preload_release = asyncio.Event()
        model_loaded = False
        chat_calls: list[dict[str, Any]] = []
        probe_timeouts: list[tuple[str, float]] = []

        async def handler(request: httpx.Request) -> httpx.Response:
            timeout_ext = request.extensions.get("timeout", {})
            if isinstance(timeout_ext, dict) and isinstance(timeout_ext.get("read"), (int, float)):
                probe_timeouts.append((request.url.path, float(timeout_ext["read"])))

            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            if request.url.path == "/api/ps":
                models = (
                    [{"name": "gemma4:e4b", "size": 5_000, "size_vram": 5_000}]
                    if model_loaded
                    else []
                )
                return httpx.Response(200, json={"models": models})
            if request.url.path == "/api/chat":
                chat_calls.append(json.loads(request.content.decode("utf-8")))
                preload_started.set()
                await preload_release.wait()
                return httpx.Response(200, json={"done": True})
            return httpx.Response(404)

        adapter = OllamaAdapter(settings, transport=httpx.MockTransport(handler))
        adapter.start_warmup()
        first_task = adapter._warmup_task  # noqa: SLF001
        assert first_task is not None

        # Calling start_warmup again while active must be a no-op.
        adapter.start_warmup()
        assert adapter._warmup_task is first_task  # noqa: SLF001

        await asyncio.wait_for(preload_started.wait(), timeout=2.0)

        # While preload is in flight, check_status reports warmingUp=True without blocking.
        status_warming = await adapter.check_status()
        assert status_warming.ollamaReachable is True
        assert status_warming.modelAvailable is True
        assert status_warming.modelLoaded is False
        assert status_warming.warmingUp is True
        assert "Warming up local AI model" in status_warming.guidance

        # Preload holds single-flight lock so extraction fails fast with 429 busy.
        with pytest.raises(AdapterCallFailedError) as exc_busy:
            await adapter.extract_structured(
                system_prompt="sys", user_prompt="usr", response_model=_SimpleSchema
            )
        assert exc_busy.value.code == "ERR_INGESTION_BUSY"
        assert exc_busy.value.status_code == 429

        assert chat_calls == [
            {
                "model": "gemma4:e4b",
                "messages": [],
                "keep_alive": "5m",
                "options": {"num_ctx": settings.ollama_num_ctx},
            }
        ]

        # Finish preload and confirm state clears cleanly.
        model_loaded = True
        preload_release.set()
        await asyncio.wait_for(first_task, timeout=2.0)

        status_ready = await adapter.check_status()
        assert status_ready.warmingUp is False
        assert status_ready.modelLoaded is True
        assert status_ready.vramFullyResident is True
        assert adapter._warming_up is False  # noqa: SLF001

        # Verify probe timeouts are bounded (3s for warm-up probes, 5s for check_status).
        warmup_tag_timeout = next(t for p, t in probe_timeouts if p == "/api/tags")
        assert warmup_tag_timeout == 3.0
        assert all(t <= 5.0 for p, t in probe_timeouts if p in {"/api/tags", "/api/ps"})
        assert next(t for p, t in probe_timeouts if p == "/api/chat") == 60.0

    asyncio.run(_run())


def test_warmup_skips_when_offline_missing_loaded_or_locked(tmp_path: Path) -> None:
    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "skip.db", ollama_model="gemma4:e4b")

        async def _check_skipped(handler: Any, *, hold_lock: bool = False) -> None:
            chat_count = 0

            def wrapped(request: httpx.Request) -> httpx.Response:
                nonlocal chat_count
                if request.url.path == "/api/chat":
                    chat_count += 1
                return handler(request)

            adapter = OllamaAdapter(settings, transport=httpx.MockTransport(wrapped))
            if hold_lock:
                await adapter._lock.acquire()  # noqa: SLF001
            try:
                adapter.start_warmup()
                assert adapter._warmup_task is not None  # noqa: SLF001
                await asyncio.wait_for(adapter._warmup_task, timeout=2.0)  # noqa: SLF001
                assert chat_count == 0
                assert adapter._warming_up is False  # noqa: SLF001
            finally:
                if hold_lock:
                    adapter._lock.release()  # noqa: SLF001

        # 1. Offline
        def offline(req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=req)

        await _check_skipped(offline)

        # 2. Missing model
        def missing(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "other:latest"}]})
            return httpx.Response(200, json={"models": []})

        await _check_skipped(missing)

        # 3. Already loaded
        def loaded(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            return httpx.Response(
                200,
                json={"models": [{"name": "gemma4:e4b", "size": 4_000, "size_vram": 4_000}]},
            )

        await _check_skipped(loaded)

        # 4. Lock already held by extraction
        def ready_unloaded(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            return httpx.Response(200, json={"models": []})

        await _check_skipped(ready_unloaded, hold_lock=True)

        # 5. Non-loopback URL makes zero outbound requests
        outbound = 0

        def should_not_call(req: httpx.Request) -> httpx.Response:
            nonlocal outbound
            outbound += 1
            return httpx.Response(200)

        mutated = OllamaAdapter(settings, transport=httpx.MockTransport(should_not_call))
        mutated._base_url = "https://remote.example:11434"  # noqa: SLF001
        mutated.start_warmup()
        assert mutated._warmup_task is not None  # noqa: SLF001
        await asyncio.wait_for(mutated._warmup_task, timeout=2.0)  # noqa: SLF001
        assert outbound == 0
        assert mutated._warming_up is False  # noqa: SLF001

    asyncio.run(_run())


def test_warmup_errors_clear_state_without_retry_and_cancel_cleans_up(
    tmp_path: Path,
) -> None:
    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "err.db", ollama_model="gemma4:e4b")

        # 1. HTTP 500 -> single /api/chat attempt, clears warmingUp cleanly
        calls_500 = 0

        def error_500_handler(req: httpx.Request) -> httpx.Response:
            nonlocal calls_500
            if req.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            if req.url.path == "/api/ps":
                return httpx.Response(200, json={"models": []})
            calls_500 += 1
            return httpx.Response(500, json={"error": "boom"})

        adapter_500 = OllamaAdapter(settings, transport=httpx.MockTransport(error_500_handler))
        adapter_500.start_warmup()
        assert adapter_500._warmup_task is not None  # noqa: SLF001
        await asyncio.wait_for(adapter_500._warmup_task, timeout=2.0)  # noqa: SLF001
        assert calls_500 == 1
        assert adapter_500._warming_up is False  # noqa: SLF001

        # 2. Timeout -> single /api/chat attempt, clears warmingUp cleanly
        calls_timeout = 0

        def timeout_handler(req: httpx.Request) -> httpx.Response:
            nonlocal calls_timeout
            if req.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            if req.url.path == "/api/ps":
                return httpx.Response(200, json={"models": []})
            calls_timeout += 1
            raise httpx.ReadTimeout("preload timed out", request=req)

        adapter_timeout = OllamaAdapter(
            settings, transport=httpx.MockTransport(timeout_handler)
        )
        adapter_timeout.start_warmup()
        assert adapter_timeout._warmup_task is not None  # noqa: SLF001
        await asyncio.wait_for(adapter_timeout._warmup_task, timeout=2.0)  # noqa: SLF001
        assert calls_timeout == 1
        assert adapter_timeout._warming_up is False  # noqa: SLF001

        # 3. cancel_warmup mid-flight cancels task and resets warmingUp
        started = asyncio.Event()
        never_set = asyncio.Event()

        async def hang_handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            if req.url.path == "/api/ps":
                return httpx.Response(200, json={"models": []})
            started.set()
            await never_set.wait()
            return httpx.Response(200, json={"done": True})

        adapter_cancel = OllamaAdapter(settings, transport=httpx.MockTransport(hang_handler))
        adapter_cancel.start_warmup()
        await asyncio.wait_for(started.wait(), timeout=2.0)
        assert adapter_cancel._warming_up is True  # noqa: SLF001

        await adapter_cancel.cancel_warmup()
        assert adapter_cancel._warmup_task is None  # noqa: SLF001
        assert adapter_cancel._warming_up is False  # noqa: SLF001
        assert adapter_cancel._lock.locked() is False  # noqa: SLF001

    asyncio.run(_run())


def test_extract_structured_propagates_prompt_version_all_paths(tmp_path: Path) -> None:
    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "pv.db")

        # 1. Default prompt_version -> "unknown"; explicit prompt_version -> propagated
        def ok_handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": '{"name":"Arun","count":1}'}},
            )

        ok_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(ok_handler))
        default_res = await ok_adapter.extract_structured(
            system_prompt="sys", user_prompt="usr", response_model=_SimpleSchema
        )
        assert default_res.metrics.promptVersion == "unknown"

        explicit_res = await ok_adapter.extract_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SimpleSchema,
            prompt_version="stage1-v1.0.0",
        )
        assert explicit_res.metrics.promptVersion == "stage1-v1.0.0"

        # 2. Retry recovery preserves prompt_version
        attempts = 0

        def retry_ok_handler(_req: httpx.Request) -> httpx.Response:
            nonlocal attempts
            attempts += 1
            content = (
                '{"name":"Arun","count":"bad"}'
                if attempts == 1
                else '{"name":"Arun","count":2}'
            )
            return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

        retry_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(retry_ok_handler))
        retry_res = await retry_adapter.extract_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=_SimpleSchema,
            prompt_version="stage1-v1.2.3",
        )
        assert retry_res.metrics.retryTriggered is True
        assert retry_res.metrics.promptVersion == "stage1-v1.2.3"

        # 3. Busy (429) early return preserves prompt_version
        entered = asyncio.Event()
        release = asyncio.Event()

        async def slow_handler(_req: httpx.Request) -> httpx.Response:
            entered.set()
            await release.wait()
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": '{"name":"Meena","count":1}'}},
            )

        busy_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(slow_handler))
        first = asyncio.create_task(
            busy_adapter.extract_structured(
                system_prompt="sys",
                user_prompt="usr",
                response_model=_SimpleSchema,
                prompt_version="stage1-v9.9.9",
            )
        )
        await entered.wait()
        with pytest.raises(AdapterCallFailedError) as busy_exc:
            await busy_adapter.extract_structured(
                system_prompt="sys",
                user_prompt="usr",
                response_model=_SimpleSchema,
                prompt_version="stage1-v2.0.0",
            )
        assert busy_exc.value.metrics.errorType == "busy"
        assert busy_exc.value.metrics.promptVersion == "stage1-v2.0.0"
        release.set()
        assert (await first).metrics.promptVersion == "stage1-v9.9.9"

        # 4. Timeout (503) preserves prompt_version
        def timeout_handler(req: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=req)

        timeout_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(timeout_handler))
        with pytest.raises(AdapterCallFailedError) as timeout_exc:
            await timeout_adapter.extract_structured(
                system_prompt="sys",
                user_prompt="usr",
                response_model=_SimpleSchema,
                prompt_version="stage1-v1.0.1",
            )
        assert timeout_exc.value.metrics.errorType == "timeout"
        assert timeout_exc.value.metrics.promptVersion == "stage1-v1.0.1"

        # 5. Schema failure after retry (502) preserves prompt_version
        def bad_schema_handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"message": {"role": "assistant", "content": "{bad"}})

        bad_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(bad_schema_handler))
        with pytest.raises(AdapterCallFailedError) as schema_exc:
            await bad_adapter.extract_structured(
                system_prompt="sys",
                user_prompt="usr",
                response_model=_SimpleSchema,
                prompt_version="stage1-v1.0.2",
            )
        assert schema_exc.value.metrics.errorType == "schema_validation"
        assert schema_exc.value.metrics.promptVersion == "stage1-v1.0.2"

        # 6. Loopback violation (3xx redirect & mutated URL) preserves prompt_version
        def redirect_handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"Location": "https://evil.example/"})

        redir_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(redirect_handler))
        with pytest.raises(AdapterCallFailedError) as redir_exc:
            await redir_adapter.extract_structured(
                system_prompt="sys",
                user_prompt="usr",
                response_model=_SimpleSchema,
                prompt_version="stage1-v1.0.3",
            )
        assert redir_exc.value.metrics.errorType == "loopback_violation"
        assert redir_exc.value.metrics.promptVersion == "stage1-v1.0.3"

        mutated_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(ok_handler))
        mutated_adapter._base_url = "https://remote.example:11434"  # noqa: SLF001
        with pytest.raises(AdapterCallFailedError) as mut_exc:
            await mutated_adapter.extract_structured(
                system_prompt="sys",
                user_prompt="usr",
                response_model=_SimpleSchema,
                prompt_version="stage1-v1.0.4",
            )
        assert mut_exc.value.metrics.errorType == "loopback_violation"
        assert mut_exc.value.metrics.promptVersion == "stage1-v1.0.4"

    asyncio.run(_run())


def test_check_status_shares_single_probe_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import familytree.llm.ollama_adapter as adapter_mod

    monkeypatch.setattr(adapter_mod, "_STATUS_PROBE_TIMEOUT_SECONDS", 0.35)

    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "status_deadline.db", ollama_model="gemma4:e4b")
        seen_read_timeouts: dict[str, float] = {}

        async def slow_handler(request: httpx.Request) -> httpx.Response:
            timeout_ext = request.extensions.get("timeout", {})
            if isinstance(timeout_ext, dict) and isinstance(timeout_ext.get("read"), (int, float)):
                seen_read_timeouts[request.url.path] = float(timeout_ext["read"])
            if request.url.path == "/api/tags":
                await asyncio.sleep(0.18)
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            if request.url.path == "/api/ps":
                await asyncio.sleep(1.0)
                return httpx.Response(
                    200,
                    json={"models": [{"name": "gemma4:e4b", "size": 5_000, "size_vram": 5_000}]},
                )
            return httpx.Response(404)

        adapter = OllamaAdapter(settings, transport=httpx.MockTransport(slow_handler))
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        status = await adapter.check_status()
        elapsed = loop.time() - t0

        assert status.ollamaReachable is True
        assert status.modelAvailable is True
        assert status.modelLoaded is False
        assert "Local AI ready" in status.guidance
        assert elapsed < 0.65
        assert seen_read_timeouts["/api/tags"] <= 0.35
        assert seen_read_timeouts["/api/ps"] < 0.25

        # Exhausted deadline after /api/tags skips /api/ps cleanly; large uptime avoids
        # `(t + 0.35) - t` IEEE-754 cancellation above 0.35
        ps_called = False
        clock_now = 500_000.0
        exhausted_tags_timeout: float | None = None

        def fake_monotonic() -> float:
            return clock_now

        async def exhausting_handler(request: httpx.Request) -> httpx.Response:
            nonlocal clock_now, ps_called, exhausted_tags_timeout
            timeout_ext = request.extensions.get("timeout", {})
            if (
                request.url.path == "/api/tags"
                and isinstance(timeout_ext, dict)
                and isinstance(timeout_ext.get("read"), (int, float))
            ):
                exhausted_tags_timeout = float(timeout_ext["read"])
            if request.url.path == "/api/tags":
                clock_now += 0.40
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            if request.url.path == "/api/ps":
                ps_called = True
            return httpx.Response(200, json={"models": []})

        monkeypatch.setattr(adapter_mod.time, "monotonic", fake_monotonic)
        exhausted_adapter = OllamaAdapter(
            settings, transport=httpx.MockTransport(exhausting_handler)
        )
        exhausted_status = await exhausted_adapter.check_status()
        assert exhausted_status.ollamaReachable is True
        assert exhausted_status.modelAvailable is True
        assert exhausted_status.modelLoaded is False
        assert exhausted_tags_timeout is not None
        assert exhausted_tags_timeout <= 0.35
        assert ps_called is False

    asyncio.run(_run())


def test_extract_structured_shares_single_deadline_across_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import familytree.llm.ollama_adapter as adapter_mod

    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "retry_deadline.db", ollama_timeout_seconds=15)

        # 1. Partial budget spent in Attempt 1 -> Attempt 2 receives only remaining budget
        clock_val = 1000.0
        seen_timeouts: list[float] = []

        def fake_monotonic() -> float:
            return clock_val

        monkeypatch.setattr(adapter_mod.time, "monotonic", fake_monotonic)

        def partial_handler(request: httpx.Request) -> httpx.Response:
            nonlocal clock_val
            timeout_ext = request.extensions.get("timeout", {})
            if isinstance(timeout_ext, dict) and isinstance(timeout_ext.get("read"), (int, float)):
                seen_timeouts.append(float(timeout_ext["read"]))
            if len(seen_timeouts) == 1:
                clock_val += 9.5
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": '{"name":"Bad","count":"x"}',
                        }
                    },
                )
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": '{"name":"Good","count":1}'}},
            )

        partial_adapter = OllamaAdapter(settings, transport=httpx.MockTransport(partial_handler))
        res = await partial_adapter.extract_structured(
            system_prompt="sys", user_prompt="usr", response_model=_SimpleSchema
        )
        assert res.parsed == _SimpleSchema(name="Good", count=1)
        assert res.metrics.retryTriggered is True
        assert len(seen_timeouts) == 2
        assert seen_timeouts[0] == pytest.approx(15.0)
        assert seen_timeouts[1] == pytest.approx(5.5)

        # 2. Full budget exhausted in Attempt 1 -> clean 503 timeout, no Attempt 2
        clock_val = 2000.0
        call_count = 0

        def exhausted_handler(_request: httpx.Request) -> httpx.Response:
            nonlocal clock_val, call_count
            call_count += 1
            clock_val += 15.0
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": '{"name":"Bad","count":"x"}'}},
            )

        exhausted_adapter = OllamaAdapter(
            settings, transport=httpx.MockTransport(exhausted_handler)
        )
        with pytest.raises(AdapterCallFailedError) as exc_info:
            await exhausted_adapter.extract_structured(
                system_prompt="sys", user_prompt="usr", response_model=_SimpleSchema
            )
        assert call_count == 1
        assert exc_info.value.code == "ERR_OLLAMA_UNAVAILABLE"
        assert exc_info.value.status_code == 503
        assert exc_info.value.metrics.errorType == "timeout"
        assert exc_info.value.metrics.retryTriggered is False

    asyncio.run(_run())
