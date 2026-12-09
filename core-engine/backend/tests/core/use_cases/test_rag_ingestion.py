# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.use_cases.rag_ingestion import RAGIngestionUseCase


@pytest.fixture
def mock_adapters():
    outline_adapter = MagicMock()
    outline_adapter.base_url = "http://outline.local"
    outline_adapter.list_documents = AsyncMock()

    qdrant_adapter = MagicMock()
    qdrant_adapter.upsert_vectors = AsyncMock(return_value=True)
    qdrant_adapter.replace_tenant_vectors = AsyncMock(return_value=True)

    return outline_adapter, qdrant_adapter


@pytest.mark.asyncio
async def test_rag_ingestion_success(mock_adapters):
    outline_adapter, qdrant_adapter = mock_adapters

    # Mock documents
    mock_docs = [
        {
            "id": "doc1",
            "title": "First Doc",
            "urlId": "first-doc-xyz",
            "source_url": "http://outline.local/doc/first-doc-xyz",
            "text": "This is paragraph 1.\n\nThis is paragraph 2.",
            "collectionId": "tenant-1",
        },
        {
            "id": "doc2",
            "title": "Second Doc",
            "urlId": "second-doc-abc",
            "source_url": "http://outline.local/doc/second-doc-abc",
            "text": "Short text.",
            "collectionId": "tenant-1",
        },
    ]
    outline_adapter.list_documents.return_value = mock_docs

    use_case = RAGIngestionUseCase(outline_adapter, qdrant_adapter)
    use_case.max_chars_per_chunk = (
        25  # Small enough to force splitting doc1 into 2 chunks
    )
    result = await use_case.execute("tenant-1")

    assert result["status"] == "success"
    assert result["processed_documents"] == 2
    assert result["upserted_chunks"] == 3  # 2 chunks for doc1, 1 chunk for doc2

    # Adapter hỗ trợ replace → thay toàn bộ vector tenant trong 1 lần gọi.
    assert qdrant_adapter.replace_tenant_vectors.call_count == 1
    assert qdrant_adapter.upsert_vectors.call_count == 0

    call_args = qdrant_adapter.replace_tenant_vectors.call_args.kwargs
    assert call_args["tenant_id"] == "tenant-1"
    assert len(call_args["chunks"]) == 3
    assert call_args["chunks"][0] == "This is paragraph 1."
    assert call_args["metadatas"][0]["doc_title"] == "First Doc"
    assert (
        call_args["metadatas"][0]["source_url"]
        == "http://outline.local/doc/first-doc-xyz"
    )


@pytest.mark.asyncio
async def test_rag_ingestion_falls_back_to_upsert(mock_adapters):
    outline_adapter, qdrant_adapter = mock_adapters
    qdrant_adapter.replace_tenant_vectors = None
    outline_adapter.list_documents.return_value = [
        {
            "id": "doc1",
            "title": "Doc",
            "text": "Short text.",
            "collectionId": "tenant-1",
        }
    ]

    use_case = RAGIngestionUseCase(outline_adapter, qdrant_adapter)
    result = await use_case.execute("tenant-1")

    assert result["status"] == "success"
    assert qdrant_adapter.replace_tenant_vectors is None
    assert qdrant_adapter.upsert_vectors.call_count == 1
    call_args = qdrant_adapter.upsert_vectors.call_args.kwargs
    assert call_args["tenant_id"] == "tenant-1"
    assert call_args["chunks"] == ["Short text."]


def test_chunking_long_paragraph():
    use_case = RAGIngestionUseCase(None, None)
    use_case.max_chars_per_chunk = 50  # Small size for testing

    # Create a long text with multiple newlines
    text = (
        "Line 1 is short.\n"
        "Line 2 is also short but together they are long.\n"
        "Line 3 is here."
    )
    chunks = use_case._chunk_text(text)

    assert len(chunks) == 3
    assert "Line 1 is short." in chunks[0]
    assert "Line 3 is here." in chunks[2]


@pytest.mark.asyncio
async def test_rag_ingestion_error(mock_adapters):
    outline_adapter, qdrant_adapter = mock_adapters
    outline_adapter.list_documents.side_effect = Exception("Outline is down")

    use_case = RAGIngestionUseCase(outline_adapter, qdrant_adapter)
    result = await use_case.execute("tenant-1")

    assert result["status"] == "failed"
    assert "Outline is down" in result["error"]


@pytest.mark.asyncio
async def test_rag_ingestion_uses_only_outline_para_collections_not_tenant_id(
    mock_adapters,
):
    outline_adapter, qdrant_adapter = mock_adapters
    outline_adapter.get_para_spaces = AsyncMock(
        return_value=[
            {"key": "projects", "collection_id": "coll-proj", "mode": "outline"},
            {"key": "areas", "collection_id": "coll-areas", "mode": "outline"},
            {"key": "resources", "collection_id": "coll-res", "mode": "outline"},
            {"key": "archives", "collection_id": "coll-arch", "mode": "outline"},
        ]
    )

    async def _list_docs(*, collection_id=None):
        if collection_id == "tenant-uuid-1":
            raise AssertionError(
                "Không được gửi tenant_id làm collectionId lên Outline!"
            )
        if collection_id == "coll-areas":
            return [
                {
                    "id": "doc-area-1",
                    "title": "Nội quy Lao động",
                    "source_url": "https://wiki.test/doc/1",
                    "text": "Giờ làm việc 08:00 - 17:30.",
                    "collectionId": "coll-areas",
                }
            ]
        return []

    outline_adapter.list_documents = AsyncMock(side_effect=_list_docs)

    use_case = RAGIngestionUseCase(outline_adapter, qdrant_adapter)
    result = await use_case.execute("tenant-uuid-1")

    assert result["status"] == "success"
    assert result["processed_documents"] == 1
    called_cids = [
        call.kwargs["collection_id"]
        for call in outline_adapter.list_documents.call_args_list
    ]
    assert called_cids == ["coll-proj", "coll-areas", "coll-res", "coll-arch"]
    assert "tenant-uuid-1" not in called_cids
    metadatas = qdrant_adapter.replace_tenant_vectors.call_args.kwargs["metadatas"]
    assert metadatas[0]["para_space"] == "areas"


@pytest.mark.asyncio
async def test_rag_ingestion_skips_partial_collection_403_and_fails_if_all_fail(
    mock_adapters,
):
    outline_adapter, qdrant_adapter = mock_adapters

    async def _list_docs(*, collection_id=None):
        if collection_id == "bad-cid":
            raise RuntimeError("403 Forbidden")
        return [
            {
                "id": "doc-ok",
                "title": "Chính sách nghỉ phép",
                "source_url": "https://wiki.test/doc/2",
                "text": "12 ngày phép/năm.",
                "collectionId": "good-cid",
            }
        ]

    outline_adapter.list_documents = AsyncMock(side_effect=_list_docs)
    use_case = RAGIngestionUseCase(outline_adapter, qdrant_adapter)
    partial_res = await use_case.execute(
        "tenant-1", collection_ids=["bad-cid", "good-cid"]
    )
    assert partial_res["status"] == "success"
    assert partial_res["processed_documents"] == 1

    outline_adapter.list_documents = AsyncMock(
        side_effect=RuntimeError("403 Forbidden")
    )
    all_fail_res = await use_case.execute("tenant-1", collection_ids=["bad-1", "bad-2"])
    assert all_fail_res["status"] == "failed"
    assert "403 Forbidden" in all_fail_res["error"]
