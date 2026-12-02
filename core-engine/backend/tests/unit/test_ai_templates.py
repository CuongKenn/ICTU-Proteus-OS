# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests for AI Agent Templates (#905, #906, #907, #908)."""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.adapters.repositories.ai_template_repo import DEFAULT_AI_TEMPLATES
from app.core.domain.entities import AICommandStatus, TenantContext
from app.core.use_cases.ai_chat import AIChatDTO, AIChatUseCase
from app.core.use_cases.ai_template import AIAgentTemplateUseCase


class _InMemoryTemplateRepo:
    def __init__(self):
        self.items: list[dict] = []

    async def list_for_tenant(self, tenant_id, active_only=False):
        return [
            t
            for t in self.items
            if t["tenant_id"] == tenant_id
            and (not active_only or t.get("is_active", True))
        ]

    async def get_by_id(self, tenant_id, template_id):
        return next(
            (
                t
                for t in self.items
                if t["tenant_id"] == tenant_id and t["id"] == template_id
            ),
            None,
        )

    async def get_by_slug(self, tenant_id, slug):
        return next(
            (
                t
                for t in self.items
                if t["tenant_id"] == tenant_id and t["slug"] == slug
            ),
            None,
        )

    async def create(
        self,
        tenant_id,
        slug,
        name,
        system_prompt,
        description=None,
        collection_ids=None,
        allowed_actions=None,
        is_default=False,
        is_active=True,
        created_by=None,
    ):
        item = {
            "id": uuid.uuid4(),
            "tenant_id": tenant_id,
            "slug": slug,
            "name": name,
            "description": description,
            "system_prompt": system_prompt,
            "collection_ids": list(collection_ids or []),
            "allowed_actions": list(allowed_actions or []),
            "is_default": is_default,
            "is_active": is_active,
            "created_by": created_by,
        }
        self.items.append(item)
        return item

    async def update(self, tenant_id, template_id, updates):
        item = await self.get_by_id(tenant_id, template_id)
        if not item:
            return None
        item.update({k: v for k, v in updates.items() if v is not None})
        return item

    async def delete(self, tenant_id, template_id):
        before = len(self.items)
        self.items = [
            t
            for t in self.items
            if not (t["tenant_id"] == tenant_id and t["id"] == template_id)
        ]
        return len(self.items) < before

    async def ensure_default_templates(self, tenant_id):
        existing = {t["slug"] for t in await self.list_for_tenant(tenant_id)}
        for tpl in DEFAULT_AI_TEMPLATES:
            if tpl["slug"] not in existing:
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
        return await self.list_for_tenant(tenant_id)


@pytest.mark.asyncio
async def test_template_use_case_auto_seeds_defaults_and_enforces_rbac():
    repo = _InMemoryTemplateRepo()
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = []
    uc = AIAgentTemplateUseCase(template_repo=repo, role_repo=role_repo)

    tenant_id = uuid.uuid4()
    admin_ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        full_name="Admin",
    )
    member_ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=uuid.uuid4(),
        roles=["employee"],
        full_name="Staff",
    )

    templates = await uc.list_templates(member_ctx)
    slugs = {t["slug"] for t in templates}
    assert {"cskh", "phap-che", "phan-tich"}.issubset(slugs)

    # Non-admin without permission cannot create/delete
    with pytest.raises(PermissionError):
        await uc.create_template(
            member_ctx,
            {
                "slug": "custom-1",
                "name": "Custom",
                "system_prompt": "Test",
            },
        )

    created = await uc.create_template(
        admin_ctx,
        {
            "slug": "ban-hang",
            "name": "Trợ lý Bán hàng",
            "system_prompt": "Tư vấn sản phẩm rõ ràng.",
            "allowed_actions": ["core.knowledge.search"],
            "collection_ids": ["col-sales"],
        },
    )
    assert created["slug"] == "ban-hang"

    updated = await uc.update_template(
        admin_ctx, created["id"], {"name": "Trợ lý Sales Pro"}
    )
    assert updated["name"] == "Trợ lý Sales Pro"

    with pytest.raises(PermissionError):
        await uc.delete_template(member_ctx, created["id"])

    await uc.delete_template(admin_ctx, created["id"])
    with pytest.raises(LookupError):
        await uc.get_template(admin_ctx, created["id"])


@pytest.mark.asyncio
async def test_ai_chat_applies_template_prompt_collection_and_action_guardrail():
    tenant_id = uuid.uuid4()
    repo = _InMemoryTemplateRepo()
    tpl = await repo.create(
        tenant_id=tenant_id,
        slug="phap-che-strict",
        name="Pháp chế Strict",
        system_prompt="CHỈ trả lời theo văn bản pháp chế.",
        collection_ids=["col-legal-1"],
        allowed_actions=["core.knowledge.search"],
    )

    # 1. Allowed action receives collection_ids and system_prompt override
    captured_messages = []

    class FakeLLM:
        async def ainvoke_json(self, messages):
            captured_messages.append(messages)
            return SimpleNamespace(
                content=(
                    '{"action": "core.knowledge.search", "effect": "read", '
                    '"parameters": {"query": "hợp đồng lao động"}}'
                )
            )

        async def ainvoke(self, messages):
            return SimpleNamespace(content="Theo tài liệu [1], thời hạn 12 tháng.")

    cmd_uc = AsyncMock()
    cmd_uc.execute.return_value = (
        AICommandStatus.COMPLETED,
        "ok",
        {
            "citations": [
                {
                    "doc_title": "Quy chế hợp đồng",
                    "source_url": "https://wiki.local/doc/1",
                    "chunk_index": 0,
                    "document": "Thời hạn hợp đồng thử việc tối đa 60 ngày.",
                }
            ]
        },
    )

    chat_uc = AIChatUseCase(
        llm_port=FakeLLM(),
        ai_command_use_case=cmd_uc,
        template_repo=repo,
    )
    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=uuid.uuid4(),
        roles=["employee"],
        full_name="Tester",
    )
    dto = AIChatDTO(
        session_id=uuid.uuid4(),
        natural_language_input="Quy định hợp đồng?",
        template_id=tpl["id"],
    )
    status, _msg, _res = await chat_uc.execute(dto, ctx)
    assert status == AICommandStatus.COMPLETED
    assert "CHỈ trả lời theo văn bản pháp chế." in captured_messages[0][0]["content"]
    # Catalog in prompt excluded core.users.deactivate
    assert "core.users.deactivate" not in captured_messages[0][0]["content"]
    executed_cmd = cmd_uc.execute.call_args[0][0]
    assert executed_cmd.parameters["collection_ids"] == ["col-legal-1"]

    # 2. Disallowed action proposed by LLM is blocked at runtime before execute
    class RogueLLM:
        async def ainvoke_json(self, messages):
            return SimpleNamespace(
                content=(
                    '{"action": "core.users.deactivate", "effect": "critical", '
                    '"parameters": {"user_id": "123"}}'
                )
            )

    cmd_uc_blocked = AsyncMock()
    chat_uc_blocked = AIChatUseCase(
        llm_port=RogueLLM(),
        ai_command_use_case=cmd_uc_blocked,
        template_repo=repo,
    )
    status2, msg2, _ = await chat_uc_blocked.execute(dto, ctx)
    assert status2 == AICommandStatus.FAILED
    assert "core.users.deactivate" in msg2
    cmd_uc_blocked.execute.assert_not_awaited()


def test_ai_agent_templates_migration_has_force_rls_and_default_seed():
    mig_path = (
        Path(__file__).resolve().parents[2]
        / "migrations"
        / "versions"
        / "r2m3n4o5p6q8_add_ai_agent_templates.py"
    )
    sql_text = mig_path.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in sql_text
    assert "FORCE ROW LEVEL SECURITY" in sql_text
    assert "ai_agent_templates" in sql_text
    assert "'cskh'" in sql_text
    assert "'phap-che'" in sql_text
    assert "'phan-tich'" in sql_text
