# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Entrypoint — Public Intake Router (DX-Ticket Ch. 6.2.1, không cần đăng nhập)."""

from __future__ import annotations

import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field, field_validator

from app.core.use_cases.public_intake import PublicIntakeUseCase
from app.entrypoints.dependencies import get_public_intake_use_case
from app.infrastructure.rate_limiter import limiter

router = APIRouter(prefix="/public/intake", tags=["Public Intake"])

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")


class PublicIntakeTicketCreate(BaseModel):
    reporter_name: str = Field(..., min_length=1, max_length=150)
    reporter_email: str = Field(..., max_length=255)
    reporter_phone: str | None = Field(default=None, max_length=50)
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5, max_length=5000)
    priority: Literal["P1", "P2", "P3", "P4"] = "P3"
    category_id: uuid.UUID | None = None

    @field_validator("reporter_email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = (value or "").strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Email không hợp lệ.")
        return cleaned

    @field_validator("reporter_name", "title", "description")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("Trường này không được để trống.")
        return cleaned


@router.get(
    "/{tenant_slug}",
    summary="Lấy thông tin cổng tiếp nhận ticket công khai theo tổ chức",
)
@limiter.limit("30/minute")
async def get_public_intake_portal(
    request: Request,
    tenant_slug: str,
    use_case: PublicIntakeUseCase = Depends(get_public_intake_use_case),
):
    return await use_case.get_portal_metadata(tenant_slug)


@router.post(
    "/{tenant_slug}/tickets",
    status_code=status.HTTP_201_CREATED,
    summary="Gửi ticket hỗ trợ công khai (tự khớp khách hàng CRM nếu có)",
)
@limiter.limit("10/minute")
async def create_public_intake_ticket(
    request: Request,
    tenant_slug: str,
    payload: PublicIntakeTicketCreate,
    use_case: PublicIntakeUseCase = Depends(get_public_intake_use_case),
):
    client_ip = request.client.host if request.client else None
    return await use_case.submit_ticket(
        tenant_slug,
        reporter_name=payload.reporter_name,
        reporter_email=payload.reporter_email,
        reporter_phone=payload.reporter_phone,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        category_id=payload.category_id,
        ip_address=client_ip,
    )
