# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Entrypoint — Privacy & NĐ 13/2023 Compliance Router."""

from __future__ import annotations

import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.repositories.tenant_repo import SQLAlchemyTenantRepository
from app.core.domain.entities import TenantContext
from app.core.domain.exceptions import DSLInvalidParametersError, NotFoundError
from app.core.use_cases.privacy_compliance import PrivacyComplianceUseCase
from app.entrypoints.dependencies import (
    get_db_transactional,
    get_privacy_compliance_use_case,
    require_permission,
)
from app.infrastructure.config import settings

router = APIRouter(prefix="/privacy", tags=["Privacy & Compliance (NĐ 13/2023)"])

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")


class RecordConsentRequest(BaseModel):
    subject_email: str = Field(..., max_length=255)
    subject_name: str | None = Field(default=None, max_length=255)
    subject_user_id: uuid.UUID | None = None
    purpose: str = Field(..., min_length=2, max_length=255)
    data_classification: Literal["PUBLIC", "INTERNAL", "CONFIDENTIAL", "SECRET"] = (
        "CONFIDENTIAL"
    )
    legal_basis: str = Field(default="CONSENT_ND13_2023", max_length=100)
    policy_version: str = Field(default="1.0", max_length=50)

    @field_validator("subject_email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = (value or "").strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Email chủ thể dữ liệu không hợp lệ.")
        return cleaned


class WithdrawConsentRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class DSARAnonymizeRequest(BaseModel):
    target_user_id: uuid.UUID | None = None
    target_email: str | None = Field(default=None, max_length=255)
    reason: str | None = Field(default=None, max_length=500)


async def _resolve_realm(context: TenantContext, db: AsyncSession) -> str:
    ctx_realm = getattr(context, "keycloak_realm", None)
    if isinstance(ctx_realm, str) and ctx_realm.strip():
        return ctx_realm.strip()
    try:
        tenant = await SQLAlchemyTenantRepository(session=db).get_by_id(
            context.tenant_id
        )
        t_realm = getattr(tenant, "keycloak_realm", None) if tenant else None
        if isinstance(t_realm, str) and t_realm.strip():
            return t_realm.strip()
    except Exception:
        pass
    return settings.KEYCLOAK_REALM


@router.get(
    "/classifications",
    summary="Ma trận 4 mức phân loại bảo mật dữ liệu (Public / Internal / Confidential / Secret)",
)
async def get_data_classifications(
    context: TenantContext = Depends(require_permission("users.read")),
    use_case: PrivacyComplianceUseCase = Depends(get_privacy_compliance_use_case),
):
    return await use_case.get_classifications(context.tenant_id)


@router.get(
    "/consents",
    summary="Liệt kê nhật ký đồng ý xử lý dữ liệu cá nhân (NĐ 13/2023)",
)
async def list_consents(
    subject_email: str | None = None,
    status_filter: str | None = None,
    data_classification: str | None = None,
    context: TenantContext = Depends(require_permission("users.read")),
    use_case: PrivacyComplianceUseCase = Depends(get_privacy_compliance_use_case),
):
    return await use_case.list_consents(
        context.tenant_id,
        subject_email=subject_email,
        status=status_filter,
        data_classification=data_classification,
    )


@router.post(
    "/consents",
    status_code=status.HTTP_201_CREATED,
    summary="Ghi nhận sự đồng ý xử lý dữ liệu cá nhân (Consent)",
)
async def create_consent(
    payload: RecordConsentRequest,
    request: Request,
    context: TenantContext = Depends(require_permission("users.read")),
    use_case: PrivacyComplianceUseCase = Depends(get_privacy_compliance_use_case),
):
    client_ip = request.client.host if request.client else None
    try:
        return await use_case.record_consent(
            context,
            subject_email=payload.subject_email,
            subject_name=payload.subject_name,
            subject_user_id=payload.subject_user_id,
            purpose=payload.purpose,
            data_classification=payload.data_classification,
            legal_basis=payload.legal_basis,
            policy_version=payload.policy_version,
            ip_address=client_ip,
        )
    except DSLInvalidParametersError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/consents/{consent_id}/withdraw",
    summary="Thu hồi sự đồng ý xử lý dữ liệu cá nhân (Consent Withdrawal)",
)
async def withdraw_consent(
    consent_id: uuid.UUID,
    request: Request,
    payload: WithdrawConsentRequest | None = None,
    context: TenantContext = Depends(require_permission("users.read")),
    use_case: PrivacyComplianceUseCase = Depends(get_privacy_compliance_use_case),
):
    client_ip = request.client.host if request.client else None
    try:
        return await use_case.withdraw_consent(
            context,
            consent_id=consent_id,
            reason=payload.reason if payload else None,
            ip_address=client_ip,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/dsar/requests",
    summary="Lịch sử thực thi yêu cầu DSAR (Ẩn danh / Xóa dữ liệu cá nhân)",
)
async def list_dsar_requests(
    context: TenantContext = Depends(require_permission("users.read")),
    use_case: PrivacyComplianceUseCase = Depends(get_privacy_compliance_use_case),
):
    return await use_case.list_dsar_requests(context.tenant_id)


@router.post(
    "/dsar/anonymize",
    summary="Ẩn danh / Xóa dữ liệu cá nhân (DSAR — Quyền được lãng quên NĐ 13/2023)",
)
async def execute_dsar_anonymize(
    payload: DSARAnonymizeRequest,
    request: Request,
    context: TenantContext = Depends(require_permission("users:deactivate")),
    use_case: PrivacyComplianceUseCase = Depends(get_privacy_compliance_use_case),
    db: AsyncSession = Depends(get_db_transactional),
):
    client_ip = request.client.host if request.client else None
    realm = await _resolve_realm(context, db)
    try:
        return await use_case.execute_dsar_anonymize(
            context,
            target_user_id=payload.target_user_id,
            target_email=payload.target_email,
            reason=payload.reason,
            realm=realm,
            ip_address=client_ip,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DSLInvalidParametersError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/admin-2fa/enforce",
    summary="Bắt buộc xác thực 2 bước (CONFIGURE_TOTP) cho các tài khoản quản trị viên",
)
async def enforce_admin_2fa(
    request: Request,
    context: TenantContext = Depends(require_permission("users:deactivate")),
    use_case: PrivacyComplianceUseCase = Depends(get_privacy_compliance_use_case),
    db: AsyncSession = Depends(get_db_transactional),
):
    client_ip = request.client.host if request.client else None
    realm = await _resolve_realm(context, db)
    return await use_case.enforce_admin_2fa(context, realm=realm, ip_address=client_ip)
