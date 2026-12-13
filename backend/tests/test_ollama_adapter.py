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
        assert sent["options"] == {"temperature": 0, "num_ctx": 4096, "num_predict": 1024}
        assert sent["format"] == _SimpleSchema.model_json_schema()

    asyncio.run(_run())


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
