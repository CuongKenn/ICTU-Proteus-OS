# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Generic SLA Watchdog Engine — giám sát SLA tự động cho 9/9 Plugin (#938)."""

from __future__ import annotations

import inspect
import json
import logging
import re
import uuid
from collections import defaultdict
from datetime import UTC, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domain.plugin_manifest import ManifestSLARule, PluginManifest
from app.infrastructure.config import settings
from app.infrastructure.database import set_session_tenant
from app.infrastructure.models import SLAEventModel

logger = logging.getLogger(__name__)

_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_VN_TZ = timezone(timedelta(hours=7))

TERMINAL_STATE_KEYWORDS: frozenset[str] = frozenset(
    {
        "DONE",
        "CLOSED",
        "COMPLETED",
        "RESOLVED",
        "APPROVED",
        "PAID",
        "FULFILLED",
        "DISPOSED",
        "REJECTED",
        "CANCELLED",
        "PUBLISHED",
        "ARCHIVED",
        "WON",
        "LOST",
        "NO_SHOW",
        "CLOSED_WON",
        "CLOSED_LOST",
    }
)


def _is_real_sqlalchemy_session(session: Any) -> bool:
    return session is not None and type(session).__module__.startswith("sqlalchemy")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def calculate_elapsed_hours(
    created_at: datetime,
    now: datetime,
    business_hours_only: bool = False,
) -> float:
    """Tính số giờ đã trôi qua (lịch thường hoặc giờ hành chính T2–T6 08:00–17:00 UTC+7)."""
    start_utc = _ensure_utc(created_at)
    end_utc = _ensure_utc(now)
    if end_utc <= start_utc:
        return 0.0

    if not business_hours_only:
        return round((end_utc - start_utc).total_seconds() / 3600.0, 4)

    start_vn = start_utc.astimezone(_VN_TZ)
    end_vn = end_utc.astimezone(_VN_TZ)
    total_seconds = 0.0
    cur_date = start_vn.date()
    last_date = end_vn.date()

    while cur_date <= last_date:
        if cur_date.weekday() < 5:  # Mon..Fri
            win_start = datetime.combine(cur_date, time(8, 0), tzinfo=_VN_TZ)
            win_end = datetime.combine(cur_date, time(17, 0), tzinfo=_VN_TZ)
            seg_start = max(start_vn, win_start)
            seg_end = min(end_vn, win_end)
            if seg_end > seg_start:
                total_seconds += (seg_end - seg_start).total_seconds()
        cur_date += timedelta(days=1)

    return round(total_seconds / 3600.0, 4)


def calculate_due_at(
    created_at: datetime,
    resolve_hours: float,
    business_hours_only: bool = False,
) -> datetime:
    """Tính mốc hạn SLA (lịch thường 24/7 hoặc giờ hành chính T2–T6 08:00–17:00 UTC+7)."""
    start_utc = _ensure_utc(created_at)
    if resolve_hours <= 0:
        return start_utc
    if not business_hours_only:
        return start_utc + timedelta(hours=resolve_hours)

    remaining_seconds = float(resolve_hours) * 3600.0
    cur_vn = start_utc.astimezone(_VN_TZ)
    cur_date = cur_vn.date()

    # Tối đa ~5 năm lịch (phòng tránh vòng lặp vô hạn nếu resolve_hours quá lớn)
    for _ in range(366 * 5):
        if cur_date.weekday() < 5:
            win_start = datetime.combine(cur_date, time(8, 0), tzinfo=_VN_TZ)
            win_end = datetime.combine(cur_date, time(17, 0), tzinfo=_VN_TZ)
            seg_start = max(cur_vn, win_start)
            if seg_start < win_end:
                avail_seconds = (win_end - seg_start).total_seconds()
                if remaining_seconds <= avail_seconds + 1e-6:
                    due_vn = seg_start + timedelta(seconds=remaining_seconds)
                    return due_vn.astimezone(UTC)
                remaining_seconds -= avail_seconds
        cur_date += timedelta(days=1)
        cur_vn = datetime.combine(cur_date, time(8, 0), tzinfo=_VN_TZ)

    return start_utc + timedelta(hours=resolve_hours)


def infer_closed_states(manifest: PluginManifest, table: str) -> set[str]:
    """Suy ra các trạng thái đã hoàn tất (không còn tính SLA) cho 1 bảng."""
    closed: set[str] = set()
    process_cfg = getattr(manifest, "process", None)
    entity = None
    if process_cfg is not None:
        for ent in getattr(process_cfg, "entities", None) or []:
            if ent.table == table:
                entity = ent
                break

    if entity is not None:
        has_wildcard = any(tr.from_state == "*" for tr in (entity.transitions or []))
        from_states = {
            tr.from_state
            for tr in (entity.transitions or [])
            if tr.from_state and tr.from_state != "*"
        }
        for st in entity.states or []:
            if st.upper() in TERMINAL_STATE_KEYWORDS or (
                not has_wildcard and st not in from_states
            ):
                closed.add(st)
        if closed:
            return closed

    return set(TERMINAL_STATE_KEYWORDS)


def match_sla_rule(
    rules: list[ManifestSLARule],
    table: str,
    priority: str | None = None,
) -> ManifestSLARule | None:
    """Tìm rule SLA phù hợp nhất theo `(table, priority)`."""
    table_rules = [r for r in rules if r.table == table]
    if not table_rules:
        return None
    norm_prio = (
        priority.strip().upper()
        if isinstance(priority, str) and priority.strip()
        else None
    )
    if norm_prio:
        for rule in table_rules:
            if rule.priority and rule.priority.strip().upper() == norm_prio:
                return rule
    for rule in table_rules:
        if not rule.priority:
            return rule
    for fallback_prio in ("NORMAL", "MEDIUM", "P2", "P3"):
        for rule in table_rules:
            if rule.priority and rule.priority.strip().upper() == fallback_prio:
                return rule
    return table_rules[0]


def _pick_status_field(
    manifest: PluginManifest, table: str, cols: set[str]
) -> str | None:
    process_cfg = getattr(manifest, "process", None)
    if process_cfg is not None:
        for ent in getattr(process_cfg, "entities", None) or []:
            if ent.table == table and ent.status_field in cols:
                return ent.status_field
    for candidate in ("status", "stage"):
        if candidate in cols:
            return candidate
    return None


def _pick_label_field(cols: set[str]) -> str | None:
    for candidate in (
        "title",
        "subject",
        "name",
        "tieu_de",
        "so_van_ban",
        "code",
        "item_name",
        "voucher_code",
        "invoice_number",
    ):
        if candidate in cols:
            return candidate
    return None


class SLAWatchdogUseCase:
    """Engine quét SLA tự động theo `manifest.sla` cho tất cả plugin ACTIVE."""

    def __init__(
        self,
        session: AsyncSession,
        plugin_repo: Any,
        manifest_parser: Any,
        notification_repo: Any | None = None,
        mattermost_adapter: Any | None = None,
        redis_client: Any | None = None,
    ) -> None:
        self.session = session
        self.plugin_repo = plugin_repo
        self.manifest_parser = manifest_parser
        self.notification_repo = notification_repo
        self.mattermost_adapter = mattermost_adapter
        self.redis_client = redis_client

    async def _load_it_sla_overrides(self, schema_name: str) -> dict[str, float]:
        """Đọc cấu hình SLA động từ bảng `it_sla_policies` của tenant (nếu có)."""
        try:
            if _is_real_sqlalchemy_session(self.session):
                async with self.session.begin_nested():
                    tbl_res = await self.session.execute(
                        text(
                            "SELECT 1 FROM information_schema.tables "
                            "WHERE table_schema = :schema AND table_name = 'it_sla_policies'"
                        ),
                        {"schema": schema_name},
                    )
                    if not tbl_res.first():
                        return {}
                    rows = (
                        (
                            await self.session.execute(
                                text(
                                    f'SELECT priority, resolve_time_hours FROM "{schema_name}"."it_sla_policies"'
                                )
                            )
                        )
                        .mappings()
                        .all()
                    )
            else:
                tbl_res = await self.session.execute(
                    text(
                        "SELECT 1 FROM information_schema.tables "
                        "WHERE table_schema = :schema AND table_name = 'it_sla_policies'"
                    ),
                    {"schema": schema_name},
                )
                if not tbl_res.first():
                    return {}
                rows = (
                    (
                        await self.session.execute(
                            text(
                                f'SELECT priority, resolve_time_hours FROM "{schema_name}"."it_sla_policies"'
                            )
                        )
                    )
                    .mappings()
                    .all()
                )
        except Exception as exc:
            logger.debug("Bỏ qua it_sla_policies ở %s: %s", schema_name, exc)
            return {}

        overrides: dict[str, float] = {}
        for row in rows:
            prio = row.get("priority")
            raw_hours = row.get("resolve_time_hours")
            if not isinstance(prio, str) or not prio.strip():
                continue
            try:
                hours = float(raw_hours)
            except (TypeError, ValueError):
                continue
            if hours > 0:
                overrides[prio.strip().upper()] = hours
        return overrides

    async def _resolve_record_labels(
        self, tenant_id: uuid.UUID, alerts: list[dict[str, Any]]
    ) -> dict[tuple[str, str], str]:
        """Tra cứu tiêu đề thật của các hồ sơ đang cảnh báo/vi phạm SLA."""
        if not alerts:
            return {}
        schema_name = f"tenant_{tenant_id}".replace("-", "_")
        if not _IDENTIFIER_RE.match(schema_name):
            return {}

        ids_by_table: dict[str, list[str]] = defaultdict(list)
        for alert in alerts:
            tbl = alert.get("table_name")
            rid = alert.get("record_id")
            if (
                isinstance(tbl, str)
                and _IDENTIFIER_RE.match(tbl)
                and isinstance(rid, str)
                and rid
                and rid not in ids_by_table[tbl]
            ):
                ids_by_table[tbl].append(rid)

        labels: dict[tuple[str, str], str] = {}
        for tbl, rids in ids_by_table.items():
            try:
                col_res = await self.session.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = :schema AND table_name = :table"
                    ),
                    {"schema": schema_name, "table": tbl},
                )
                cols = {str(r[0]) for r in col_res.all()}
                label_col = _pick_label_field(cols)
                if not label_col or not _IDENTIFIER_RE.match(label_col):
                    continue
                rows = (
                    (
                        await self.session.execute(
                            text(
                                f'SELECT id::text AS _id, "{label_col}" AS _label '
                                f'FROM "{schema_name}"."{tbl}" '
                                "WHERE id::text = ANY(:ids)"
                            ),
                            {"ids": rids},
                        )
                    )
                    .mappings()
                    .all()
                )
                for row in rows:
                    raw_id = row.get("_id")
                    raw_label = row.get("_label")
                    if (
                        isinstance(raw_id, (str, uuid.UUID))
                        and isinstance(raw_label, str)
                        and raw_label.strip()
                    ):
                        labels[(tbl, str(raw_id))] = raw_label.strip()
            except Exception as exc:
                logger.debug(
                    "Không tra được label cho %s.%s: %s", schema_name, tbl, exc
                )
        return labels

    async def _publish_notification(
        self, tenant_id: uuid.UUID, payload: dict[str, Any] | None
    ) -> None:
        if self.redis_client is None or not payload:
            return
        try:
            channel = f"proteus:notifications:{tenant_id}"
            res = self.redis_client.publish(
                channel, json.dumps(payload, ensure_ascii=False, default=str)
            )
            if inspect.isawaitable(res):
                await res
        except Exception as exc:
            logger.warning("SLA publish notification thất bại (best-effort): %s", exc)

    async def _send_sla_alerts(
        self,
        *,
        tenant_id: uuid.UUID,
        plugin_code: str,
        plugin_display_name: str,
        table: str,
        record_id: str,
        record_label: str,
        level: str,  # "WARNING" | "BREACHED"
        elapsed_hours: float,
        resolve_hours: float,
        pct: int,
        escalate_to_role: str | None,
    ) -> None:
        is_breach = level == "BREACHED"
        title = (
            f"Vi phạm SLA ({plugin_display_name})"
            if is_breach
            else f"Cảnh báo SLA {pct}% ({plugin_display_name})"
        )
        msg = (
            f"Bản ghi `{record_label}` ({table}) đã trôi qua {elapsed_hours:.1f}h / "
            f"hạn SLA {resolve_hours:.1f}h ({pct}%)."
        )

        # 1. Persistent Notification Center
        if self.notification_repo is not None:
            try:
                if _is_real_sqlalchemy_session(self.session):
                    async with self.session.begin_nested():
                        notif = await self.notification_repo.create_notification(
                            tenant_id=tenant_id,
                            title=title,
                            message=msg,
                            target_role=escalate_to_role,
                            category="SLA_BREACH" if is_breach else "SLA_WARNING",
                            severity="error" if is_breach else "warning",
                            action_type="link",
                            action_payload={
                                "href": f"/plugins/{plugin_code}",
                                "plugin_code": plugin_code,
                                "table": table,
                                "record_id": record_id,
                                "sla_status": level,
                                "pct": pct,
                            },
                            action_status="NONE",
                            dedup_key=f"sla:{level.lower()}:{plugin_code}:{table}:{record_id}",
                        )
                else:
                    notif = await self.notification_repo.create_notification(
                        tenant_id=tenant_id,
                        title=title,
                        message=msg,
                        target_role=escalate_to_role,
                        category="SLA_BREACH" if is_breach else "SLA_WARNING",
                        severity="error" if is_breach else "warning",
                        action_type="link",
                        action_payload={
                            "href": f"/plugins/{plugin_code}",
                            "plugin_code": plugin_code,
                            "table": table,
                            "record_id": record_id,
                            "sla_status": level,
                            "pct": pct,
                        },
                        action_status="NONE",
                        dedup_key=f"sla:{level.lower()}:{plugin_code}:{table}:{record_id}",
                    )
                await self._publish_notification(tenant_id, notif)
            except Exception as notif_err:
                logger.warning(
                    "Lưu SLA notification thất bại (best-effort): %s", notif_err
                )

        # 2. Mattermost ChatOps Alert (best-effort)
        if self.mattermost_adapter is not None:
            ch_id = settings.MATTERMOST_SYSTEM_CHANNEL_ID or "system-alerts"
            if type(self.session).__module__.startswith("sqlalchemy"):
                try:
                    from app.adapters.repositories.tenant_repo import (
                        SQLAlchemyTenantRepository,
                    )
                    from app.core.use_cases.tenant_onboarding import (
                        resolve_tenant_mattermost_channel_id,
                    )

                    t_repo = SQLAlchemyTenantRepository(session=self.session)
                    ch_id = await resolve_tenant_mattermost_channel_id(
                        t_repo,
                        tenant_id,
                        mm_adapter=self.mattermost_adapter,
                        fallback=ch_id,
                    )
                except Exception:
                    pass
            icon = "🚨" if is_breach else "⚠️"
            mm_text = (
                f"{icon} **[{title}]**\n"
                f"- **Plugin:** `{plugin_code}` (`{table}`)\n"
                f"- **Hồ sơ:** {record_label} (ID: `{record_id}`)\n"
                f"- **Tiến độ SLA:** {elapsed_hours:.1f}h / {resolve_hours:.1f}h ({pct}%)\n"
                f"- **Xử lý:** [Mở {plugin_display_name}]({settings.FRONTEND_URL}/plugins/{plugin_code})"
            )
            try:
                await self.mattermost_adapter.send_message(ch_id, mm_text)
            except Exception as mm_err:
                logger.warning("Gửi Mattermost SLA alert thất bại: %s", mm_err)

    async def scan_tenant(
        self,
        tenant_id: uuid.UUID,
        plugin_codes: list[str] | None = None,
        now: datetime | None = None,
        *,
        prune_uninstalled: bool = False,
    ) -> dict[str, Any]:
        """Quét toàn bộ plugin ACTIVE có cấu hình SLA cho 1 tenant."""
        scan_now = _ensure_utc(now or datetime.now(UTC))
        await set_session_tenant(self.session, tenant_id)

        if plugin_codes is None:
            installed, _ = await self.plugin_repo.list_installed(tenant_id)
            target_codes = [p.code_name for p in installed]
        else:
            target_codes = list(plugin_codes)

        schema_name = f"tenant_{tenant_id}".replace("-", "_")
        if not _IDENTIFIER_RE.match(schema_name):
            raise ValueError(f"Tenant schema không hợp lệ: {schema_name}")

        summary = {
            "tenant_id": str(tenant_id),
            "plugins_scanned": 0,
            "checked": 0,
            "on_track": 0,
            "warnings": 0,
            "breached": 0,
            "resolved": 0,
            "resolved_late": 0,
            "pruned": 0,
            "alerts_sent": 0,
            "scanned_at": scan_now.isoformat(),
        }
        active_sla_codes: set[str] = set()

        for code in target_codes:
            try:
                manifest = self.manifest_parser.parse(code)
            except Exception as exc:
                logger.debug("Bỏ qua plugin '%s' khi quét SLA: %s", code, exc)
                continue

            sla_cfg = getattr(manifest, "sla", None)
            if sla_cfg is None or not getattr(sla_cfg, "rules", None):
                continue

            active_sla_codes.add(code)
            summary["plugins_scanned"] += 1
            allowed_tables = set(manifest.database.tables if manifest.database else [])
            rules_by_table: dict[str, list[ManifestSLARule]] = defaultdict(list)
            for rule in sla_cfg.rules:
                if (
                    rule.table
                    and rule.table in allowed_tables
                    and _IDENTIFIER_RE.match(rule.table)
                ):
                    rules_by_table[rule.table].append(rule)

            for table, table_rules in rules_by_table.items():
                col_res = await self.session.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = :schema AND table_name = :table"
                    ),
                    {"schema": schema_name, "table": table},
                )
                cols = {str(r[0]) for r in col_res.all()}
                if "id" not in cols or "created_at" not in cols:
                    continue

                status_col = _pick_status_field(manifest, table, cols)
                if not status_col or not _IDENTIFIER_RE.match(status_col):
                    continue

                effective_rules = list(table_rules)
                if code == "it-helpdesk-module" and table == "it_tickets":
                    overrides = await self._load_it_sla_overrides(schema_name)
                    if overrides:
                        seen_prios: set[str] = set()
                        updated_rules: list[ManifestSLARule] = []
                        for rule in effective_rules:
                            rp = (
                                rule.priority.strip().upper() if rule.priority else None
                            )
                            if rp:
                                seen_prios.add(rp)
                            if rp and rp in overrides:
                                updated_rules.append(
                                    rule.model_copy(
                                        update={"resolve_hours": overrides[rp]}
                                    )
                                )
                            else:
                                updated_rules.append(rule)
                        for prio, hrs in overrides.items():
                            if prio not in seen_prios:
                                updated_rules.append(
                                    ManifestSLARule(
                                        table="it_tickets",
                                        priority=prio,
                                        resolve_hours=hrs,
                                        escalate_to_role="it_manager",
                                        warning_threshold_pct=80,
                                    )
                                )
                        effective_rules = updated_rules

                closed_states = infer_closed_states(manifest, table)
                priority_col = "priority" if "priority" in cols else None
                label_col = _pick_label_field(cols)
                has_deleted_at = "deleted_at" in cols
                has_updated_at = "updated_at" in cols

                select_cols = ["id", "created_at", f'"{status_col}" AS _status']
                if priority_col:
                    select_cols.append('"priority" AS _priority')
                if label_col and _IDENTIFIER_RE.match(label_col):
                    select_cols.append(f'"{label_col}" AS _label')
                if has_updated_at:
                    select_cols.append('"updated_at" AS _updated_at')

                where_sql = "WHERE deleted_at IS NULL" if has_deleted_at else ""
                sql = text(
                    f'SELECT {", ".join(select_cols)} '
                    f'FROM "{schema_name}"."{table}" {where_sql}'
                )
                try:
                    if _is_real_sqlalchemy_session(self.session):
                        async with self.session.begin_nested():
                            rows = (await self.session.execute(sql)).mappings().all()
                    else:
                        rows = (await self.session.execute(sql)).mappings().all()
                except Exception as query_err:
                    logger.warning(
                        "Không truy vấn được %s.%s để quét SLA: %s",
                        schema_name,
                        table,
                        query_err,
                    )
                    continue

                existing_res = await self.session.execute(
                    select(SLAEventModel).where(
                        SLAEventModel.tenant_id == tenant_id,
                        SLAEventModel.plugin_code == code,
                        SLAEventModel.table_name == table,
                    )
                )
                existing_by_rid = {m.record_id: m for m in existing_res.scalars().all()}
                active_open_rids: set[str] = set()
                closed_rids: dict[str, datetime | None] = {}

                for row in rows:
                    rid = str(row["id"])
                    row_status = str(row.get("_status") or "").strip()
                    if (
                        row_status in closed_states
                        or row_status.upper() in closed_states
                    ):
                        raw_upd = row.get("_updated_at")
                        closed_rids[rid] = (
                            raw_upd if isinstance(raw_upd, datetime) else None
                        )
                        continue

                    created_at = row.get("created_at")
                    if not isinstance(created_at, datetime):
                        continue

                    prio = row.get("_priority")
                    matched_rule = match_sla_rule(effective_rules, table, prio)
                    if matched_rule is None:
                        continue

                    active_open_rids.add(rid)
                    summary["checked"] += 1

                    elapsed_hours = calculate_elapsed_hours(
                        created_at,
                        scan_now,
                        business_hours_only=bool(sla_cfg.business_hours_only),
                    )
                    resolve_hours = float(matched_rule.resolve_hours)
                    warn_pct = int(matched_rule.warning_threshold_pct or 80)
                    pct = (
                        int(round((elapsed_hours / resolve_hours) * 100))
                        if resolve_hours > 0
                        else 0
                    )

                    if elapsed_hours >= resolve_hours:
                        sla_status = "BREACHED"
                        summary["breached"] += 1
                    elif pct >= warn_pct:
                        sla_status = "WARNING"
                        summary["warnings"] += 1
                    else:
                        sla_status = "ON_TRACK"
                        summary["on_track"] += 1

                    due_at = calculate_due_at(
                        created_at,
                        resolve_hours,
                        business_hours_only=bool(sla_cfg.business_hours_only),
                    )
                    existing = existing_by_rid.get(rid)
                    notified_warning_at = (
                        existing.notified_warning_at if existing else None
                    )
                    notified_breach_at = (
                        existing.notified_breach_at if existing else None
                    )

                    record_label = str(row.get("_label") or f"#{rid[:8]}")
                    if sla_status == "BREACHED" and notified_breach_at is None:
                        await self._send_sla_alerts(
                            tenant_id=tenant_id,
                            plugin_code=code,
                            plugin_display_name=manifest.display_name or code,
                            table=table,
                            record_id=rid,
                            record_label=record_label,
                            level="BREACHED",
                            elapsed_hours=elapsed_hours,
                            resolve_hours=resolve_hours,
                            pct=pct,
                            escalate_to_role=matched_rule.escalate_to_role,
                        )
                        notified_breach_at = scan_now
                        summary["alerts_sent"] += 1
                    elif sla_status == "WARNING" and notified_warning_at is None:
                        await self._send_sla_alerts(
                            tenant_id=tenant_id,
                            plugin_code=code,
                            plugin_display_name=manifest.display_name or code,
                            table=table,
                            record_id=rid,
                            record_label=record_label,
                            level="WARNING",
                            elapsed_hours=elapsed_hours,
                            resolve_hours=resolve_hours,
                            pct=pct,
                            escalate_to_role=matched_rule.escalate_to_role,
                        )
                        notified_warning_at = scan_now
                        summary["alerts_sent"] += 1

                    upsert_stmt = (
                        pg_insert(SLAEventModel)
                        .values(
                            id=uuid.uuid4(),
                            tenant_id=tenant_id,
                            plugin_code=code,
                            table_name=table,
                            record_id=rid,
                            priority=str(prio) if prio is not None else None,
                            status=sla_status,
                            resolve_hours=resolve_hours,
                            elapsed_hours=elapsed_hours,
                            warning_threshold_pct=warn_pct,
                            escalate_to_role=matched_rule.escalate_to_role,
                            due_at=due_at,
                            notified_warning_at=notified_warning_at,
                            notified_breach_at=notified_breach_at,
                            resolved_at=None,
                            created_at=scan_now,
                            updated_at=scan_now,
                        )
                        .on_conflict_do_update(
                            constraint="uq_sla_events_tenant_record",
                            set_={
                                "priority": str(prio) if prio is not None else None,
                                "status": sla_status,
                                "resolve_hours": resolve_hours,
                                "elapsed_hours": elapsed_hours,
                                "warning_threshold_pct": warn_pct,
                                "escalate_to_role": matched_rule.escalate_to_role,
                                "due_at": due_at,
                                "notified_warning_at": notified_warning_at,
                                "notified_breach_at": notified_breach_at,
                                "resolved_at": None,
                                "updated_at": scan_now,
                            },
                        )
                    )
                    await self.session.execute(upsert_stmt)

                # Đánh dấu hoàn thành (phân biệt đúng hạn RESOLVED vs trễ hạn RESOLVED_LATE)
                # và dọn SLA event mồ côi nếu bản ghi gốc đã bị xóa.
                for rid, ev in existing_by_rid.items():
                    if rid in active_open_rids:
                        continue
                    if rid in closed_rids:
                        if ev.status not in ("RESOLVED", "RESOLVED_LATE"):
                            closed_at = closed_rids[rid] or scan_now
                            was_late = (
                                ev.status == "BREACHED"
                                or ev.notified_breach_at is not None
                                or (
                                    ev.due_at is not None
                                    and _ensure_utc(closed_at) > _ensure_utc(ev.due_at)
                                )
                            )
                            ev.status = "RESOLVED_LATE" if was_late else "RESOLVED"
                            ev.resolved_at = _ensure_utc(closed_at)
                            ev.updated_at = scan_now
                            summary["resolved"] += 1
                            if was_late:
                                summary["resolved_late"] += 1
                    else:
                        ev_id = getattr(ev, "id", None)
                        if ev_id is not None:
                            await self.session.execute(
                                delete(SLAEventModel).where(SLAEventModel.id == ev_id)
                            )
                        summary["pruned"] += 1

        # Dọn SLA event của các plugin đã gỡ bỏ hoặc không còn bật SLA khi quét toàn tenant
        if plugin_codes is None or prune_uninstalled:
            if active_sla_codes:
                del_stmt = delete(SLAEventModel).where(
                    SLAEventModel.tenant_id == tenant_id,
                    SLAEventModel.plugin_code.notin_(active_sla_codes),
                )
            else:
                del_stmt = delete(SLAEventModel).where(
                    SLAEventModel.tenant_id == tenant_id
                )
            del_res = await self.session.execute(del_stmt)
            rowcount = getattr(del_res, "rowcount", 0)
            if isinstance(rowcount, int) and rowcount > 0:
                summary["pruned"] += rowcount

        return summary

    async def scan_all_tenants(self, now: datetime | None = None) -> dict[str, Any]:
        """Quét SLA cho tất cả tenant có plugin ACTIVE."""
        installations = await self.plugin_repo.list_all_active_installations()
        by_tenant: dict[uuid.UUID, list[str]] = defaultdict(list)
        for tid, code in installations:
            by_tenant[tid].append(code)

        aggregate = {
            "tenants_scanned": 0,
            "checked": 0,
            "warnings": 0,
            "breached": 0,
            "resolved": 0,
            "resolved_late": 0,
            "pruned": 0,
            "alerts_sent": 0,
        }
        for tid, codes in by_tenant.items():
            try:
                if _is_real_sqlalchemy_session(self.session):
                    async with self.session.begin_nested():
                        res = await self.scan_tenant(
                            tid,
                            plugin_codes=codes,
                            now=now,
                            prune_uninstalled=True,
                        )
                else:
                    res = await self.scan_tenant(
                        tid,
                        plugin_codes=codes,
                        now=now,
                        prune_uninstalled=True,
                    )
                aggregate["tenants_scanned"] += 1
                aggregate["checked"] += res["checked"]
                aggregate["warnings"] += res["warnings"]
                aggregate["breached"] += res["breached"]
                aggregate["resolved"] += res["resolved"]
                aggregate["resolved_late"] += res["resolved_late"]
                aggregate["pruned"] += res["pruned"]
                aggregate["alerts_sent"] += res["alerts_sent"]
            except Exception as exc:
                logger.error(
                    "[SLA Watchdog] Lỗi quét tenant %s: %s", tid, exc, exc_info=True
                )
        return aggregate

    async def get_compliance_summary(self, tenant_id: uuid.UUID) -> dict[str, Any]:
        """Tổng hợp tỷ lệ tuân thủ SLA theo plugin cho Dashboard / Launchpad."""
        installed, _ = await self.plugin_repo.list_installed(tenant_id)
        plugin_meta: dict[str, dict[str, Any]] = {}
        for p in installed:
            try:
                manifest = self.manifest_parser.parse(p.code_name)
                sla_cfg = getattr(manifest, "sla", None)
                if sla_cfg and getattr(sla_cfg, "rules", None):
                    plugin_meta[p.code_name] = {
                        "plugin_code": p.code_name,
                        "display_name": manifest.display_name
                        or p.display_name
                        or p.code_name,
                        "business_hours_only": bool(sla_cfg.business_hours_only),
                        "rules_count": len(sla_cfg.rules),
                        "on_track": 0,
                        "warning": 0,
                        "breached": 0,
                        "resolved": 0,
                        "resolved_late": 0,
                    }
            except Exception:
                continue

        res = await self.session.execute(
            select(SLAEventModel)
            .where(SLAEventModel.tenant_id == tenant_id)
            .order_by(SLAEventModel.updated_at.desc())
        )
        events = list(res.scalars().all())

        totals = {
            "tracked": 0,
            "on_track": 0,
            "warning": 0,
            "breached": 0,
            "resolved": 0,
            "resolved_late": 0,
        }
        candidate_alerts: list[tuple[int, int, float, dict[str, Any]]] = []
        last_scanned_dt: datetime | None = None

        for ev in events:
            # Chỉ thống kê các plugin đang được cài đặt & ACTIVE
            bucket = plugin_meta.get(ev.plugin_code)
            if bucket is None:
                continue

            ev_upd = getattr(ev, "updated_at", None)
            if isinstance(ev_upd, datetime):
                ev_upd_utc = _ensure_utc(ev_upd)
                if last_scanned_dt is None or ev_upd_utc > last_scanned_dt:
                    last_scanned_dt = ev_upd_utc

            totals["tracked"] += 1
            st = (ev.status or "").upper()
            if st == "BREACHED":
                totals["breached"] += 1
                bucket["breached"] += 1
            elif st == "WARNING":
                totals["warning"] += 1
                bucket["warning"] += 1
            elif st == "RESOLVED_LATE":
                totals["resolved_late"] += 1
                bucket["resolved_late"] += 1
            elif st == "RESOLVED":
                totals["resolved"] += 1
                bucket["resolved"] += 1
            else:
                totals["on_track"] += 1
                bucket["on_track"] += 1

            if st in ("WARNING", "BREACHED"):
                pct = (
                    int(round((ev.elapsed_hours / ev.resolve_hours) * 100))
                    if ev.resolve_hours > 0
                    else 0
                )
                alert_item = {
                    "id": str(ev.id),
                    "plugin_code": ev.plugin_code,
                    "plugin_display_name": bucket["display_name"],
                    "table_name": ev.table_name,
                    "record_id": ev.record_id,
                    "priority": ev.priority,
                    "status": st,
                    "elapsed_hours": round(float(ev.elapsed_hours), 2),
                    "resolve_hours": round(float(ev.resolve_hours), 2),
                    "pct": pct,
                    "due_at": ev.due_at.isoformat() if ev.due_at else None,
                    "escalate_to_role": getattr(ev, "escalate_to_role", None),
                    "business_hours_only": bucket["business_hours_only"],
                }
                severity_rank = 0 if st == "BREACHED" else 1
                candidate_alerts.append(
                    (severity_rank, -pct, -float(ev.elapsed_hours), alert_item)
                )

        candidate_alerts.sort(key=lambda item: (item[0], item[1], item[2]))
        recent_alerts = [item[3] for item in candidate_alerts[:10]]
        if recent_alerts:
            labels = await self._resolve_record_labels(tenant_id, recent_alerts)
            for alert in recent_alerts:
                rid = str(alert["record_id"])
                alert["record_label"] = (
                    labels.get((alert["table_name"], rid)) or f"#{rid[:8]}"
                )

        by_plugin: list[dict[str, Any]] = []
        for _code, b in sorted(plugin_meta.items()):
            total_p = (
                b["on_track"]
                + b["warning"]
                + b["breached"]
                + b["resolved"]
                + b["resolved_late"]
            )
            compliant_p = b["on_track"] + b["warning"] + b["resolved"]
            compliance_pct = (
                round((compliant_p / total_p) * 100.0, 1) if total_p > 0 else None
            )
            by_plugin.append(
                {
                    **b,
                    "total": total_p,
                    "compliance_pct": compliance_pct,
                }
            )

        total_all = totals["tracked"]
        compliant_all = totals["on_track"] + totals["warning"] + totals["resolved"]
        overall_compliance_pct = (
            round((compliant_all / total_all) * 100.0, 1) if total_all > 0 else None
        )

        return {
            "tenant_id": str(tenant_id),
            "overall_compliance_pct": overall_compliance_pct,
            "last_scanned_at": (
                last_scanned_dt.isoformat() if last_scanned_dt else None
            ),
            "totals": totals,
            "by_plugin": by_plugin,
            "recent_alerts": recent_alerts,
        }
