# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Background worker đồng bộ lượt nhắc (@username, @all, @channel, @here) từ Mattermost."""

from __future__ import annotations

import inspect
import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import text as sa_text

from app.adapters.repositories.notification_repo import SQLAlchemyNotificationRepository
from app.core.use_cases.tenant_onboarding import mattermost_team_name
from app.infrastructure.database import set_session_tenant

logger = logging.getLogger(__name__)

CHANNEL_MENTION_TOKENS: frozenset[str] = frozenset({"all", "channel", "here"})
REDIS_CURSOR_KEY = "proteus:mattermost_mentions:last_createat_ms"
_SYSTEM_BOT_USERNAMES: frozenset[str] = frozenset(
    {"proteus-bot", "system-bot", "surveybot"}
)

_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_MENTION_RE = re.compile(r"(?<![A-Za-z0-9._%+-])@([A-Za-z0-9][A-Za-z0-9._-]{0,63})")
_SAFE_SLUG_RE = re.compile(r"^[a-zA-Z0-9_-]+$")


def extract_mentions(message: str | None) -> tuple[bool, set[str]]:
    """Tách mention toàn kênh (@all/@channel/@here) và tập @username từ nội dung."""
    if not isinstance(message, str) or "@" not in message:
        return False, set()

    cleaned = _FENCED_CODE_RE.sub(" ", message)
    cleaned = _INLINE_CODE_RE.sub(" ", cleaned)

    tokens = {
        raw.lower().rstrip(".,;:!?")
        for raw in _MENTION_RE.findall(cleaned)
        if raw.lower().rstrip(".,;:!?")
    }
    if not tokens:
        return False, set()

    is_channel_wide = any(tok in CHANNEL_MENTION_TOKENS for tok in tokens)
    usernames = {tok for tok in tokens if tok not in CHANNEL_MENTION_TOKENS}
    return is_channel_wide, usernames


def is_bot_or_webhook_post(
    is_bot_user: bool,
    author_username: str | None,
    props_raw: Any,
) -> bool:
    """Bỏ qua tin nhắn do bot hệ thống hoặc incoming webhook tạo ra."""
    if bool(is_bot_user):
        return True
    if (author_username or "").strip().lower() in _SYSTEM_BOT_USERNAMES:
        return True

    props: dict[str, Any] = {}
    if isinstance(props_raw, dict):
        props = props_raw
    elif isinstance(props_raw, str) and props_raw.strip():
        try:
            parsed = json.loads(props_raw)
            if isinstance(parsed, dict):
                props = parsed
        except Exception:
            props = {}

    for flag_key in ("from_webhook", "from_bot"):
        val = props.get(flag_key)
        if val is True or (isinstance(val, str) and val.strip().lower() == "true"):
            return True
    return False


def format_message_preview(message: str | None, max_len: int = 240) -> str:
    """Thu gọn whitespace để hiển thị xem trước trong bảng thông báo."""
    collapsed = " ".join(str(message or "").split()).strip()
    if len(collapsed) <= max_len:
        return collapsed
    return collapsed[: max_len - 1].rstrip() + "…"


def build_chat_href(
    team_name: str | None,
    channel_name: str | None,
    post_id: str | None,
) -> str:
    """Tạo deep-link an toàn sang trang /chat nhúng Mattermost."""
    t_name = (team_name or "").strip()
    c_name = (channel_name or "").strip()
    p_id = (post_id or "").strip()
    if not t_name or not _SAFE_SLUG_RE.match(t_name):
        return "/chat"
    if p_id and _SAFE_SLUG_RE.match(p_id):
        return f"/chat?path=/{t_name}/pl/{p_id}"
    if c_name and _SAFE_SLUG_RE.match(c_name):
        return f"/chat?path=/{t_name}/channels/{c_name}"
    return "/chat"


def _format_sender_label(
    firstname: str | None,
    lastname: str | None,
    nickname: str | None,
    username: str | None,
) -> str:
    full_name = f"{firstname or ''} {lastname or ''}".strip()
    if full_name:
        return full_name
    if nickname and nickname.strip():
        return nickname.strip()
    if username and username.strip():
        return f"@{username.strip()}"
    return "Đồng nghiệp"


def _format_channel_label(
    channel_type: str | None,
    display_name: str | None,
    channel_name: str | None,
) -> str:
    if (display_name or "").strip():
        return display_name.strip()
    if (channel_type or "").upper() == "D":
        return "Tin nhắn trực tiếp"
    if (channel_name or "").strip():
        return channel_name.strip()
    return "kênh chat"


class MattermostMentionWorker:
    """Poll read-only bảng `mattermost.posts` để đồng bộ @mention sang Thông báo."""

    def __init__(
        self,
        session_factory: Callable[[], Any],
        redis_client: Any = None,
        *,
        initial_lookback_ms: int = 60_000,
        batch_limit: int = 100,
    ) -> None:
        self.session_factory = session_factory
        self.redis_client = redis_client
        self.initial_lookback_ms = max(0, int(initial_lookback_ms))
        self.batch_limit = max(1, min(int(batch_limit), 500))
        self._last_cursor_ms: int | None = None

    async def _get_cursor_ms(self) -> int:
        if self._last_cursor_ms is not None:
            return self._last_cursor_ms

        if self.redis_client is not None and hasattr(self.redis_client, "get"):
            try:
                raw = self.redis_client.get(REDIS_CURSOR_KEY)
                if inspect.isawaitable(raw):
                    raw = await raw
                if raw is not None:
                    parsed = int(str(raw).strip())
                    if parsed >= 0:
                        self._last_cursor_ms = parsed
                        return parsed
            except Exception as exc:
                logger.debug("Không đọc được cursor mention từ Redis: %s", exc)

        default_ms = max(0, int(time.time() * 1000) - self.initial_lookback_ms)
        self._last_cursor_ms = default_ms
        return default_ms

    async def _save_cursor_ms(self, cursor_ms: int) -> None:
        self._last_cursor_ms = cursor_ms
        if self.redis_client is not None and hasattr(self.redis_client, "set"):
            try:
                res = self.redis_client.set(REDIS_CURSOR_KEY, str(cursor_ms))
                if inspect.isawaitable(res):
                    await res
            except Exception as exc:
                logger.debug("Không lưu được cursor mention lên Redis: %s", exc)

    async def _publish_sse_events(
        self, events: list[tuple[uuid.UUID, dict[str, Any]]]
    ) -> None:
        if (
            not events
            or self.redis_client is None
            or not hasattr(self.redis_client, "publish")
        ):
            return
        for tenant_id, item in events:
            try:
                channel = f"proteus:notifications:{tenant_id}"
                res = self.redis_client.publish(
                    channel, json.dumps(item, ensure_ascii=False, default=str)
                )
                if inspect.isawaitable(res):
                    await res
            except Exception as exc:
                logger.warning(
                    "Publish Mattermost mention SSE event thất bại (best-effort): %s",
                    exc,
                )

    async def _load_tenant_and_user_maps(self, session: Any) -> tuple[
        dict[str, uuid.UUID],
        dict[str, uuid.UUID],
        dict[str, list[tuple[uuid.UUID, uuid.UUID]]],
        dict[str, list[tuple[uuid.UUID, uuid.UUID]]],
    ]:
        team_id_to_tenant: dict[str, uuid.UUID] = {}
        team_name_to_tenant: dict[str, uuid.UUID] = {}
        mm_uid_to_users: dict[str, list[tuple[uuid.UUID, uuid.UUID]]] = {}
        email_to_users: dict[str, list[tuple[uuid.UUID, uuid.UUID]]] = {}

        tenant_rows = (
            await session.execute(
                sa_text("SELECT id, slug FROM tenants WHERE deleted_at IS NULL")
            )
        ).all()
        for t_id, slug in tenant_rows:
            if t_id and slug:
                tid = t_id if isinstance(t_id, uuid.UUID) else uuid.UUID(str(t_id))
                team_name_to_tenant[mattermost_team_name(str(slug)).lower()] = tid

        integ_rows = (await session.execute(sa_text("""
                    SELECT tenant_id, config
                    FROM tenant_integrations
                    WHERE provider = 'mattermost'
                      AND is_active = TRUE
                      AND deleted_at IS NULL
                    """))).all()
        for t_id, raw_cfg in integ_rows:
            if not t_id:
                continue
            tid = t_id if isinstance(t_id, uuid.UUID) else uuid.UUID(str(t_id))
            cfg = raw_cfg if isinstance(raw_cfg, dict) else {}
            if isinstance(raw_cfg, str) and raw_cfg.strip():
                try:
                    parsed = json.loads(raw_cfg)
                    if isinstance(parsed, dict):
                        cfg = parsed
                except Exception:
                    cfg = {}
            mm_team_id = str(cfg.get("team_id") or "").strip()
            mm_team_name = str(cfg.get("team_name") or "").strip().lower()
            if mm_team_id:
                team_id_to_tenant[mm_team_id] = tid
            if mm_team_name:
                team_name_to_tenant[mm_team_name] = tid

        user_rows = (await session.execute(sa_text("""
                    SELECT id, tenant_id, email, mattermost_user_id
                    FROM users
                    WHERE is_active = TRUE
                      AND deleted_at IS NULL
                    """))).all()
        for u_id, t_id, email, mm_uid in user_rows:
            if not u_id or not t_id:
                continue
            uid = u_id if isinstance(u_id, uuid.UUID) else uuid.UUID(str(u_id))
            tid = t_id if isinstance(t_id, uuid.UUID) else uuid.UUID(str(t_id))
            if mm_uid and str(mm_uid).strip():
                mm_uid_to_users.setdefault(str(mm_uid).strip(), []).append((uid, tid))
            if email and str(email).strip():
                email_to_users.setdefault(str(email).strip().lower(), []).append(
                    (uid, tid)
                )

        return team_id_to_tenant, team_name_to_tenant, mm_uid_to_users, email_to_users

    @staticmethod
    def _resolve_proteus_target(
        mm_user_id: str,
        mm_email: str | None,
        preferred_tenant_id: uuid.UUID | None,
        mm_uid_to_users: dict[str, list[tuple[uuid.UUID, uuid.UUID]]],
        email_to_users: dict[str, list[tuple[uuid.UUID, uuid.UUID]]],
    ) -> tuple[uuid.UUID, uuid.UUID] | None:
        candidates: list[tuple[uuid.UUID, uuid.UUID]] = []
        if mm_user_id in mm_uid_to_users:
            candidates.extend(mm_uid_to_users[mm_user_id])
        clean_email = (mm_email or "").strip().lower()
        if clean_email and clean_email in email_to_users:
            for pair in email_to_users[clean_email]:
                if pair not in candidates:
                    candidates.append(pair)
        if not candidates:
            return None
        if preferred_tenant_id is not None:
            for uid, tid in candidates:
                if tid == preferred_tenant_id:
                    return uid, tid
        return candidates[0]

    async def poll_once(self) -> dict[str, int]:
        """Quét 1 lượt tin nhắn Mattermost mới có chứa @mention và tạo thông báo."""
        since_ms = await self._get_cursor_ms()
        query_since_ms = max(0, since_ms - 1000)

        created_events: list[tuple[uuid.UUID, dict[str, Any]]] = []
        scanned = 0
        max_create_at = since_ms

        async with self.session_factory() as session:
            await set_session_tenant(session, "__system__")

            try:
                reg_res = await session.execute(
                    sa_text("SELECT to_regclass('mattermost.posts')")
                )
                has_posts_table = reg_res.scalar()
            except Exception as exc:
                logger.debug(
                    "Bỏ qua quét Mattermost mentions (lỗi kiểm tra schema): %s", exc
                )
                return {"scanned": 0, "notified": 0}

            if not has_posts_table:
                return {"scanned": 0, "notified": 0}

            post_rows = (
                await session.execute(
                    sa_text("""
                        SELECT
                            p.id,
                            p.createat,
                            p.userid,
                            p.channelid,
                            p.message,
                            p.props,
                            u.username AS author_username,
                            u.firstname AS author_firstname,
                            u.lastname AS author_lastname,
                            u.nickname AS author_nickname,
                            (b.userid IS NOT NULL) AS author_is_bot,
                            c.type AS channel_type,
                            c.displayname AS channel_displayname,
                            c.name AS channel_name,
                            t.id AS team_id,
                            t.name AS team_name
                        FROM mattermost.posts p
                        JOIN mattermost.users u ON u.id = p.userid
                        LEFT JOIN mattermost.bots b ON b.userid = u.id
                        JOIN mattermost.channels c ON c.id = p.channelid
                        LEFT JOIN mattermost.teams t ON t.id = c.teamid
                        WHERE p.createat > :since_ms
                          AND p.deleteat = 0
                          AND COALESCE(p.type, '') = ''
                          AND p.message LIKE '%@%'
                          AND u.deleteat = 0
                          AND c.deleteat = 0
                        ORDER BY p.createat ASC
                        LIMIT :batch_limit
                        """),
                    {"since_ms": query_since_ms, "batch_limit": self.batch_limit},
                )
            ).all()

            if not post_rows:
                return {"scanned": 0, "notified": 0}

            (
                team_id_to_tenant,
                team_name_to_tenant,
                mm_uid_to_users,
                email_to_users,
            ) = await self._load_tenant_and_user_maps(session)

            notif_repo = SQLAlchemyNotificationRepository(session=session)
            channel_members_cache: dict[
                str, list[tuple[str, str | None, str | None]]
            ] = {}

            for row in post_rows:
                scanned += 1
                (
                    post_id,
                    create_at,
                    author_id,
                    channel_id,
                    raw_message,
                    props_raw,
                    author_username,
                    author_firstname,
                    author_lastname,
                    author_nickname,
                    author_is_bot,
                    channel_type,
                    channel_displayname,
                    channel_name,
                    team_id,
                    team_name,
                ) = row

                create_at_int = int(create_at or 0)
                if create_at_int > max_create_at:
                    max_create_at = create_at_int

                if is_bot_or_webhook_post(
                    bool(author_is_bot), author_username, props_raw
                ):
                    continue

                is_channel_wide, mentioned_usernames = extract_mentions(raw_message)
                if not is_channel_wide and not mentioned_usernames:
                    continue

                ch_key = str(channel_id)
                if ch_key not in channel_members_cache:
                    member_rows = (
                        await session.execute(
                            sa_text("""
                                SELECT m.userid, mu.username, mu.email
                                FROM mattermost.channelmembers m
                                JOIN mattermost.users mu ON mu.id = m.userid
                                LEFT JOIN mattermost.bots mb ON mb.userid = mu.id
                                WHERE m.channelid = :channel_id
                                  AND mu.deleteat = 0
                                  AND mb.userid IS NULL
                                """),
                            {"channel_id": ch_key},
                        )
                    ).all()
                    channel_members_cache[ch_key] = [
                        (
                            str(m_uid),
                            str(m_uname).strip().lower() if m_uname else None,
                            str(m_email).strip().lower() if m_email else None,
                        )
                        for m_uid, m_uname, m_email in member_rows
                        if m_uid
                    ]

                members = channel_members_cache[ch_key]
                if not members:
                    continue

                preferred_tenant_id: uuid.UUID | None = None
                if team_id and str(team_id) in team_id_to_tenant:
                    preferred_tenant_id = team_id_to_tenant[str(team_id)]
                elif (
                    team_name and str(team_name).strip().lower() in team_name_to_tenant
                ):
                    preferred_tenant_id = team_name_to_tenant[
                        str(team_name).strip().lower()
                    ]

                sender_label = _format_sender_label(
                    author_firstname,
                    author_lastname,
                    author_nickname,
                    author_username,
                )
                channel_label = _format_channel_label(
                    channel_type, channel_displayname, channel_name
                )
                href = build_chat_href(team_name, channel_name, str(post_id))
                preview = format_message_preview(raw_message)

                notified_targets: set[tuple[uuid.UUID, uuid.UUID]] = set()
                for member_uid, member_username, member_email in members:
                    if member_uid == str(author_id):
                        continue
                    if not is_channel_wide and (
                        not member_username
                        or member_username not in mentioned_usernames
                    ):
                        continue
                    target = self._resolve_proteus_target(
                        member_uid,
                        member_email,
                        preferred_tenant_id,
                        mm_uid_to_users,
                        email_to_users,
                    )
                    if target is None or target in notified_targets:
                        continue
                    notified_targets.add(target)

                    target_user_id, target_tenant_id = target
                    title = (
                        f"{sender_label} đã nhắc mọi người trong #{channel_label}"
                        if is_channel_wide
                        else f"{sender_label} đã nhắc đến bạn trong #{channel_label}"
                    )
                    notif, created = await notif_repo.create_notification_if_new(
                        tenant_id=target_tenant_id,
                        user_id=target_user_id,
                        target_role=None,
                        category="CHAT_MENTION",
                        severity="info",
                        title=title,
                        message=preview or "Đã nhắc đến bạn trong cuộc trò chuyện.",
                        action_type="open_chat",
                        action_payload={
                            "href": href,
                            "mattermost_post_id": str(post_id),
                            "mattermost_channel_id": ch_key,
                            "channel_name": channel_label,
                            "sender_username": str(author_username or ""),
                            "sender_name": sender_label,
                            "mention_type": "channel" if is_channel_wide else "direct",
                        },
                        action_status="NONE",
                        dedup_key=f"mm_mention:{post_id}:{target_user_id}",
                    )
                    if created:
                        created_events.append((target_tenant_id, notif))

            await session.commit()

        if max_create_at > since_ms:
            await self._save_cursor_ms(max_create_at)
        await self._publish_sse_events(created_events)

        return {"scanned": scanned, "notified": len(created_events)}
