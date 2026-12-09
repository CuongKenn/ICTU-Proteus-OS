# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests cho LocalLLMProvider (app/ai/llm_provider.py)."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.ai.llm_provider import LocalLLMProvider


def _mock_async_client(post_side_effect=None, post_return=None, stream_lines=None):
    client = MagicMock()
    if post_side_effect is not None:
        client.post = AsyncMock(side_effect=post_side_effect)
    elif post_return is not None:
        client.post = AsyncMock(return_value=post_return)

    if stream_lines is not None:
        stream_resp = MagicMock()
        stream_resp.raise_for_status = MagicMock()

        async def _aiter_lines():
            for line in stream_lines:
                yield line

        stream_resp.aiter_lines = _aiter_lines
        stream_ctx = AsyncMock()
        stream_ctx.__aenter__.return_value = stream_resp
        stream_ctx.__aexit__.return_value = False
        client.stream.return_value = stream_ctx

    client_ctx = AsyncMock()
    client_ctx.__aenter__.return_value = client
    client_ctx.__aexit__.return_value = False
    return client_ctx, client


@pytest.mark.asyncio
async def test_local_llm_provider_ainvoke_success():
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {"choices": [{"message": {"content": "xin chào"}}]}
    client_ctx, client = _mock_async_client(post_return=resp)

    provider = LocalLLMProvider("http://llm.local/v1/", "qwen3:8b", api_key="k")
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        out = await provider.ainvoke([{"role": "user", "content": "hi"}])

    assert out.content == "xin chào"
    client.post.assert_awaited_once()
    assert client.post.call_args.args[0] == "http://llm.local/v1/chat/completions"


@pytest.mark.asyncio
async def test_local_llm_provider_ainvoke_json_fallback_on_400():
    req = httpx.Request("POST", "http://llm.local/v1/chat/completions")
    resp_400 = httpx.Response(400, request=req, text="unsupported response_format")
    err_400 = httpx.HTTPStatusError("400", request=req, response=resp_400)

    resp_ok = MagicMock()
    resp_ok.raise_for_status = MagicMock()
    resp_ok.json.return_value = {"choices": [{"message": {"content": '{"ok": true}'}}]}

    client_ctx, client = _mock_async_client(post_side_effect=[err_400, resp_ok])
    provider = LocalLLMProvider("http://llm.local/v1", "qwen3:8b")

    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        out = await provider.ainvoke_json([{"role": "user", "content": "json"}])

    assert out.content == '{"ok": true}'
    assert client.post.await_count == 2
    assert "response_format" in client.post.call_args_list[0].kwargs["json"]
    assert "response_format" not in client.post.call_args_list[1].kwargs["json"]


@pytest.mark.asyncio
async def test_local_llm_provider_ainvoke_json_reraises_500():
    req = httpx.Request("POST", "http://llm.local/v1/chat/completions")
    resp_500 = httpx.Response(500, request=req, text="internal error")
    err_500 = httpx.HTTPStatusError("500", request=req, response=resp_500)
    client_ctx, _ = _mock_async_client(post_side_effect=err_500)

    provider = LocalLLMProvider("http://llm.local/v1", "qwen3:8b")
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        with pytest.raises(httpx.HTTPStatusError):
            await provider.ainvoke_json([{"role": "user", "content": "json"}])


@pytest.mark.asyncio
async def test_local_llm_provider_astream_parses_sse_and_skips_bad_json():
    lines = [
        "",
        "event: ping",
        'data: {"choices": [{"delta": {"content": "Xin "}}]}',
        "data: {broken-json",
        'data: {"choices": [{"delta": {"content": "chào"}}]}',
        "data: [DONE]",
        'data: {"choices": [{"delta": {"content": "ignored"}}]}',
    ]
    client_ctx, _ = _mock_async_client(stream_lines=lines)
    provider = LocalLLMProvider("http://llm.local/v1", "qwen3:8b")

    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        chunks = [
            c async for c in provider.astream([{"role": "user", "content": "hi"}])
        ]

    assert chunks == ["Xin ", "chào"]


@pytest.mark.asyncio
async def test_local_llm_provider_ainvoke_surfaces_ollama_error_detail():
    req = httpx.Request("POST", "http://ollama:11434/v1/chat/completions")
    resp_500 = httpx.Response(
        500,
        request=req,
        text='{"error": "model requires more system memory (6.2 GiB) than is available"}',
    )
    err_500 = httpx.HTTPStatusError("500", request=req, response=resp_500)
    client_ctx, _ = _mock_async_client(post_side_effect=err_500)

    provider = LocalLLMProvider("http://ollama:11434/v1", "qwen3:8b")
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            await provider.ainvoke([{"role": "user", "content": "hi"}])

    assert "LLM HTTP 500" in str(exc_info.value)
    assert "model requires more system memory" in str(exc_info.value)


@pytest.mark.asyncio
async def test_local_llm_provider_astream_surfaces_ollama_error_detail():
    req = httpx.Request("POST", "http://ollama:11434/v1/chat/completions")
    error_body = (
        b'{"error": "model requires more system memory (6.2 GiB) than is available"}'
    )
    resp_500 = httpx.Response(500, request=req, content=error_body)

    stream_ctx = AsyncMock()
    stream_ctx.__aenter__.return_value = resp_500
    stream_ctx.__aexit__.return_value = False
    client = MagicMock()
    client.stream.return_value = stream_ctx
    client_ctx = AsyncMock()
    client_ctx.__aenter__.return_value = client
    client_ctx.__aexit__.return_value = False

    provider = LocalLLMProvider("http://ollama:11434/v1", "qwen3:8b")
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            async for _ in provider.astream([{"role": "user", "content": "hi"}]):
                pass

    assert "LLM HTTP 500" in str(exc_info.value)
    assert "model requires more system memory" in str(exc_info.value)


@pytest.mark.asyncio
async def test_qwen3_disables_thinking_in_json_and_stream_without_mutating_input():
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {"choices": [{"message": {"content": '{"ok": true}'}}]}
    client_ctx, client = _mock_async_client(
        post_return=resp,
        stream_lines=[
            'data: {"choices": [{"delta": {"content": "ok"}}]}',
            "data: [DONE]",
        ],
    )

    messages = [
        {"role": "system", "content": "System prompt"},
        {"role": "user", "content": "Tao don"},
    ]
    provider = LocalLLMProvider("http://ollama:11434/v1", "qwen3:4b")
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        await provider.ainvoke_json(messages)
        chunks = [c async for c in provider.astream(messages)]

    assert messages[0]["content"] == "System prompt"
    post_payload = client.post.call_args.kwargs["json"]
    assert post_payload["think"] is False
    assert post_payload["chat_template_kwargs"] == {"enable_thinking": False}
    assert post_payload["messages"][0]["content"].endswith("/no_think")

    assert chunks == ["ok"]
    stream_payload = client.stream.call_args.kwargs["json"]
    assert stream_payload["think"] is False
    assert stream_payload["chat_template_kwargs"] == {"enable_thinking": False}
    assert stream_payload["messages"][0]["content"].endswith("/no_think")


@pytest.mark.asyncio
async def test_non_qwen3_does_not_inject_think_flags():
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {"choices": [{"message": {"content": "hello"}}]}
    client_ctx, client = _mock_async_client(post_return=resp)

    provider = LocalLLMProvider("http://ollama:11434/v1", "llama3.2:3b")
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        await provider.ainvoke([{"role": "user", "content": "hi"}])

    payload = client.post.call_args.kwargs["json"]
    assert "think" not in payload
    assert "chat_template_kwargs" not in payload
    assert payload["messages"] == [{"role": "user", "content": "hi"}]


@pytest.mark.asyncio
async def test_post_chat_falls_back_to_reasoning_when_content_empty():
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {
        "choices": [
            {"message": {"content": "", "reasoning": '{"action": "core.chat.reply"}'}}
        ]
    }
    client_ctx, _ = _mock_async_client(post_return=resp)

    provider = LocalLLMProvider("http://ollama:11434/v1", "qwen3:4b")
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        out = await provider.ainvoke_json([{"role": "user", "content": "hi"}])

    assert out.content == '{"action": "core.chat.reply"}'


@pytest.mark.asyncio
async def test_openai_standard_model_payload_and_headers():
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {"choices": [{"message": {"content": '{"ok": true}'}}]}
    client_ctx, client = _mock_async_client(post_return=resp)

    provider = LocalLLMProvider(
        "https://api.openai.com/v1", "gpt-4.1-mini", api_key="sk-test"
    )
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        out = await provider.ainvoke_json([{"role": "user", "content": "hi"}])

    assert out.content == '{"ok": true}'
    call_kwargs = client.post.call_args.kwargs
    assert client.post.call_args.args[0] == "https://api.openai.com/v1/chat/completions"
    assert call_kwargs["headers"]["Authorization"] == "Bearer sk-test"
    payload = call_kwargs["json"]
    assert payload["model"] == "gpt-4.1-mini"
    assert payload["temperature"] == 0.0
    assert payload["response_format"] == {"type": "json_object"}
    assert "think" not in payload
    assert "chat_template_kwargs" not in payload


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "model_name", ["o4-mini", "gpt-5-mini", "gpt-5.1", "gpt-5.1-chat-latest", "o3"]
)
async def test_openai_reasoning_model_omits_temperature(model_name: str):
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
    client_ctx, client = _mock_async_client(post_return=resp)

    provider = LocalLLMProvider(
        "https://api.openai.com/v1", model_name, api_key="sk-test"
    )
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        await provider.ainvoke([{"role": "user", "content": "hi"}])

    payload = client.post.call_args.kwargs["json"]
    assert payload["model"] == model_name
    assert "temperature" not in payload


@pytest.mark.asyncio
async def test_local_llm_provider_reuses_injected_http_client_and_max_tokens():
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {
        "choices": [{"message": {"content": '{"action": "core.chat.reply"}'}}]
    }
    shared_client = MagicMock()
    shared_client.is_closed = False
    shared_client.post = AsyncMock(return_value=resp)

    provider = LocalLLMProvider(
        "http://ollama:11434/v1",
        "qwen2.5:7b",
        http_client=shared_client,
    )
    with patch("app.ai.llm_provider.httpx.AsyncClient") as client_ctor:
        out = await provider.ainvoke_json(
            [{"role": "user", "content": "hi"}], max_tokens=1024
        )

    assert out.content == '{"action": "core.chat.reply"}'
    client_ctor.assert_not_called()
    shared_client.post.assert_awaited_once()
    payload = shared_client.post.call_args.kwargs["json"]
    assert payload["max_tokens"] == 1024
    assert payload["response_format"] == {"type": "json_object"}


@pytest.mark.asyncio
async def test_local_llm_provider_reasoning_model_uses_max_completion_tokens():
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
    client_ctx, client = _mock_async_client(post_return=resp)

    provider = LocalLLMProvider(
        "https://api.openai.com/v1", "o4-mini", api_key="sk-test"
    )
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        await provider.ainvoke([{"role": "user", "content": "hi"}], max_tokens=512)

    payload = client.post.call_args.kwargs["json"]
    assert payload["max_completion_tokens"] == 512
    assert "max_tokens" not in payload


@pytest.mark.asyncio
async def test_local_llm_provider_astream_json_mode_fallback_on_400():
    req = httpx.Request("POST", "http://ollama:11434/v1/chat/completions")
    resp_400 = httpx.Response(
        400, request=req, content=b'{"error": "response_format unsupported"}'
    )

    stream_ctx_400 = AsyncMock()
    stream_ctx_400.__aenter__.return_value = resp_400
    stream_ctx_400.__aexit__.return_value = False

    stream_resp_ok = MagicMock()
    stream_resp_ok.raise_for_status = MagicMock()

    async def _aiter_lines():
        yield 'data: {"choices": [{"delta": {"content": "{}"}}]}'
        yield "data: [DONE]"

    stream_resp_ok.aiter_lines = _aiter_lines
    stream_ctx_ok = AsyncMock()
    stream_ctx_ok.__aenter__.return_value = stream_resp_ok
    stream_ctx_ok.__aexit__.return_value = False

    client = MagicMock()
    client.stream.side_effect = [stream_ctx_400, stream_ctx_ok]
    client_ctx = AsyncMock()
    client_ctx.__aenter__.return_value = client
    client_ctx.__aexit__.return_value = False

    provider = LocalLLMProvider("http://ollama:11434/v1", "qwen2.5:7b")
    with patch("app.ai.llm_provider.httpx.AsyncClient", return_value=client_ctx):
        chunks = [
            c
            async for c in provider.astream(
                [{"role": "user", "content": "hi"}],
                json_mode=True,
                max_tokens=1024,
            )
        ]

    assert chunks == ["{}"]
    assert client.stream.call_count == 2
    first_payload = client.stream.call_args_list[0].kwargs["json"]
    second_payload = client.stream.call_args_list[1].kwargs["json"]
    assert first_payload["response_format"] == {"type": "json_object"}
    assert first_payload["max_tokens"] == 1024
    assert "response_format" not in second_payload
    assert second_payload["max_tokens"] == 1024
