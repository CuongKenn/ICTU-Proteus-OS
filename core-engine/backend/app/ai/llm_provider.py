# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# AI Engine - Local LLM Provider Adapter
# Giao tiếp với Local LLM (vLLM / Ollama) thông qua OpenAI-compatible API.

import json
import logging
import re
from contextlib import asynccontextmanager

import httpx

from app.core.domain.ports import AbstractLLMPort

logger = logging.getLogger(__name__)


def _extract_http_error_detail(
    response: httpx.Response | None, raw_text: str = ""
) -> str:
    """Trích chi tiết lỗi thật từ phản hồi Ollama/OpenAI để dễ chẩn đoán."""
    status = getattr(response, "status_code", None)
    status_label = str(status) if isinstance(status, int) else "error"
    detail = ""
    text_body = raw_text.strip()
    if text_body:
        try:
            parsed = json.loads(text_body)
            if isinstance(parsed, dict):
                err_val = parsed.get("error")
                if isinstance(err_val, str) and err_val.strip():
                    detail = err_val.strip()
                elif isinstance(err_val, dict):
                    msg = err_val.get("message")
                    if isinstance(msg, str) and msg.strip():
                        detail = msg.strip()
                elif isinstance(parsed.get("detail"), str) and parsed["detail"].strip():
                    detail = parsed["detail"].strip()
        except Exception:
            pass
        if not detail:
            detail = text_body[:300]
    if detail:
        return f"LLM HTTP {status_label}: {detail}"
    return f"LLM HTTP {status_label}"


def _is_qwen3_model(model_name: str) -> bool:
    """True nếu model thuộc họ Qwen3 (mặc định bật thinking mode trên Ollama >= 0.9)."""
    return "qwen3" in (model_name or "").lower()


def _is_openai_reasoning_model(model_name: str) -> bool:
    """True nếu model thuộc dòng reasoning/GPT-5 của OpenAI (từ chối `temperature`)."""
    normalized = (model_name or "").strip().lower()
    if normalized.startswith("openai/"):
        normalized = normalized[len("openai/") :]
    return normalized in {"o1", "o3"} or normalized.startswith(
        ("o1-", "o3-", "o4-", "gpt-5")
    )


def _prepare_messages(
    messages: list[dict[str, str]], model_name: str
) -> list[dict[str, str]]:
    """Chèn `/no_think` cho model Qwen3 để tránh suy luận dài làm rỗng `content`."""
    if not _is_qwen3_model(model_name):
        return messages
    copied = [dict(m) for m in messages]
    if any(
        "/no_think" in (m.get("content") or "") or "/think" in (m.get("content") or "")
        for m in copied
    ):
        return copied
    for m in copied:
        if m.get("role") == "system":
            base = (m.get("content") or "").rstrip()
            m["content"] = f"{base}\n/no_think" if base else "/no_think"
            return copied
    copied.insert(0, {"role": "system", "content": "/no_think"})
    return copied


def _extract_message_content(message: dict) -> str:
    """Lấy `content`, fallback sang `reasoning`/`reasoning_content` nếu Ollama trả `content` rỗng."""
    content = message.get("content") or ""
    if content.strip():
        return content
    return message.get("reasoning") or message.get("reasoning_content") or ""


class LLMResponse:
    """Mock LangChain response object"""

    def __init__(self, content: str):
        self.content = content


def extract_json_object(text: str) -> str:
    """Trích JSON object từ output LLM (chịu code fence/text thừa).

    Ưu tiên khối ```json ... ```, fallback ngoặc {} cân bằng đầu tiên.
    Raise ValueError nếu không tìm thấy.
    """
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        return fence.group(1)
    start = text.find("{")
    if start == -1:
        raise ValueError("LLM output không chứa JSON object.")
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise ValueError("LLM output chứa JSON không cân bằng.")


class LocalLLMProvider(AbstractLLMPort):
    def __init__(
        self,
        base_url: str,
        model_name: str,
        api_key: str = "dummy",
        *,
        http_client: httpx.AsyncClient | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.api_key = api_key
        self._http_client = http_client

    @asynccontextmanager
    async def _acquire_client(self):
        """Tái sử dụng shared httpx.AsyncClient nếu có, ngược lại tạo client ngắn hạn."""
        if self._http_client is not None and not getattr(
            self._http_client, "is_closed", False
        ):
            yield self._http_client
            return
        async with httpx.AsyncClient(timeout=120.0) as client:
            yield client

    async def ainvoke(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """
        Gọi endpoint /chat/completions chuẩn OpenAI.
        messages = [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}]
        """
        return await self._post_chat(messages, extra={}, max_tokens=max_tokens)

    async def ainvoke_json(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """Gọi LLM yêu cầu trả về JSON object (structured output).

        Gửi response_format json_object; server cũ không hỗ trợ (400) thì
        fallback gọi thường — parse robust ở extract_json_object.
        """
        try:
            return await self._post_chat(
                messages,
                extra={"response_format": {"type": "json_object"}},
                max_tokens=max_tokens,
            )
        except httpx.HTTPStatusError as e:
            if e.response is not None and e.response.status_code == 400:
                logger.warning(
                    "LLM server không hỗ trợ response_format, fallback gọi thường."
                )
                return await self._post_chat(messages, extra={}, max_tokens=max_tokens)
            raise

    def _build_payload(
        self,
        messages: list[dict[str, str]],
        stream: bool = False,
        extra: dict | None = None,
        max_tokens: int | None = None,
    ) -> dict:
        is_reasoning = _is_openai_reasoning_model(self.model_name)
        payload: dict = {
            "model": self.model_name,
            "messages": _prepare_messages(messages, self.model_name),
        }
        if not is_reasoning:
            payload["temperature"] = 0.0
        if stream:
            payload["stream"] = True
        if max_tokens is not None and max_tokens > 0:
            token_key = "max_completion_tokens" if is_reasoning else "max_tokens"
            payload[token_key] = int(max_tokens)
        if _is_qwen3_model(self.model_name):
            payload["think"] = False
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        if extra:
            payload.update(extra)
        return payload

    async def _stream_once(
        self,
        messages: list[dict[str, str]],
        *,
        extra: dict | None = None,
        max_tokens: int | None = None,
    ):
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = self._build_payload(
            messages, stream=True, extra=extra, max_tokens=max_tokens
        )
        async with self._acquire_client() as client:
            async with client.stream(
                "POST", url, headers=headers, json=payload
            ) as response:
                try:
                    response.raise_for_status()
                except httpx.HTTPStatusError as e:
                    body = ""
                    try:
                        raw_bytes = await response.aread()
                        if isinstance(raw_bytes, (bytes, bytearray)):
                            body = raw_bytes.decode("utf-8", errors="replace")
                        elif isinstance(raw_bytes, str):
                            body = raw_bytes
                    except Exception:
                        pass
                    detail = _extract_http_error_detail(response, body)
                    logger.error(f"LLM stream API error: {detail}")
                    raise httpx.HTTPStatusError(
                        detail, request=e.request, response=e.response
                    ) from e
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                        delta = (
                            chunk["choices"][0].get("delta", {}).get("content") or ""
                        )
                    except Exception:
                        continue
                    if delta:
                        yield delta

    async def astream(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        max_tokens: int | None = None,
    ):
        """Stream tokens SSE OpenAI-compatible (delta content từng chunk).

        Khi `json_mode=True`, gửi `response_format={"type": "json_object"}` và
        tự fallback gọi thường nếu server trả HTTP 400.
        """
        extra = {"response_format": {"type": "json_object"}} if json_mode else {}
        yielded_any = False
        try:
            async for delta in self._stream_once(
                messages, extra=extra, max_tokens=max_tokens
            ):
                yielded_any = True
                yield delta
        except httpx.HTTPStatusError as e:
            if (
                json_mode
                and not yielded_any
                and e.response is not None
                and e.response.status_code == 400
            ):
                logger.warning(
                    "LLM stream server không hỗ trợ response_format, fallback gọi thường."
                )
                async for delta in self._stream_once(
                    messages, extra={}, max_tokens=max_tokens
                ):
                    yield delta
                return
            raise

    async def _post_chat(
        self,
        messages: list[dict[str, str]],
        extra: dict,
        *,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """POST /chat/completions (dùng chung cho ainvoke/ainvoke_json)."""
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = self._build_payload(
            messages, stream=False, extra=extra, max_tokens=max_tokens
        )

        logger.info(f"Sending request to LLM at {url} with model {self.model_name}")

        async with self._acquire_client() as client:
            try:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
                content = _extract_message_content(data["choices"][0]["message"])
                return LLMResponse(content=content)
            except httpx.HTTPStatusError as e:
                raw_text = e.response.text if e.response is not None else ""
                detail = _extract_http_error_detail(e.response, raw_text)
                logger.error(f"LLM API error: {detail}")
                raise httpx.HTTPStatusError(
                    detail, request=e.request, response=e.response
                ) from e
            except Exception as e:
                logger.error(f"Failed to communicate with LLM: {str(e)}")
                raise e


OpenAICompatibleLLMProvider = LocalLLMProvider
