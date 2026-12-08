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

from sqlalchemy import select, text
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
            "alerts_sent": 0,
        }

        for code in target_codes:
            try:
                manifest = self.manifest_parser.parse(code)
            except Exception as exc:
                logger.debug("Bỏ qua plugin '%s' khi quét SLA: %s", code, exc)
                continue

            sla_cfg = getattr(manifest, "sla", None)
            if sla_cfg is None or not getattr(sla_cfg, "rules", None):
                continue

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

                closed_states = infer_closed_states(manifest, table)
                priority_col = "priority" if "priority" in cols else None
                label_col = _pick_label_field(cols)
                has_deleted_at = "deleted_at" in cols

                select_cols = ["id", "created_at", f'"{status_col}" AS _status']
                if priority_col:
                    select_cols.append('"priority" AS _priority')
                if label_col and _IDENTIFIER_RE.match(label_col):
                    select_cols.append(f'"{label_col}" AS _label')

                where_sql = "WHERE deleted_at IS NULL" if has_deleted_at else ""
                sql = text(
                    f'SELECT {", ".join(select_cols)} '
                    f'FROM "{schema_name}"."{table}" {where_sql}'
                )
                try:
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

                for row in rows:
                    rid = str(row["id"])
                    row_status = str(row.get("_status") or "").strip()
                    if (
                        row_status in closed_states
                        or row_status.upper() in closed_states
                    ):
                        continue

                    created_at = row.get("created_at")
                    if not isinstance(created_at, datetime):
                        continue

                    prio = row.get("_priority")
                    matched_rule = match_sla_rule(table_rules, table, prio)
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

                    due_at = _ensure_utc(created_at) + timedelta(hours=resolve_hours)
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

                # Đánh dấu các SLA event trước đó nay đã hoàn thành/đóng -> RESOLVED
                for rid, ev in existing_by_rid.items():
                    if ev.status != "RESOLVED" and rid not in active_open_rids:
                        ev.status = "RESOLVED"
                        ev.resolved_at = scan_now
                        ev.updated_at = scan_now
                        summary["resolved"] += 1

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
            "alerts_sent": 0,
        }
        for tid, codes in by_tenant.items():
            try:
                res = await self.scan_tenant(tid, plugin_codes=codes, now=now)
                aggregate["tenants_scanned"] += 1
                aggregate["checked"] += res["checked"]
                aggregate["warnings"] += res["warnings"]
                aggregate["breached"] += res["breached"]
                aggregate["resolved"] += res["resolved"]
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
            "tracked": len(events),
            "on_track": 0,
            "warning": 0,
            "breached": 0,
            "resolved": 0,
        }
        recent_alerts: list[dict[str, Any]] = []

        for ev in events:
            bucket = plugin_meta.setdefault(
                ev.plugin_code,
                {
                    "plugin_code": ev.plugin_code,
                    "display_name": ev.plugin_code,
                    "business_hours_only": False,
                    "rules_count": 0,
                    "on_track": 0,
                    "warning": 0,
                    "breached": 0,
                    "resolved": 0,
                },
            )
            st = (ev.status or "").upper()
            if st == "BREACHED":
                totals["breached"] += 1
                bucket["breached"] += 1
            elif st == "WARNING":
                totals["warning"] += 1
                bucket["warning"] += 1
            elif st == "RESOLVED":
                totals["resolved"] += 1
                bucket["resolved"] += 1
            else:
                totals["on_track"] += 1
                bucket["on_track"] += 1

            if st in ("WARNING", "BREACHED") and len(recent_alerts) < 10:
                pct = (
                    int(round((ev.elapsed_hours / ev.resolve_hours) * 100))
                    if ev.resolve_hours > 0
                    else 0
                )
                recent_alerts.append(
                    {
                        "id": str(ev.id),
                        "plugin_code": ev.plugin_code,
                        "table_name": ev.table_name,
                        "record_id": ev.record_id,
                        "priority": ev.priority,
                        "status": st,
                        "elapsed_hours": round(float(ev.elapsed_hours), 2),
                        "resolve_hours": round(float(ev.resolve_hours), 2),
                        "pct": pct,
                        "due_at": ev.due_at.isoformat() if ev.due_at else None,
                    }
                )

        by_plugin: list[dict[str, Any]] = []
        for code, b in sorted(plugin_meta.items()):
            total_p = b["on_track"] + b["warning"] + b["breached"] + b["resolved"]
            compliant_p = b["on_track"] + b["warning"] + b["resolved"]
            compliance_pct = (
                round((compliant_p / total_p) * 100.0, 1) if total_p > 0 else 100.0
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
            round((compliant_all / total_all) * 100.0, 1) if total_all > 0 else 100.0
        )

        return {
            "tenant_id": str(tenant_id),
            "overall_compliance_pct": overall_compliance_pct,
            "totals": totals,
            "by_plugin": by_plugin,
            "recent_alerts": recent_alerts,
        }
