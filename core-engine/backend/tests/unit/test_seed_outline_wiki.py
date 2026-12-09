# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho script seed dữ liệu Outline Wiki chuẩn P.A.R.A."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.adapters.external.outline_adapter import OutlineAdapterError
from scripts.seed_outline_wiki import (
    WIKI_SEED_DOCUMENTS,
    seed_tenant_outline_wiki,
)


def test_wiki_seed_documents_cover_all_para_spaces_with_rich_content():
    assert len(WIKI_SEED_DOCUMENTS) == 16
    spaces = {d["space"] for d in WIKI_SEED_DOCUMENTS}
    assert spaces == {"projects", "areas", "resources", "archives"}

    titles = [d["title"].strip() for d in WIKI_SEED_DOCUMENTS]
    assert len(set(titles)) == len(titles)

    for doc in WIKI_SEED_DOCUMENTS:
        assert len(doc["text"].strip()) >= 300


@pytest.mark.asyncio
async def test_seed_tenant_outline_wiki_creates_then_skips_idempotently():
    para_spaces = [
        {"key": "projects", "collection_id": "c-proj", "mode": "outline"},
        {"key": "areas", "collection_id": "c-area", "mode": "outline"},
        {"key": "resources", "collection_id": "c-res", "mode": "outline"},
        {"key": "archives", "collection_id": "c-arch", "mode": "outline"},
    ]
    stored_by_coll: dict[str, list[dict[str, str]]] = {
        "c-proj": [],
        "c-area": [],
        "c-res": [],
        "c-arch": [],
    }

    async def _list_docs(
        collection_id: str | None = None, offset: int = 0, limit: int = 100
    ):
        return list(stored_by_coll.get(str(collection_id), []))

    async def _publish(
        title: str,
        text: str,
        *,
        collection_id: str | None = None,
        parent_document_id: str | None = None,
        publish: bool = True,
    ):
        assert "{{TENANT_NAME}}" not in text
        assert len(text.strip()) >= 300
        stored_by_coll[str(collection_id)].append(
            {"title": title, "id": f"doc-{len(stored_by_coll)}"}
        )
        return {"id": "doc-new", "title": title, "url": "/doc/test"}

    outline = MagicMock()
    outline.bootstrap_para_collections = AsyncMock(return_value=para_spaces)
    outline.list_documents = AsyncMock(side_effect=_list_docs)
    outline.publish_document = AsyncMock(side_effect=_publish)

    first = await seed_tenant_outline_wiki(
        outline, tenant_id="tenant-1", tenant_name="Công ty ABC"
    )
    assert first == {"created": 16, "skipped": 0, "planned": 0, "failed": 0}
    assert outline.publish_document.await_count == 16

    second = await seed_tenant_outline_wiki(
        outline, tenant_id="tenant-1", tenant_name="Công ty ABC"
    )
    assert second == {"created": 0, "skipped": 16, "planned": 0, "failed": 0}
    assert outline.publish_document.await_count == 16


@pytest.mark.asyncio
async def test_seed_tenant_outline_wiki_dry_run_does_not_publish():
    para_spaces = [
        {"key": "projects", "collection_id": "c-proj", "mode": "outline"},
        {"key": "areas", "collection_id": "c-area", "mode": "outline"},
        {"key": "resources", "collection_id": "c-res", "mode": "outline"},
        {"key": "archives", "collection_id": "c-arch", "mode": "outline"},
    ]
    outline = MagicMock()
    outline.bootstrap_para_collections = AsyncMock(return_value=para_spaces)
    outline.list_documents = AsyncMock(return_value=[])
    outline.publish_document = AsyncMock()

    stats = await seed_tenant_outline_wiki(
        outline, tenant_id="tenant-1", tenant_name="Công ty ABC", dry_run=True
    )
    assert stats == {"created": 0, "skipped": 0, "planned": 16, "failed": 0}
    outline.publish_document.assert_not_awaited()


@pytest.mark.asyncio
async def test_seed_tenant_outline_wiki_raises_when_local_para_fallback():
    outline = MagicMock()
    outline.bootstrap_para_collections = AsyncMock(
        return_value=[
            {
                "key": "projects",
                "collection_id": "t1:para:projects",
                "mode": "local_para",
            }
        ]
    )

    with pytest.raises(OutlineAdapterError, match="OUTLINE_API_KEY"):
        await seed_tenant_outline_wiki(outline, tenant_id="t1")
