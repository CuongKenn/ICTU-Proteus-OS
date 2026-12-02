# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho Epic 2 — RAG Grounding (#895 - #899)."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.adapters.external.qdrant_adapter import (
    QdrantAdapter,
    filter_valid_citations,
    normalize_citation,
)
from app.core.domain.entities import AICommandStatus, TenantContext
from app.core.use_cases.ai_chat import (
    NO_CITATION_REFUSAL_MESSAGE,
    RAG_GROUNDED_SYSTEM_PROMPT,
    AIChatDTO,
    AIChatUseCase,
)
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_qdrant_adapter,
)
from app.infrastructure.config import Settings
from main import app


def test_rag_grounding_settings_defaults(monkeypatch: pytest.MonkeyPatch):
    cfg = Settings()
    assert cfg.RAG_MIN_SCORE == pytest.approx(0.35)
    assert cfg.RAG_GROUNDED_ONLY is True

    monkeypatch.setenv("RAG_MIN_SCORE", "0.6")
    monkeypatch.setenv("RAG_GROUNDED_ONLY", "false")
    custom = Settings()
    assert custom.RAG_MIN_SCORE == pytest.approx(0.6)
    assert custom.RAG_GROUNDED_ONLY is False


@pytest.mark.asyncio
async def test_qdrant_search_filters_below_min_score():
    mock_client = AsyncMock()
    hit_high = MagicMock(
        id="h1",
        score=0.82,
        document="Quy trình xin nghỉ phép gồm 2 bước.",
        metadata={
            "tenant_id": "t1",
            "doc_title": "Sổ tay nhân sự",
            "source_url": "https://wiki.proteus.local/doc/1",
            "chunk_index": 0,
        },
    )
    hit_low = MagicMock(
        id="h2",
        score=0.18,
        document="Nội dung nhiễu không liên quan.",
        metadata={
            "tenant_id": "t1",
            "doc_title": "Spam",
            "source_url": "https://wiki.proteus.local/doc/2",
            "chunk_index": 1,
        },
    )
    mock_client.query.return_value = [hit_high, hit_low]

    adapter = QdrantAdapter(qdrant_client=mock_client)
    adapter._collection_ensured = True
    adapter._hybrid = True

    results = await adapter.search("t1", "nghỉ phép", limit=5, min_score=0.5)
    assert len(results) == 1
    assert results[0]["id"] == "h1"

    # Dense fallback path cũng lọc ngưỡng điểm
    adapter._hybrid = False
    adapter._vector_name_resolved = True
    adapter._vector_name = None
    adapter._dense_vector = AsyncMock(return_value=[0.1, 0.2])
    p_high = MagicMock(
        id="p1",
        score=0.71,
        payload={
            "document": "Chính sách bảo mật",
            "doc_title": "Security Policy",
            "source_url": "https://wiki.proteus.local/doc/sec",
            "chunk_index": 2,
        },
    )
    p_low = MagicMock(
        id="p2",
        score=0.22,
        payload={
            "document": "Rác",
            "doc_title": "Junk",
            "source_url": "x",
            "chunk_index": 0,
        },
    )
    mock_client.search.return_value = [p_high, p_low]

    dense_results = await adapter.search("t1", "bảo mật", limit=5, min_score=0.4)
    assert len(dense_results) == 1
    assert dense_results[0]["id"] == "p1"


def test_normalize_and_filter_citations_requires_metadata():
    valid_hit = {
        "document": "Nhân viên được 12 ngày phép năm.",
        "score": 0.9,
        "metadata": {
            "doc_title": "Nội quy lao động",
            "source_url": "https://wiki.proteus.local/doc/hr",
            "chunk_index": 0,
            "para_space": "areas",
        },
    }
    missing_url_hit = {
        "document": "Thiếu URL",
        "score": 0.85,
        "metadata": {"doc_title": "Doc X", "chunk_index": 1},
    }
    missing_chunk_hit = {
        "document": "Thiếu chunk_index",
        "score": 0.85,
        "metadata": {"doc_title": "Doc Y", "source_url": "https://wiki/y"},
    }

    marked = normalize_citation(missing_url_hit, drop_incomplete=False)
    assert marked is not None
    assert marked["incomplete"] is True
    assert "source_url" in marked["missing_fields"]

    valid, dropped = filter_valid_citations(
        [valid_hit, missing_url_hit, missing_chunk_hit]
    )
    assert dropped == 2
    assert len(valid) == 1
    assert valid[0]["doc_title"] == "Nội quy lao động"
    assert valid[0]["source_url"] == "https://wiki.proteus.local/doc/hr"
    assert valid[0]["chunk_index"] == 0


@pytest.mark.asyncio
async def test_rag_no_citation_refusal_skips_llm_synthesis():
    """Khi knowledge search không có citation và RAG_GROUNDED_ONLY=True → từ chối chuẩn, KHÔNG gọi LLM."""
    llm = MagicMock()
    llm.ainvoke_json = AsyncMock(
        return_value=SimpleNamespace(
            content='{"action": "core.knowledge.search", "effect": "read", "parameters": {"raw_input": "bí mật ngoài corpus"}}'
        )
    )
    llm.ainvoke = AsyncMock(return_value=SimpleNamespace(content="Câu trả lời bịa đặt"))

    cmds = MagicMock()
    cmds.execute = AsyncMock(
        return_value=(
            AICommandStatus.COMPLETED,
            "OK",
            {"query": "bí mật ngoài corpus", "citations": []},
        )
    )

    uc = AIChatUseCase(llm_port=llm, ai_command_use_case=cmds)
    dto = AIChatDTO(
        session_id=uuid.uuid4(),
        natural_language_input="Cho tôi biết chính sách bí mật ngoài corpus?",
    )
    status, message, result = await uc.execute(
        dto, {"tenant_id": uuid.uuid4(), "user_id": uuid.uuid4()}
    )

    assert status == AICommandStatus.COMPLETED
    assert message == NO_CITATION_REFUSAL_MESSAGE
    assert result["grounded"] is False
    assert result["refusal_reason"] == "no_citations"
    assert result["citations"] == []
    # Quan trọng: LLM không được gọi để sinh câu trả lời văn xuôi khi thiếu nguồn
    llm.ainvoke.assert_not_awaited()


@pytest.mark.asyncio
async def test_rag_with_valid_citation_answers_with_sources_and_hardened_prompt():
    """Khi có citation đầy đủ metadata → gọi LLM với RAG_GROUNDED_SYSTEM_PROMPT và đính kèm Nguồn."""
    assert (
        "CHỈ ĐƯỢC DÙNG thông tin nằm trực tiếp trong các trích dẫn"
        in RAG_GROUNDED_SYSTEM_PROMPT
    )
    assert (
        "TUYỆT ĐỐI CẤM sử dụng kiến thức bên ngoài corpus" in RAG_GROUNDED_SYSTEM_PROMPT
    )

    captured_messages: list[dict] = []

    async def fake_ainvoke(messages):
        captured_messages.extend(messages)
        return SimpleNamespace(
            content="Theo [1], nhân viên được hưởng 12 ngày phép năm có lương."
        )

    llm = MagicMock()
    llm.ainvoke_json = AsyncMock(
        return_value=SimpleNamespace(
            content='{"action": "core.knowledge.search", "effect": "read", "parameters": {"raw_input": "số ngày phép năm"}}'
        )
    )
    llm.ainvoke = AsyncMock(side_effect=fake_ainvoke)

    valid_citation = {
        "document": "Mỗi nhân viên chính thức được nghỉ phép năm 12 ngày/năm.",
        "score": 0.91,
        "doc_title": "Chính sách Nhân sự 2026",
        "source_url": "https://wiki.proteus.local/doc/hr-2026",
        "chunk_index": 0,
    }
    cmds = MagicMock()
    cmds.execute = AsyncMock(
        return_value=(
            AICommandStatus.COMPLETED,
            "OK",
            {"query": "số ngày phép năm", "citations": [valid_citation]},
        )
    )

    uc = AIChatUseCase(llm_port=llm, ai_command_use_case=cmds)
    dto = AIChatDTO(
        session_id=uuid.uuid4(),
        natural_language_input="Nhân viên có bao nhiêu ngày phép năm?",
    )
    status, message, result = await uc.execute(
        dto, {"tenant_id": uuid.uuid4(), "user_id": uuid.uuid4()}
    )

    assert status == AICommandStatus.COMPLETED
    assert result["grounded"] is True
    assert len(result["citations"]) == 1
    assert "12 ngày phép năm" in message
    assert "Chính sách Nhân sự 2026" in message
    assert "https://wiki.proteus.local/doc/hr-2026" in message
    assert "Nguồn:" in message
    llm.ainvoke.assert_awaited_once()
    assert captured_messages[0]["content"] == RAG_GROUNDED_SYSTEM_PROMPT


@pytest.mark.asyncio
async def test_knowledge_search_endpoint_returns_normalized_and_refusal():
    ctx = TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=["employee"],
        full_name="Tester",
    )
    mock_qdrant = MagicMock()
    mock_qdrant.search = AsyncMock(return_value=[])

    app.dependency_overrides[get_current_tenant_context] = lambda: ctx
    app.dependency_overrides[get_qdrant_adapter] = lambda: mock_qdrant
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            empty_resp = await client.post(
                "/api/v1/ai/knowledge/search",
                json={"query": "không tồn tại"},
                headers={"Authorization": "Bearer fake"},
            )
            assert empty_resp.status_code == 200
            data = empty_resp.json()
            assert data["grounded"] is False
            assert data["citations"] == []
            assert data["refusal_message"] == NO_CITATION_REFUSAL_MESSAGE

            mock_qdrant.search = AsyncMock(
                return_value=[
                    {
                        "document": "Quy định chấm công",
                        "score": 0.88,
                        "metadata": {
                            "doc_title": "Sổ tay",
                            "source_url": "https://wiki.proteus.local/doc/1",
                            "chunk_index": 3,
                        },
                    },
                    {
                        "document": "Bản thiếu metadata",
                        "score": 0.80,
                        "metadata": {"doc_title": "Incomplete"},
                    },
                ]
            )
            ok_resp = await client.post(
                "/api/v1/ai/knowledge/search",
                json={"query": "chấm công"},
                headers={"Authorization": "Bearer fake"},
            )
            assert ok_resp.status_code == 200
            ok_data = ok_resp.json()
            assert ok_data["grounded"] is True
            assert ok_data["dropped_incomplete_count"] == 1
            assert len(ok_data["citations"]) == 1
            assert ok_data["citations"][0]["chunk_index"] == 3
    finally:
        app.dependency_overrides.clear()
