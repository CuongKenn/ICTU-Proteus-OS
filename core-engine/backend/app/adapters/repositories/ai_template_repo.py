# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Adapter — AI Agent Template Repository (ai_agent_templates).

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import and_, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import AIAgentTemplateModel

DEFAULT_AI_TEMPLATES: list[dict[str, Any]] = [
    {
        "slug": "cskh",
        "name": "Trợ lý CSKH & Support",
        "description": (
            "Hỗ trợ khách hàng, tra cứu hợp đồng/ticket và gợi ý phản hồi chuẩn lịch sự."
        ),
        "system_prompt": (
            "Bạn là Trợ lý CSKH của doanh nghiệp. Trả lời lịch sự, rõ ràng bằng "
            "tiếng Việt, ưu tiên tra cứu kho tri thức CSKH và ticket trước khi trả "
            "lời. Không tự ý thực hiện thao tác thay đổi dữ liệu nhạy cảm nếu không "
            "được phép."
        ),
        "collection_ids": [],
        "allowed_actions": [
            "core.chat.reply",
            "core.knowledge.search",
            "crm.customers.list",
            "it.tickets.list",
        ],
        "is_default": True,
        "is_active": True,
    },
    {
        "slug": "phap-che",
        "name": "Trợ lý Pháp chế & Tuân thủ",
        "description": (
            "Tra cứu quy định nội bộ, điều khoản hợp đồng và đối chiếu nguồn chính xác."
        ),
        "system_prompt": (
            "Bạn là Trợ lý Pháp chế & Tuân thủ. Mọi nhận định phải bám sát trích dẫn "
            "từ kho tri thức nội bộ và văn bản quy phạm. Tuyệt đối không suy diễn "
            "hoặc bịa điều khoản khi không có nguồn."
        ),
        "collection_ids": [],
        "allowed_actions": [
            "core.chat.reply",
            "core.knowledge.search",
        ],
        "is_default": False,
        "is_active": True,
    },
    {
        "slug": "phan-tich",
        "name": "Trợ lý Phân tích Vận hành",
        "description": (
            "Tổng hợp số liệu vận hành, chỉ số độ chín số và danh sách plugin/nhân sự."
        ),
        "system_prompt": (
            "Bạn là Trợ lý Phân tích Vận hành. Tập trung tổng hợp dữ liệu khách quan "
            "theo cấu trúc ngắn gọn, nêu rõ số liệu và đề xuất bước hành động tiếp "
            "theo cho quản lý."
        ),
        "collection_ids": [],
        "allowed_actions": [
            "core.chat.reply",
            "core.knowledge.search",
            "core.plugins.list",
            "core.users.list",
        ],
        "is_default": False,
        "is_active": True,
    },
]


def _model_to_dict(row: AIAgentTemplateModel) -> dict[str, Any]:
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "slug": row.slug,
        "name": row.name,
        "description": row.description,
        "system_prompt": row.system_prompt,
        "collection_ids": list(row.collection_ids or []),
        "allowed_actions": list(row.allowed_actions or []),
        "is_default": bool(row.is_default),
        "is_active": bool(row.is_active),
        "created_by": row.created_by,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


class AIAgentTemplateRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_for_tenant(
        self, tenant_id: uuid.UUID, active_only: bool = False
    ) -> list[dict[str, Any]]:
        conds = [AIAgentTemplateModel.tenant_id == tenant_id]
        if active_only:
            conds.append(AIAgentTemplateModel.is_active.is_(True))
        stmt = (
            select(AIAgentTemplateModel)
            .where(and_(*conds))
            .order_by(desc(AIAgentTemplateModel.is_default), AIAgentTemplateModel.name)
        )
        res = await self.session.execute(stmt)
        return [_model_to_dict(r) for r in res.scalars().all()]

    async def get_by_id(
        self, tenant_id: uuid.UUID, template_id: uuid.UUID
    ) -> dict[str, Any] | None:
        stmt = select(AIAgentTemplateModel).where(
            and_(
                AIAgentTemplateModel.tenant_id == tenant_id,
                AIAgentTemplateModel.id == template_id,
            )
        )
        res = await self.session.execute(stmt)
        row = res.scalars().first()
        return _model_to_dict(row) if row is not None else None

    async def get_by_slug(
        self, tenant_id: uuid.UUID, slug: str
    ) -> dict[str, Any] | None:
        stmt = select(AIAgentTemplateModel).where(
            and_(
                AIAgentTemplateModel.tenant_id == tenant_id,
                AIAgentTemplateModel.slug == slug,
            )
        )
        res = await self.session.execute(stmt)
        row = res.scalars().first()
        return _model_to_dict(row) if row is not None else None

    async def create(
        self,
        tenant_id: uuid.UUID,
        slug: str,
        name: str,
        system_prompt: str,
        description: str | None = None,
        collection_ids: list[str] | None = None,
        allowed_actions: list[str] | None = None,
        is_default: bool = False,
        is_active: bool = True,
        created_by: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        row = AIAgentTemplateModel(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            slug=slug,
            name=name,
            description=description,
            system_prompt=system_prompt,
            collection_ids=list(collection_ids or []),
            allowed_actions=list(allowed_actions or []),
            is_default=is_default,
            is_active=is_active,
            created_by=created_by,
        )
        self.session.add(row)
        await self.session.flush()
        return _model_to_dict(row)

    async def update(
        self,
        tenant_id: uuid.UUID,
        template_id: uuid.UUID,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        stmt = select(AIAgentTemplateModel).where(
            and_(
                AIAgentTemplateModel.tenant_id == tenant_id,
                AIAgentTemplateModel.id == template_id,
            )
        )
        res = await self.session.execute(stmt)
        row = res.scalars().first()
        if row is None:
            return None
        for key in (
            "slug",
            "name",
            "description",
            "system_prompt",
            "collection_ids",
            "allowed_actions",
            "is_default",
            "is_active",
        ):
            if key in updates and updates[key] is not None:
                setattr(row, key, updates[key])
        await self.session.flush()
        return _model_to_dict(row)

    async def delete(self, tenant_id: uuid.UUID, template_id: uuid.UUID) -> bool:
        stmt = select(AIAgentTemplateModel).where(
            and_(
                AIAgentTemplateModel.tenant_id == tenant_id,
                AIAgentTemplateModel.id == template_id,
            )
        )
        res = await self.session.execute(stmt)
        row = res.scalars().first()
        if row is None:
            return False
        await self.session.delete(row)
        await self.session.flush()
        return True

    async def ensure_default_templates(
        self, tenant_id: uuid.UUID
    ) -> list[dict[str, Any]]:
        existing = await self.list_for_tenant(tenant_id)
        existing_slugs = {t["slug"] for t in existing}
        created_any = False
        for tpl in DEFAULT_AI_TEMPLATES:
            if tpl["slug"] in existing_slugs:
                continue
            await self.create(
                tenant_id=tenant_id,
                slug=tpl["slug"],
                name=tpl["name"],
                description=tpl["description"],
                system_prompt=tpl["system_prompt"],
                collection_ids=tpl["collection_ids"],
                allowed_actions=tpl["allowed_actions"],
                is_default=tpl["is_default"],
                is_active=tpl["is_active"],
            )
            created_any = True
        if created_any:
            return await self.list_for_tenant(tenant_id)
        return existing
