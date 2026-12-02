# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Entrypoint — Pydantic Schemas for AI Command API
# Tham chiếu: docs/dsl-spec.md §2

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.domain.entities import AICommandStatus


class AIChatRequest(BaseModel):
    """Input schema cho POST /ai/chat. Dành cho câu lệnh ngôn ngữ tự nhiên."""

    session_id: uuid.UUID = Field(..., description="ID phiên chat")
    natural_language_input: str = Field(..., description="Câu lệnh tiếng Việt tự nhiên")
    template_id: uuid.UUID | None = Field(
        None, description="ID AI Agent Template (Gems) để áp system prompt & guardrails"
    )


class AICommandRequest(BaseModel):
    """Input schema cho POST /ai/command. Phản ánh cấu trúc DX-DSL."""

    dsl_version: str = Field("1.0", description="Phiên bản DX-DSL spec")
    command_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    session_id: uuid.UUID = Field(..., description="ID phiên chat")
    action: str | None = Field(
        None, description="Action theo chuẩn {plugin}.{resource}.{verb}"
    )
    effect: Literal["read", "write", "critical"] | None = Field(
        None, description="Mức độ tác động"
    )
    parameters: dict[str, Any] = Field(default_factory=dict)
    approval_message: str | None = Field(
        None, description="Nội dung tin nhắn Mattermost gửi xin phê duyệt"
    )
    natural_language_input: str | None = Field(
        None, description="Câu lệnh tiếng Việt tự nhiên nếu gửi qua /command"
    )
    template_id: uuid.UUID | None = Field(
        None, description="ID AI Agent Template (Gems) khi chạy luồng chat"
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "dsl_version": "1.0",
                "session_id": "7d793037-a076-4c06-8fde-1b9b7b16e01b",
                "action": "hr.leave_requests.batch_approve",
                "effect": "write",
                "parameters": {"filter": {"date": "2026-08-06", "status": "pending"}},
                "approval_message": "⚠️ Chuẩn bị duyệt 12 đơn nghỉ phép. Xác nhận?",
            }
        }
    }


class AICommandResponse(BaseModel):
    """Output schema cho POST /ai/command."""

    command_id: uuid.UUID  # Nhất quán với Request — không dùng str
    status: AICommandStatus  # Dùng Enum từ domain — Swagger tự gen đúng
    message: str
    result: dict[str, Any] | str | None = None
    dsl_preview: dict[str, Any] | None = Field(
        default=None,
        description="Chi tiết chờ duyệt (command_id/action/effect/deadline/dry_run), chỉ có khi PENDING_APPROVAL",
    )


class AITemplateCreateRequest(BaseModel):
    slug: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    system_prompt: str = Field(..., min_length=1)
    collection_ids: list[str] = Field(default_factory=list)
    allowed_actions: list[str] = Field(default_factory=list)
    is_default: bool = False
    is_active: bool = True


class AITemplateUpdateRequest(BaseModel):
    slug: str | None = Field(None, min_length=1, max_length=100)
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None
    system_prompt: str | None = Field(None, min_length=1)
    collection_ids: list[str] | None = None
    allowed_actions: list[str] | None = None
    is_default: bool | None = None
    is_active: bool | None = None


class AITemplateResponse(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    slug: str
    name: str
    description: str | None = None
    system_prompt: str
    collection_ids: list[str] = Field(default_factory=list)
    allowed_actions: list[str] = Field(default_factory=list)
    is_default: bool = False
    is_active: bool = True
    created_by: uuid.UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
