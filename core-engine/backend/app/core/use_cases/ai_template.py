# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Core Use Case — AI Agent Templates (Gems CRUD + RBAC).

from __future__ import annotations

import re
import uuid
from typing import Any

from app.core.domain.entities import TenantContext
from app.core.domain.permissions import has_admin_role, has_wildcard_permission

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MANAGE_PERMISSION = "ai.templates.manage"


def _normalize_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in values:
        v = str(raw).strip()
        if v and v not in seen:
            seen.add(v)
            cleaned.append(v)
    return cleaned


class AIAgentTemplateUseCase:
    def __init__(self, template_repo: Any, role_repo: Any = None):
        self.template_repo = template_repo
        self.role_repo = role_repo

    async def _require_manage_permission(self, ctx: TenantContext) -> None:
        if has_admin_role(ctx.roles):
            return
        if self.role_repo is not None:
            perms = await self.role_repo.get_user_permissions(
                ctx.user_id, tenant_id=ctx.tenant_id
            )
            if has_wildcard_permission(perms):
                return
            normalized = {p.replace(":", ".") for p in (perms or [])}
            if MANAGE_PERMISSION in normalized:
                return
        raise PermissionError(
            "Chỉ quản trị viên hoặc người có quyền 'ai.templates.manage' "
            "mới được chỉnh sửa AI Agent Template."
        )

    async def list_templates(
        self, ctx: TenantContext, active_only: bool = False
    ) -> list[dict[str, Any]]:
        templates = await self.template_repo.list_for_tenant(
            ctx.tenant_id, active_only=active_only
        )
        if not templates and hasattr(self.template_repo, "ensure_default_templates"):
            await self.template_repo.ensure_default_templates(ctx.tenant_id)
            templates = await self.template_repo.list_for_tenant(
                ctx.tenant_id, active_only=active_only
            )
        return templates

    async def get_template(
        self, ctx: TenantContext, template_id: uuid.UUID
    ) -> dict[str, Any]:
        tpl = await self.template_repo.get_by_id(ctx.tenant_id, template_id)
        if tpl is None:
            raise LookupError("Không tìm thấy AI Agent Template.")
        return tpl

    async def create_template(
        self, ctx: TenantContext, payload: dict[str, Any]
    ) -> dict[str, Any]:
        await self._require_manage_permission(ctx)
        slug = str(payload.get("slug") or "").strip().lower()
        name = str(payload.get("name") or "").strip()
        system_prompt = str(payload.get("system_prompt") or "").strip()
        if not slug or not _SLUG_RE.match(slug):
            raise ValueError(
                "Slug chỉ được chứa chữ thường, số và dấu gạch ngang (vd: cskh-pro)."
            )
        if not name:
            raise ValueError("Tên template không được để trống.")
        if not system_prompt:
            raise ValueError("system_prompt không được để trống.")

        existing = await self.template_repo.get_by_slug(ctx.tenant_id, slug)
        if existing is not None:
            raise ValueError(f"Slug '{slug}' đã tồn tại trong tổ chức.")

        return await self.template_repo.create(
            tenant_id=ctx.tenant_id,
            slug=slug,
            name=name,
            description=(str(payload.get("description") or "").strip() or None),
            system_prompt=system_prompt,
            collection_ids=_normalize_list(payload.get("collection_ids")),
            allowed_actions=_normalize_list(payload.get("allowed_actions")),
            is_default=bool(payload.get("is_default", False)),
            is_active=bool(payload.get("is_active", True)),
            created_by=ctx.user_id,
        )

    async def update_template(
        self, ctx: TenantContext, template_id: uuid.UUID, payload: dict[str, Any]
    ) -> dict[str, Any]:
        await self._require_manage_permission(ctx)
        current = await self.template_repo.get_by_id(ctx.tenant_id, template_id)
        if current is None:
            raise LookupError("Không tìm thấy AI Agent Template.")

        updates: dict[str, Any] = {}
        if "slug" in payload and payload["slug"] is not None:
            slug = str(payload["slug"]).strip().lower()
            if not slug or not _SLUG_RE.match(slug):
                raise ValueError("Slug không hợp lệ.")
            other = await self.template_repo.get_by_slug(ctx.tenant_id, slug)
            if other is not None and str(other["id"]) != str(template_id):
                raise ValueError(f"Slug '{slug}' đã được template khác sử dụng.")
            updates["slug"] = slug
        if "name" in payload and payload["name"] is not None:
            name = str(payload["name"]).strip()
            if not name:
                raise ValueError("Tên template không được để trống.")
            updates["name"] = name
        if "description" in payload:
            updates["description"] = (
                str(payload["description"]).strip()
                if payload["description"] is not None
                else None
            )
        if "system_prompt" in payload and payload["system_prompt"] is not None:
            sp = str(payload["system_prompt"]).strip()
            if not sp:
                raise ValueError("system_prompt không được để trống.")
            updates["system_prompt"] = sp
        if "collection_ids" in payload and payload["collection_ids"] is not None:
            updates["collection_ids"] = _normalize_list(payload["collection_ids"])
        if "allowed_actions" in payload and payload["allowed_actions"] is not None:
            updates["allowed_actions"] = _normalize_list(payload["allowed_actions"])
        if "is_default" in payload and payload["is_default"] is not None:
            updates["is_default"] = bool(payload["is_default"])
        if "is_active" in payload and payload["is_active"] is not None:
            updates["is_active"] = bool(payload["is_active"])

        updated = await self.template_repo.update(ctx.tenant_id, template_id, updates)
        if updated is None:
            raise LookupError("Không tìm thấy AI Agent Template.")
        return updated

    async def delete_template(self, ctx: TenantContext, template_id: uuid.UUID) -> None:
        await self._require_manage_permission(ctx)
        deleted = await self.template_repo.delete(ctx.tenant_id, template_id)
        if not deleted:
            raise LookupError("Không tìm thấy AI Agent Template.")
