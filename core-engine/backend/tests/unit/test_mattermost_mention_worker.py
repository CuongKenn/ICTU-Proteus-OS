# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho MattermostMentionWorker và route read-all exclude_approvals."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.domain.entities import TenantContext
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_notification_repo_write,
)
from app.workers.mattermost_mention_worker import (
    MattermostMentionWorker,
    build_chat_href,
    extract_mentions,
    is_bot_or_webhook_post,
)
from main import app


def test_extract_mentions_handles_direct_channel_email_and_code_blocks():
    is_all, users = extract_mentions(
        "Chào @anh.nguyen, nhờ @minh_tran! Email admin@ictu.edu.vn "
        "và code `@bot` ```\n@hidden\n``` không tính."
    )
    assert is_all is False
    assert users == {"anh.nguyen", "minh_tran"}

    for token in ("@all", "@channel", "@here", "Nhờ @ALL kiểm tra giúp"):
        is_wide, direct_users = extract_mentions(token)
        assert is_wide is True
        assert direct_users == set()


def test_is_bot_or_webhook_post_filters_bots_and_webhooks():
    assert is_bot_or_webhook_post(True, "alice", {}) is True
    assert is_bot_or_webhook_post(False, "proteus-bot", {}) is True
    assert is_bot_or_webhook_post(False, "alice", {"from_webhook": "true"}) is True
    assert is_bot_or_webhook_post(False, "alice", '{"from_bot": true}') is True
    assert is_bot_or_webhook_post(False, "alice", {}) is False


def test_build_chat_href_validates_slugs():
    assert build_chat_href("tenant-abc", "town-square", "post123") == (
        "/chat?path=/tenant-abc/pl/post123"
    )
    assert build_chat_href("tenant-abc", "town-square", None) == (
        "/chat?path=/tenant-abc/channels/town-square"
    )
    assert build_chat_href("../evil", "chan", "post1") == "/chat"
    assert build_chat_href(None, "chan", "post1") == "/chat"


class _ScalarResult:
    def __init__(self, value=None, rows=None):
        self._value = value
        self._rows = rows or []

    def scalar(self):
        return self._value

    def all(self):
        return self._rows


def _make_fake_session_factory(execute_handler):
    class _FakeSession:
        async def execute(self, stmt, params=None):
            return await execute_handler(str(stmt), params or {})

        async def commit(self):
            return None

    @asynccontextmanager
    async def _factory():
        yield _FakeSession()

    return _factory


@pytest.mark.asyncio
async def test_poll_once_skips_gracefully_when_mattermost_schema_missing():
    async def _exec(sql: str, params: dict):
        if "set_config" in sql:
            return _ScalarResult(value="__system__")
        if "to_regclass('mattermost.posts')" in sql:
            return _ScalarResult(value=None)
        raise AssertionError(f"Unexpected SQL: {sql}")

    worker = MattermostMentionWorker(_make_fake_session_factory(_exec))
    stats = await worker.poll_once()
    assert stats == {"scanned": 0, "notified": 0}


@pytest.mark.asyncio
async def test_poll_once_creates_direct_and_channel_mentions_with_sse_dedup():
    tenant_id = uuid.uuid4()
    alice_id = uuid.uuid4()
    bob_id = uuid.uuid4()
    alice_email = "alice@ictu.edu.vn"
    bob_email = "bob@ictu.edu.vn"

    post_rows = [
        (
            "post_direct_1",
            1700000005000,
            "mm_alice",
            "ch_1",
            "Nhờ @bob kiểm tra giúp anh nhé!",
            "{}",
            "alice",
            "Alice",
            "Nguyen",
            "",
            False,
            "O",
            "Chung",
            "town-square",
            "mm_team_1",
            "tenant-acme",
        ),
        (
            "post_all_2",
            1700000006000,
            "mm_alice",
            "ch_1",
            "@channel họp nhanh lúc 14h ạ.",
            "{}",
            "alice",
            "Alice",
            "Nguyen",
            "",
            False,
            "O",
            "Chung",
            "town-square",
            "mm_team_1",
            "tenant-acme",
        ),
        (
            "post_bot_3",
            1700000007000,
            "mm_bot",
            "ch_1",
            "@bob bot test",
            "{}",
            "proteus-bot",
            "Bot",
            "",
            "",
            True,
            "O",
            "Chung",
            "town-square",
            "mm_team_1",
            "tenant-acme",
        ),
    ]

    async def _exec(sql: str, params: dict):
        if "to_regclass('mattermost.posts')" in sql:
            return _ScalarResult(value="mattermost.posts")
        if "FROM mattermost.posts p" in sql:
            return _ScalarResult(rows=post_rows)
        if "FROM tenants WHERE" in sql:
            return _ScalarResult(rows=[(tenant_id, "acme")])
        if "FROM tenant_integrations" in sql:
            return _ScalarResult(
                rows=[(tenant_id, {"team_id": "mm_team_1", "team_name": "tenant-acme"})]
            )
        if "FROM users" in sql:
            return _ScalarResult(
                rows=[
                    (alice_id, tenant_id, alice_email, "mm_alice"),
                    (bob_id, tenant_id, bob_email, "mm_bob"),
                ]
            )
        if "FROM mattermost.channelmembers" in sql:
            return _ScalarResult(
                rows=[
                    ("mm_alice", "alice", alice_email),
                    ("mm_bob", "bob", bob_email),
                ]
            )
        return _ScalarResult(rows=[])

    redis_mock = MagicMock()
    redis_mock.get = AsyncMock(return_value="1700000000000")
    redis_mock.set = AsyncMock(return_value=True)
    redis_mock.publish = AsyncMock(return_value=1)

    created_keys: set[str] = set()
    recorded_calls: list[dict] = []

    async def _fake_create_if_new(**kwargs):
        dedup = kwargs["dedup_key"]
        is_new = dedup not in created_keys
        created_keys.add(dedup)
        notif = {
            "id": str(uuid.uuid4()),
            "tenant_id": str(kwargs["tenant_id"]),
            "user_id": str(kwargs["user_id"]),
            "category": kwargs["category"],
            "title": kwargs["title"],
            "message": kwargs["message"],
            "action_type": kwargs["action_type"],
            "action_payload": kwargs["action_payload"],
            "action_status": kwargs["action_status"],
            "is_read": False,
        }
        recorded_calls.append(kwargs)
        return notif, is_new

    fake_repo = MagicMock()
    fake_repo.create_notification_if_new = AsyncMock(side_effect=_fake_create_if_new)

    worker = MattermostMentionWorker(
        _make_fake_session_factory(_exec),
        redis_client=redis_mock,
    )

    with patch(
        "app.workers.mattermost_mention_worker.SQLAlchemyNotificationRepository",
        return_value=fake_repo,
    ):
        stats_first = await worker.poll_once()
        # Simulate duplicate overlap poll returning identical rows -> must not re-publish SSE
        stats_second = await worker.poll_once()

    assert stats_first == {"scanned": 3, "notified": 2}
    assert stats_second == {"scanned": 3, "notified": 0}
    assert len(recorded_calls) == 4  # 2 calls per run, only first run is new
    assert all(call["category"] == "CHAT_MENTION" for call in recorded_calls)
    assert all(call["user_id"] == bob_id for call in recorded_calls)
    assert "nhắc đến bạn" in recorded_calls[0]["title"]
    assert "nhắc mọi người" in recorded_calls[1]["title"]
    assert recorded_calls[0]["action_payload"]["href"] == (
        "/chat?path=/tenant-acme/pl/post_direct_1"
    )
    assert redis_mock.publish.await_count == 2
    redis_mock.set.assert_awaited_with(
        "proteus:mattermost_mentions:last_createat_ms", "1700000007000"
    )


@pytest.mark.asyncio
async def test_mark_all_read_supports_exclude_approvals_query():
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=user_id,
        roles=["employee"],
        email="user@ictu.edu.vn",
    )
    mock_repo = MagicMock()
    mock_repo.mark_all_read = AsyncMock(return_value=3)
    mock_repo.commit = AsyncMock()

    app.dependency_overrides[get_current_tenant_context] = lambda: ctx
    app.dependency_overrides[get_notification_repo_write] = lambda: mock_repo
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            resp = await client.post(
                "/api/v1/notifications/read-all?exclude_approvals=true"
            )
            assert resp.status_code == 200
            assert resp.json() == {"marked_count": 3}

            mock_repo.mark_all_read.assert_awaited_once()
            call_kwargs = mock_repo.mark_all_read.await_args.kwargs
            assert set(call_kwargs["exclude_categories"]) == {
                "AI_APPROVAL",
                "PLUGIN_APPROVAL",
            }

            mock_repo.mark_all_read.reset_mock()
            resp_bell = await client.post(
                "/api/v1/notifications/read-all?bell_only=true"
            )
            assert resp_bell.status_code == 200
            assert resp_bell.json() == {"marked_count": 3}

            mock_repo.mark_all_read.assert_awaited_once()
            bell_kwargs = mock_repo.mark_all_read.await_args.kwargs
            assert set(bell_kwargs["exclude_categories"]) == {
                "AI_APPROVAL",
                "PLUGIN_APPROVAL",
                "AI_RESULT",
                "SLA_WARNING",
                "SLA_BREACH",
            }
    finally:
        app.dependency_overrides.clear()
