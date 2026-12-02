# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""SQLAlchemy Repository cho NĐ 13/2023 Consent & DSAR compliance."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import DataConsentModel, DSARRequestModel, UserModel


def _consent_to_dict(model: DataConsentModel) -> dict[str, Any]:
    return {
        "id": str(model.id),
        "tenant_id": str(model.tenant_id),
        "subject_user_id": (
            str(model.subject_user_id) if model.subject_user_id else None
        ),
        "subject_email": model.subject_email,
        "subject_name": model.subject_name,
        "purpose": model.purpose,
        "data_classification": model.data_classification,
        "legal_basis": model.legal_basis,
        "policy_version": model.policy_version,
        "status": model.status,
        "granted_at": model.granted_at.isoformat() if model.granted_at else None,
        "withdrawn_at": model.withdrawn_at.isoformat() if model.withdrawn_at else None,
        "withdrawn_reason": model.withdrawn_reason,
    }


def _dsar_to_dict(model: DSARRequestModel) -> dict[str, Any]:
    return {
        "id": str(model.id),
        "tenant_id": str(model.tenant_id),
        "target_user_id": str(model.target_user_id) if model.target_user_id else None,
        "subject_email_hash": model.subject_email_hash,
        "request_type": model.request_type,
        "status": model.status,
        "reason": model.reason,
        "requested_by": str(model.requested_by) if model.requested_by else None,
        "affected_tables": list(model.affected_tables or []),
        "summary": dict(model.summary or {}),
        "completed_at": model.completed_at.isoformat() if model.completed_at else None,
        "created_at": model.created_at.isoformat() if model.created_at else None,
    }


class SQLAlchemyPrivacyRepository:
    """Adapter persistence cho bảng data_consents và dsar_requests."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_consent(
        self,
        *,
        tenant_id: uuid.UUID,
        subject_email: str,
        subject_name: str | None,
        subject_user_id: uuid.UUID | None,
        purpose: str,
        data_classification: str,
        legal_basis: str,
        policy_version: str,
        ip_address: str | None,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        model = DataConsentModel(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            subject_user_id=subject_user_id,
            subject_email=subject_email.strip().lower(),
            subject_name=subject_name.strip() if subject_name else None,
            purpose=purpose.strip(),
            data_classification=data_classification,
            legal_basis=legal_basis.strip(),
            policy_version=policy_version.strip(),
            status="GRANTED",
            granted_at=now,
            ip_address=ip_address,
        )
        self.session.add(model)
        await self.session.flush()
        return _consent_to_dict(model)

    async def list_consents(
        self,
        tenant_id: uuid.UUID,
        *,
        subject_email: str | None = None,
        status: str | None = None,
        data_classification: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        stmt = select(DataConsentModel).where(DataConsentModel.tenant_id == tenant_id)
        if subject_email:
            stmt = stmt.where(
                func.lower(DataConsentModel.subject_email)
                == subject_email.strip().lower()
            )
        if status:
            stmt = stmt.where(DataConsentModel.status == status.strip().upper())
        if data_classification:
            stmt = stmt.where(
                DataConsentModel.data_classification
                == data_classification.strip().upper()
            )
        stmt = stmt.order_by(DataConsentModel.granted_at.desc()).limit(limit)
        res = await self.session.execute(stmt)
        return [_consent_to_dict(m) for m in res.scalars().all()]

    async def get_consent(
        self, tenant_id: uuid.UUID, consent_id: uuid.UUID
    ) -> dict[str, Any] | None:
        stmt = select(DataConsentModel).where(
            DataConsentModel.tenant_id == tenant_id,
            DataConsentModel.id == consent_id,
        )
        res = await self.session.execute(stmt)
        model = res.scalars().first()
        return _consent_to_dict(model) if model else None

    async def withdraw_consent(
        self,
        *,
        tenant_id: uuid.UUID,
        consent_id: uuid.UUID,
        reason: str | None,
    ) -> dict[str, Any] | None:
        now = datetime.now(UTC)
        stmt = (
            update(DataConsentModel)
            .where(
                DataConsentModel.tenant_id == tenant_id,
                DataConsentModel.id == consent_id,
            )
            .values(
                status="WITHDRAWN",
                withdrawn_at=now,
                withdrawn_reason=reason,
            )
            .returning(DataConsentModel)
        )
        res = await self.session.execute(stmt)
        model = res.scalar_one_or_none()
        return _consent_to_dict(model) if model else None

    async def withdraw_all_for_subject(
        self,
        *,
        tenant_id: uuid.UUID,
        subject_email: str,
        anonymized_email: str,
        reason: str,
    ) -> int:
        now = datetime.now(UTC)
        stmt = (
            update(DataConsentModel)
            .where(
                DataConsentModel.tenant_id == tenant_id,
                func.lower(DataConsentModel.subject_email)
                == subject_email.strip().lower(),
            )
            .values(
                subject_email=anonymized_email,
                subject_name="Đã ẩn danh (NĐ13)",
                status="WITHDRAWN",
                withdrawn_at=now,
                withdrawn_reason=reason,
            )
        )
        res = await self.session.execute(stmt)
        return int(res.rowcount or 0)

    async def count_consents_by_classification(
        self, tenant_id: uuid.UUID
    ) -> dict[str, int]:
        stmt = (
            select(
                DataConsentModel.data_classification, func.count(DataConsentModel.id)
            )
            .where(
                DataConsentModel.tenant_id == tenant_id,
                DataConsentModel.status == "GRANTED",
            )
            .group_by(DataConsentModel.data_classification)
        )
        res = await self.session.execute(stmt)
        return {str(level): int(count) for level, count in res.all()}

    async def anonymize_user_record(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        anonymized_email: str,
        anonymized_name: str,
    ) -> bool:
        now = datetime.now(UTC)
        stmt = (
            update(UserModel)
            .where(
                UserModel.tenant_id == tenant_id,
                UserModel.id == user_id,
            )
            .values(
                email=anonymized_email,
                full_name=anonymized_name,
                is_active=False,
                deleted_at=now,
            )
        )
        res = await self.session.execute(stmt)
        return bool(res.rowcount and res.rowcount > 0)

    async def create_dsar_request(
        self,
        *,
        tenant_id: uuid.UUID,
        target_user_id: uuid.UUID | None,
        subject_email_hash: str,
        request_type: str,
        reason: str | None,
        requested_by: uuid.UUID | None,
        affected_tables: list[str],
        summary: dict[str, Any],
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        model = DSARRequestModel(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            target_user_id=target_user_id,
            subject_email_hash=subject_email_hash,
            request_type=request_type,
            status="COMPLETED",
            reason=reason,
            requested_by=requested_by,
            affected_tables=affected_tables,
            summary=summary,
            completed_at=now,
        )
        self.session.add(model)
        await self.session.flush()
        return _dsar_to_dict(model)

    async def list_dsar_requests(
        self, tenant_id: uuid.UUID, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        stmt = (
            select(DSARRequestModel)
            .where(DSARRequestModel.tenant_id == tenant_id)
            .order_by(DSARRequestModel.created_at.desc())
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return [_dsar_to_dict(m) for m in res.scalars().all()]
