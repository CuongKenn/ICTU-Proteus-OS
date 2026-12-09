# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.adapters.external.outline_adapter import OutlineAdapter, OutlineAdapterError


@pytest.fixture
def adapter():
    with patch("app.adapters.external.outline_adapter.settings") as mock_settings:
        mock_settings.OUTLINE_URL = "http://outline.local"
        mock_settings.OUTLINE_PUBLIC_URL = "http://outline.local"
        mock_settings.outline_base = "http://outline.local"
        mock_settings.outline_public_base = "http://outline.local"
        mock_settings.OUTLINE_API_KEY = "test-key"
        yield OutlineAdapter()


@pytest.mark.asyncio
async def test_list_documents_success(adapter):
    mock_response = httpx.Response(
        200,
        json={"data": [{"id": "doc1", "urlId": "url1"}]},
        request=httpx.Request("POST", "http://test"),
    )

    mock_client_instance = AsyncMock()
    mock_client_instance.post.return_value = mock_response
    mock_client_instance.__aenter__.return_value = mock_client_instance

    with patch(
        "app.adapters.external.outline_adapter.httpx.AsyncClient",
        return_value=mock_client_instance,
    ):
        docs = await adapter.list_documents(collection_id="coll1")

        assert len(docs) == 1
        assert docs[0]["id"] == "doc1"
        assert docs[0]["source_url"] == "http://outline.local/doc/url1"
        mock_client_instance.post.assert_called_once()


@pytest.mark.asyncio
async def test_list_documents_no_api_key(adapter):
    adapter.api_key = None
    docs = await adapter.list_documents()
    assert docs == []


@pytest.mark.asyncio
async def test_list_documents_http_error(adapter):
    mock_response = httpx.Response(500, request=httpx.Request("POST", "http://test"))

    mock_client_instance = AsyncMock()
    mock_client_instance.post.side_effect = httpx.HTTPStatusError(
        "Error", request=mock_response.request, response=mock_response
    )
    mock_client_instance.__aenter__.return_value = mock_client_instance

    with patch(
        "app.adapters.external.outline_adapter.httpx.AsyncClient",
        return_value=mock_client_instance,
    ):
        with pytest.raises(OutlineAdapterError, match="Failed to fetch documents:"):
            await adapter.list_documents()


@pytest.mark.asyncio
async def test_outline_adapter_accepts_client_in_init():
    mock_client = AsyncMock(spec=httpx.AsyncClient)
    mock_response = httpx.Response(
        200,
        json={"data": [{"id": "doc2", "urlId": "url2"}]},
        request=httpx.Request("POST", "http://test"),
    )
    mock_client.post.return_value = mock_response
    with patch("app.adapters.external.outline_adapter.settings") as mock_settings:
        mock_settings.OUTLINE_URL = "http://outline.local"
        mock_settings.OUTLINE_API_KEY = "test-key"
        adapter = OutlineAdapter(client=mock_client)
        docs = await adapter.list_documents()
        assert len(docs) == 1
        assert docs[0]["id"] == "doc2"
        mock_client.post.assert_called_once()
        await adapter.aclose()
        mock_client.aclose.assert_called_once()


def test_outline_adapter_sets_x_forwarded_proto_when_public_url_is_https():
    with patch("app.adapters.external.outline_adapter.settings") as mock_settings:
        mock_settings.OUTLINE_URL = "http://outline:3000"
        mock_settings.outline_public_base = "https://wiki.nttspace.online"
        mock_settings.OUTLINE_API_KEY = "test-key"
        adapter = OutlineAdapter()
        assert adapter.headers.get("X-Forwarded-Proto") == "https"


@pytest.mark.asyncio
async def test_outline_adapter_retries_405_with_x_forwarded_proto_https():
    req = httpx.Request("POST", "http://outline:3000/api/collections.list")
    resp_405 = httpx.Response(405, request=req)
    resp_200 = httpx.Response(200, json={"data": [{"id": "c-1"}]}, request=req)

    mock_client = AsyncMock(spec=httpx.AsyncClient)
    mock_client.post = AsyncMock(side_effect=[resp_405, resp_200])

    with patch("app.adapters.external.outline_adapter.settings") as mock_settings:
        mock_settings.OUTLINE_URL = "http://outline:3000"
        mock_settings.outline_public_base = "http://outline:3000"
        mock_settings.OUTLINE_API_KEY = "test-key"
        adapter = OutlineAdapter(client=mock_client)
        assert "X-Forwarded-Proto" not in adapter.headers

        colls = await adapter.list_collections()
        assert colls == [{"id": "c-1"}]
        assert mock_client.post.await_count == 2
        assert adapter.headers.get("X-Forwarded-Proto") == "https"
        second_headers = mock_client.post.await_args_list[1].kwargs["headers"]
        assert second_headers.get("X-Forwarded-Proto") == "https"
