# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Public Intake Form Use Case — Cổng tiếp nhận ticket công khai (DX-Ticket Ch. 6.2.1)."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.repositories.base import (
    AbstractAuditLogRepository,
    AbstractPluginRepository,
    AbstractTenantRepository,
)
from app.core.domain.entities import PluginStatus, TenantEntity
from app.core.domain.exceptions import (
    DSLInvalidParametersError,
    PluginNotFoundError,
    TenantNotFoundError,
)
from app.infrastructure.database import set_session_tenant

logger = logging.getLogger(__name__)

_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_SCHEMA_PATTERN = re.compile(r"^tenant_[a-zA-Z0-9_]+$")
_DEFAULT_CATEGORY_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")
_DEFAULT_SLA_HOURS: dict[str, int] = {
    "P1": 1,
    "P2": 4,
    "P3": 24,
    "P4": 72,
}


def _tenant_schema(tenant_id: uuid.UUID) -> str:
    schema = f"tenant_{tenant_id}".replace("-", "_")
    if not _SCHEMA_PATTERN.match(schema):
        raise DSLInvalidParametersError("Tenant schema không hợp lệ.")
    return schema


class PublicIntakeUseCase:
    """Tiếp nhận ticket hỗ trợ không cần đăng nhập và tự động khớp khách hàng CRM."""

    def __init__(
        self,
        *,
        tenant_repo: AbstractTenantRepository,
        plugin_repo: AbstractPluginRepository,
        audit_log_repo: AbstractAuditLogRepository,
        session: AsyncSession,
    ) -> None:
        self.tenant_repo = tenant_repo
        self.plugin_repo = plugin_repo
        self.audit_log_repo = audit_log_repo
        self.session = session

    async def _resolve_active_helpdesk_tenant(self, tenant_slug: str) -> TenantEntity:
        clean_slug = (tenant_slug or "").strip().lower()
        if not _SLUG_PATTERN.match(clean_slug):
            raise TenantNotFoundError("Định danh tổ chức (tenant_slug) không hợp lệ.")

        await set_session_tenant(self.session, "__system__")
        tenant = await self.tenant_repo.get_by_slug(clean_slug)
        if not tenant or not tenant.is_active:
            raise TenantNotFoundError(
                f"Không tìm thấy tổ chức hoạt động với mã '{clean_slug}'."
            )

        await set_session_tenant(self.session, tenant.id)
        plugin = await self.plugin_repo.get_by_code_name("it-helpdesk-module")
        if not plugin:
            raise PluginNotFoundError(
                "Cổng tiếp nhận hỗ trợ (it-helpdesk-module) chưa được kích hoạt cho tổ chức này."
            )
        install_status = await self.plugin_repo.get_installation_status(
            tenant.id, plugin.id
        )
        if install_status != PluginStatus.ACTIVE:
            raise PluginNotFoundError(
                "Cổng tiếp nhận hỗ trợ (it-helpdesk-module) chưa được kích hoạt cho tổ chức này."
            )
        return tenant

    async def _list_categories(self, schema: str) -> list[dict[str, Any]]:
        try:
            async with self.session.begin_nested():
                res = await self.session.execute(
                    text(
                        f'SELECT id, name, description FROM "{schema}"."it_categories" '
                        "ORDER BY name ASC"
                    )
                )
                return [
                    {
                        "id": str(row["id"]),
                        "name": row["name"],
                        "description": row["description"],
                    }
                    for row in res.mappings().all()
                ]
        except Exception as exc:
            logger.warning("Không thể đọc danh mục it_categories ở %s: %s", schema, exc)
            return []

    async def _match_crm_customer(
        self,
        schema: str,
        *,
        email: str,
        phone: str | None,
    ) -> dict[str, str] | None:
        """Tự động đối chiếu người gửi với danh bạ CRM của tenant (best-effort)."""
        clean_email = email.strip().lower()
        clean_phone = (phone or "").strip() or None
        try:
            async with self.session.begin_nested():
                res = await self.session.execute(
                    text(
                        f"SELECT c.id AS contact_id, c.name AS contact_name, "
                        f"cu.id AS customer_id, cu.name AS customer_name "
                        f'FROM "{schema}"."crm_contacts" c '
                        f'JOIN "{schema}"."crm_customers" cu ON cu.id = c.customer_id '
                        f"WHERE LOWER(c.email) = :email "
                        f"OR (:phone IS NOT NULL AND c.phone = :phone) "
                        f"LIMIT 1"
                    ),
                    {"email": clean_email, "phone": clean_phone},
                )
                row = res.mappings().first()
                if not row:
                    return None
                return {
                    "contact_id": str(row["contact_id"]),
                    "contact_name": str(row["contact_name"]),
                    "customer_id": str(row["customer_id"]),
                    "customer_name": str(row["customer_name"]),
                }
        except Exception:
            # CRM module chưa cài hoặc không có bảng crm_contacts — bỏ qua an toàn
            return None

    async def _resolve_sla_hours(self, schema: str, priority: str) -> int:
        fallback = _DEFAULT_SLA_HOURS.get(priority, 24)
        try:
            async with self.session.begin_nested():
                res = await self.session.execute(
                    text(
                        f'SELECT resolve_time_hours FROM "{schema}"."it_sla_policies" '
                        "WHERE priority = :priority LIMIT 1"
                    ),
                    {"priority": priority},
                )
                row = res.first()
                if row and isinstance(row[0], int) and row[0] > 0:
                    return int(row[0])
        except Exception:
            pass
        return fallback

    async def get_portal_metadata(self, tenant_slug: str) -> dict[str, Any]:
        tenant = await self._resolve_active_helpdesk_tenant(tenant_slug)
        schema = _tenant_schema(tenant.id)
        categories = await self._list_categories(schema)
        return {
            "tenant_slug": tenant.slug,
            "tenant_name": tenant.name,
            "categories": categories,
            "priorities": ["P1", "P2", "P3", "P4"],
        }

    async def submit_ticket(
        self,
        tenant_slug: str,
        *,
        reporter_name: str,
        reporter_email: str,
        reporter_phone: str | None = None,
        title: str,
        description: str,
        priority: str = "P3",
        category_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        norm_priority = (priority or "P3").strip().upper()
        if norm_priority not in _DEFAULT_SLA_HOURS:
            raise DSLInvalidParametersError(
                f"Mức ưu tiên '{priority}' không hợp lệ (chấp nhận P1, P2, P3, P4)."
            )

        clean_name = (reporter_name or "").strip()
        clean_email = (reporter_email or "").strip().lower()
        clean_title = (title or "").strip()
        clean_desc = (description or "").strip()
        if not clean_name or not clean_email or not clean_title or not clean_desc:
            raise DSLInvalidParametersError(
                "Họ tên, email, tiêu đề và mô tả không được để trống."
            )

        tenant = await self._resolve_active_helpdesk_tenant(tenant_slug)
        schema = _tenant_schema(tenant.id)

        categories = await self._list_categories(schema)
        resolved_category_id = category_id
        if resolved_category_id is not None:
            valid_ids = {c["id"] for c in categories}
            if valid_ids and str(resolved_category_id) not in valid_ids:
                raise DSLInvalidParametersError(
                    "Danh mục hỗ trợ (category_id) không tồn tại."
                )
        elif categories:
            resolved_category_id = uuid.UUID(str(categories[0]["id"]))
        else:
            resolved_category_id = _DEFAULT_CATEGORY_ID

        matched = await self._match_crm_customer(
            schema, email=clean_email, phone=reporter_phone
        )

        sla_hours = await self._resolve_sla_hours(schema, norm_priority)
        now = datetime.now(UTC)
        sla_deadline = now + timedelta(hours=sla_hours)

        ticket_id = uuid.uuid4()
        ticket_code = f"DXT-{ticket_id.hex[:8].upper()}"
        requester_id = (
            uuid.UUID(matched["customer_id"])
            if matched
            else uuid.uuid5(uuid.NAMESPACE_URL, f"proteus:external:{clean_email}")
        )

        header_lines = [
            f"[Public Intake | Mã: {ticket_code}]",
            f"Người gửi: {clean_name} <{clean_email}>",
        ]
        if reporter_phone and reporter_phone.strip():
            header_lines.append(f"Điện thoại: {reporter_phone.strip()}")
        if matched:
            header_lines.append(
                f"Khách hàng CRM khớp tự động: {matched['customer_name']} "
                f"(Liên hệ: {matched['contact_name']})"
            )
        enriched_description = "\n".join(header_lines) + "\n\n" + clean_desc

        await self.session.execute(
            text(
                f'INSERT INTO "{schema}"."it_tickets" '
                "(id, requester_id, category_id, title, description, priority, "
                "status, sla_deadline, escalated) "
                "VALUES (:id, :requester_id, :category_id, :title, :description, "
                ":priority, :status, :sla_deadline, :escalated)"
            ),
            {
                "id": ticket_id,
                "requester_id": requester_id,
                "category_id": resolved_category_id,
                "title": clean_title,
                "description": enriched_description,
                "priority": norm_priority,
                "status": "OPEN",
                "sla_deadline": sla_deadline,
                "escalated": False,
            },
        )

        try:
            await self.audit_log_repo.insert_log(
                tenant_id=tenant.id,
                actor_type="external",
                action="public.intake.ticket_created",
                resource_type="it_ticket",
                resource_id=ticket_id,
                status="success",
                payload={
                    "ticket_code": ticket_code,
                    "priority": norm_priority,
                    "crm_matched": bool(matched),
                },
                result={
                    "matched_customer_id": matched["customer_id"] if matched else None,
                    "sla_hours": sla_hours,
                },
                ip_address=ip_address,
            )
        except Exception as exc:
            logger.warning("Không thể ghi audit log cho public intake: %s", exc)

        await self.session.commit()

        return {
            "ticket_id": str(ticket_id),
            "ticket_code": ticket_code,
            "tenant_slug": tenant.slug,
            "tenant_name": tenant.name,
            "title": clean_title,
            "priority": norm_priority,
            "status": "OPEN",
            "sla_deadline": sla_deadline.isoformat(),
            "matched_customer_id": matched["customer_id"] if matched else None,
            "matched_customer_name": matched["customer_name"] if matched else None,
            "matched_contact_name": matched["contact_name"] if matched else None,
        }
