# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.adapters.external.metabase_adapter import MetabaseAdapter, MetabaseAdapterError


@pytest.fixture
def mock_client():
    return AsyncMock(spec=httpx.AsyncClient)


@pytest.fixture
def adapter(mock_client):
    with patch("app.adapters.external.metabase_adapter.settings") as mock_settings:
        mock_settings.METABASE_INTERNAL_URL = None
        mock_settings.METABASE_SITE_URL = "http://metabase.local"
        mock_settings.METABASE_PUBLIC_URL = None
        mock_settings.METABASE_EMBEDDING_KEY = "supersecretkey"
        mock_settings.METABASE_SECRET_KEY = "supersecretkey"
        mock_settings.METABASE_API_KEY = None
        mock_settings.METABASE_ADMIN_USERNAME = None
        mock_settings.METABASE_ADMIN_PASSWORD = None
        yield MetabaseAdapter(client=mock_client)


@pytest.mark.asyncio
async def test_import_dashboard_success(adapter, mock_client):
    mock_client.request.return_value = httpx.Response(
        200, json={"id": 42, "name": "HR Dashboard"}
    )
    dashboard_id = await adapter.import_dashboard({"name": "HR Dashboard"})

    assert dashboard_id == "42"
    mock_client.request.assert_called_once()


@pytest.mark.asyncio
async def test_import_dashboard_failure(adapter, mock_client):
    mock_client.request.return_value = httpx.Response(400, text="Bad Request")

    with pytest.raises(MetabaseAdapterError, match="HTTP 400"):
        await adapter.import_dashboard({"name": "HR Dashboard"})


@pytest.mark.asyncio
async def test_delete_dashboard_success(adapter, mock_client):
    mock_client.request.side_effect = [
        httpx.Response(
            200,
            json={"id": 42, "dashcards": [{"card_id": 101}, {"card_id": 102}]},
        ),
        httpx.Response(204),
        httpx.Response(204),
        httpx.Response(204),
    ]
    await adapter.delete_dashboard("42")
    assert mock_client.request.call_count == 4
    methods_urls = [(c.args[0], c.args[1]) for c in mock_client.request.call_args_list]
    assert methods_urls == [
        ("GET", "http://metabase.local/api/dashboard/42"),
        ("DELETE", "http://metabase.local/api/card/101"),
        ("DELETE", "http://metabase.local/api/card/102"),
        ("DELETE", "http://metabase.local/api/dashboard/42"),
    ]


@pytest.mark.asyncio
async def test_delete_dashboard_not_found(adapter, mock_client):
    mock_client.request.return_value = httpx.Response(404)
    await adapter.delete_dashboard("42")
    mock_client.request.assert_called_once()


@pytest.mark.asyncio
async def test_delete_dashboard_ignores_non_numeric_id(adapter, mock_client):
    await adapter.delete_dashboard("skipped-metabase-dashboard")
    await adapter.delete_dashboard("not-a-number")
    mock_client.request.assert_not_called()


def test_get_embed_url(adapter):
    adapter._embedding_key = "supersecret"
    url = adapter.get_embed_url("42", "tenant-123", ttl=3600)

    assert "http://metabase.local/embed/dashboard/" in url
    assert "#bordered=true&titled=true" in url


@pytest.mark.asyncio
async def test_session_auth_and_401_retry(mock_client):
    with patch("app.adapters.external.metabase_adapter.settings") as mock_settings:
        mock_settings.METABASE_INTERNAL_URL = "http://metabase:3000"
        mock_settings.METABASE_SITE_URL = "http://analytics.local"
        mock_settings.METABASE_PUBLIC_URL = None
        mock_settings.METABASE_EMBEDDING_KEY = "embed-secret"
        mock_settings.METABASE_SECRET_KEY = "embed-secret"
        mock_settings.METABASE_API_KEY = None
        mock_settings.METABASE_ADMIN_USERNAME = "admin@ictu.edu.vn"
        mock_settings.METABASE_ADMIN_PASSWORD = "pw"

        mb = MetabaseAdapter(client=mock_client)
        mock_client.post.side_effect = [
            httpx.Response(200, json={"id": "sess-1"}),
            httpx.Response(200, json={"id": "sess-2"}),
        ]
        mock_client.request.side_effect = [
            httpx.Response(401, text="Expired"),
            httpx.Response(200, json={"id": 99}),
        ]

        dash_id = await mb.import_dashboard({"name": "Simple"})
        assert dash_id == "99"
        assert mock_client.post.call_count == 2
        second_headers = mock_client.request.call_args_list[1].kwargs["headers"]
        assert second_headers.get("X-Metabase-Session") == "sess-2"
        assert "x-api-key" not in second_headers


@pytest.mark.asyncio
async def test_import_dashboard_4_steps_cards_grid_and_embedding(mock_client):
    with patch("app.adapters.external.metabase_adapter.settings") as mock_settings:
        mock_settings.METABASE_INTERNAL_URL = "http://metabase:3000"
        mock_settings.METABASE_SITE_URL = "http://analytics.local"
        mock_settings.METABASE_PUBLIC_URL = None
        mock_settings.METABASE_EMBEDDING_KEY = "embed-secret"
        mock_settings.METABASE_SECRET_KEY = "embed-secret"
        mock_settings.METABASE_API_KEY = "mb_api_key_123"
        mock_settings.METABASE_ADMIN_USERNAME = None
        mock_settings.METABASE_ADMIN_PASSWORD = None

        mb = MetabaseAdapter(client=mock_client)
        tenant_id = "11111111-2222-3333-4444-555555555555"

        async def fake_request(method, url, **kwargs):
            if method == "GET" and url.endswith("/api/collection"):
                return httpx.Response(200, json=[{"id": 5, "name": "Tenant 11111111"}])
            if method == "POST" and url.endswith("/api/dashboard"):
                return httpx.Response(200, json={"id": 77, "name": "Asset Overview"})
            if method == "GET" and url.endswith("/api/database"):
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "id": 1,
                                "name": "Sample Database",
                                "engine": "h2",
                                "is_sample": True,
                            },
                            {
                                "id": 3,
                                "name": "ProteusDB",
                                "engine": "postgres",
                                "is_sample": False,
                            },
                        ]
                    },
                )
            if method == "POST" and url.endswith("/api/card"):
                body = kwargs["json"]
                assert body["dataset_query"]["database"] == 3
                assert body["collection_id"] == 5
                return httpx.Response(200, json={"id": 500 + fake_request.card_idx})
            if method == "PUT" and "/api/setting/" in url:
                return httpx.Response(200, json={"ok": True})
            if method == "PUT" and url.endswith("/api/dashboard/77"):
                return httpx.Response(200, json={"id": 77})
            raise AssertionError(f"Unexpected call {method} {url}")

        fake_request.card_idx = 0

        async def wrapped_request(method, url, **kwargs):
            if method == "POST" and url.endswith("/api/card"):
                fake_request.card_idx += 1
            return await fake_request(method, url, **kwargs)

        mock_client.request.side_effect = wrapped_request

        did = await mb.import_dashboard(
            {
                "name": "Asset Overview",
                "cards": [
                    {
                        "name": "Tổng tài sản",
                        "display": "scalar",
                        "dataset_query": {
                            "type": "native",
                            "native": {
                                "query": "SELECT COUNT(*) FROM tenant_1111.asset_items WHERE tenant_id::text = {{tenant_id}}",
                                "template-tags": {
                                    "tenant_id": {"type": "text", "required": True}
                                },
                            },
                        },
                    },
                    {
                        "name": "Bị chặn PII",
                        "display": "table",
                        "dataset_query": {
                            "type": "native",
                            "native": {
                                "query": "SELECT full_name, salary, cccd FROM tenant_1111.hr_employees"
                            },
                        },
                    },
                ],
            },
            tenant_id=tenant_id,
        )

        assert did == "77"
        # Card thứ 2 chứa salary/cccd -> bị bỏ qua; chỉ 1 card được tạo
        card_calls = [
            c
            for c in mock_client.request.call_args_list
            if c.args[0] == "POST" and c.args[1].endswith("/api/card")
        ]
        assert len(card_calls) == 1
        # Check PUT dashboard payload có dashcards + enable_embedding + locked tenant_id
        put_dash = [
            c.kwargs["json"]
            for c in mock_client.request.call_args_list
            if c.args[0] == "PUT" and c.args[1].endswith("/api/dashboard/77")
        ][0]
        assert put_dash["enable_embedding"] is True
        assert put_dash["embedding_params"] == {"tenant_id": "locked"}
        assert len(put_dash["dashcards"]) == 1
        assert (
            put_dash["dashcards"][0]["parameter_mappings"][0]["parameter_id"]
            == "tenant_id"
        )
        # Header chỉ dùng x-api-key khi có METABASE_API_KEY
        assert card_calls[0].kwargs["headers"].get("x-api-key") == "mb_api_key_123"
        assert "X-Metabase-Session" not in card_calls[0].kwargs["headers"]
