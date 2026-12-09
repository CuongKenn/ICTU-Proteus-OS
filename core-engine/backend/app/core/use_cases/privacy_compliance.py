# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Nghị định 13/2023 Compliance Use Case: Consent, DSAR Anonymization, 4-Level Classification & Admin 2FA."""

from __future__ import annotations

import hashlib
import logging
import uuid
from typing import Any

from app.core.domain.entities import TenantContext
from app.core.domain.exceptions import DSLInvalidParametersError, NotFoundError
from app.core.domain.permissions import has_admin_role
from app.core.domain.privacy import (
    DATA_CLASSIFICATION_POLICIES,
    DataClassification,
)

logger = logging.getLogger(__name__)


class PrivacyComplianceUseCase:
    """Điều phối tuân thủ NĐ 13/2023 cho từng tenant."""

    def __init__(
        self,
        *,
        privacy_repo: Any,
        user_repo: Any,
        audit_log_repo: Any | None = None,
        keycloak_adapter: Any | None = None,
        mattermost_adapter: Any | None = None,
        outline_adapter: Any | None = None,
        session: Any | None = None,
    ) -> None:
        self.privacy_repo = privacy_repo
        self.user_repo = user_repo
        self.audit_log_repo = audit_log_repo
        self.keycloak_adapter = keycloak_adapter
        self.mattermost_adapter = mattermost_adapter
        self.outline_adapter = outline_adapter
        self.session = session

    async def get_classifications(self, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        counts = await self.privacy_repo.count_consents_by_classification(tenant_id)
        return [
            {
                **policy,
                "active_consents": counts.get(policy["code"], 0),
            }
            for policy in DATA_CLASSIFICATION_POLICIES
        ]

    async def record_consent(
        self,
        context: TenantContext,
        *,
        subject_email: str,
        subject_name: str | None = None,
        subject_user_id: uuid.UUID | None = None,
        purpose: str,
        data_classification: str = DataClassification.CONFIDENTIAL.value,
        legal_basis: str = "CONSENT_ND13_2023",
        policy_version: str = "1.0",
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        level = (
            (data_classification or DataClassification.CONFIDENTIAL.value)
            .strip()
            .upper()
        )
        valid_levels = {lvl.value for lvl in DataClassification}
        if level not in valid_levels:
            raise DSLInvalidParametersError(
                f"Mức phân loại '{data_classification}' không hợp lệ "
                f"(hỗ trợ: {', '.join(sorted(valid_levels))})."
            )

        clean_email = (subject_email or "").strip().lower()
        clean_purpose = (purpose or "").strip()
        if not clean_email or not clean_purpose:
            raise DSLInvalidParametersError(
                "Email chủ thể dữ liệu và mục đích xử lý là bắt buộc."
            )

        record = await self.privacy_repo.create_consent(
            tenant_id=context.tenant_id,
            subject_email=clean_email,
            subject_name=subject_name,
            subject_user_id=subject_user_id,
            purpose=clean_purpose,
            data_classification=level,
            legal_basis=legal_basis or "CONSENT_ND13_2023",
            policy_version=policy_version or "1.0",
            ip_address=ip_address,
        )

        await self._safe_audit(
            context=context,
            action="privacy.consent.granted",
            resource_type="data_consent",
            resource_id=uuid.UUID(record["id"]),
            payload={
                "data_classification": level,
                "purpose": clean_purpose,
                "policy_version": policy_version,
            },
            result={"status": "GRANTED"},
            ip_address=ip_address,
        )
        if self.session is not None:
            await self.session.commit()
        return record

    async def list_consents(
        self,
        tenant_id: uuid.UUID,
        *,
        subject_email: str | None = None,
        status: str | None = None,
        data_classification: str | None = None,
    ) -> list[dict[str, Any]]:
        return await self.privacy_repo.list_consents(
            tenant_id,
            subject_email=subject_email,
            status=status,
            data_classification=data_classification,
        )

    async def withdraw_consent(
        self,
        context: TenantContext,
        *,
        consent_id: uuid.UUID,
        reason: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        updated = await self.privacy_repo.withdraw_consent(
            tenant_id=context.tenant_id,
            consent_id=consent_id,
            reason=reason or "Chủ thể dữ liệu rút lại sự đồng ý theo NĐ 13/2023",
        )
        if not updated:
            raise NotFoundError("Không tìm thấy bản ghi đồng ý dữ liệu cá nhân.")

        await self._safe_audit(
            context=context,
            action="privacy.consent.withdrawn",
            resource_type="data_consent",
            resource_id=consent_id,
            payload={"reason": reason},
            result={"status": "WITHDRAWN"},
            ip_address=ip_address,
        )
        if self.session is not None:
            await self.session.commit()
        return updated

    async def list_dsar_requests(self, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return await self.privacy_repo.list_dsar_requests(tenant_id)

    async def execute_dsar_anonymize(
        self,
        context: TenantContext,
        *,
        target_user_id: uuid.UUID | None = None,
        target_email: str | None = None,
        reason: str | None = None,
        realm: str = "proteus",
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Thực thi quyền được lãng quên / ẩn danh dữ liệu cá nhân theo NĐ 13/2023."""
        if target_user_id is None and not (target_email or "").strip():
            raise DSLInvalidParametersError(
                "Phải cung cấp target_user_id hoặc target_email để ẩn danh dữ liệu."
            )

        target = None
        if target_user_id is not None:
            target = await self.user_repo.get(target_user_id)
            if target and str(target.tenant_id) != str(context.tenant_id):
                target = None
        elif target_email:
            target = await self.user_repo.get_by_email(
                context.tenant_id, target_email.strip().lower()
            )

        resolved_email = (
            target.email if target else (target_email or "").strip().lower()
        )
        if not resolved_email:
            raise NotFoundError("Không tìm thấy chủ thể dữ liệu trong tổ chức.")

        if target and (
            target.keycloak_id == context.user_id or target.id == context.user_id
        ):
            raise DSLInvalidParametersError(
                "Không thể tự ẩn danh chính tài khoản đang đăng nhập."
            )

        email_hash = hashlib.sha256(resolved_email.lower().encode("utf-8")).hexdigest()
        anonymized_email = f"anon_{email_hash[:12]}@redacted.local"
        anonymized_name = "Đã ẩn danh (NĐ13)"

        revoked_services: dict[str, str] = {}
        if target is not None:
            if target.keycloak_id and self.keycloak_adapter is not None:
                try:
                    await self.keycloak_adapter.disable_user(
                        realm=realm, user_id=str(target.keycloak_id)
                    )
                    await self.keycloak_adapter.logout_user(
                        realm=realm, user_id=str(target.keycloak_id)
                    )
                    revoked_services["keycloak"] = "revoked"
                except Exception as exc:
                    logger.warning("DSAR Keycloak revoke lỗi: %s", exc)
                    revoked_services["keycloak"] = "failed"
            if self.mattermost_adapter is not None and hasattr(
                self.mattermost_adapter, "deactivate_user_by_email"
            ):
                try:
                    mm_res = await self.mattermost_adapter.deactivate_user_by_email(
                        resolved_email
                    )
                    revoked_services["mattermost"] = str(
                        mm_res.get("status", "revoked")
                    )
                except Exception:
                    revoked_services["mattermost"] = "failed"
            if self.outline_adapter is not None and hasattr(
                self.outline_adapter, "suspend_user_by_email"
            ):
                try:
                    out_res = await self.outline_adapter.suspend_user_by_email(
                        resolved_email
                    )
                    revoked_services["outline"] = str(out_res.get("status", "revoked"))
                except Exception:
                    revoked_services["outline"] = "failed"

        user_anonymized = False
        affected_tables: list[str] = ["data_consents"]
        if target is not None:
            user_anonymized = await self.privacy_repo.anonymize_user_record(
                tenant_id=context.tenant_id,
                user_id=target.id,
                anonymized_email=anonymized_email,
                anonymized_name=anonymized_name,
            )
            if user_anonymized:
                affected_tables.insert(0, "users")

        consents_withdrawn = await self.privacy_repo.withdraw_all_for_subject(
            tenant_id=context.tenant_id,
            subject_email=resolved_email,
            anonymized_email=anonymized_email,
            reason=reason or "Ẩn danh hóa theo yêu cầu DSAR (NĐ 13/2023)",
        )

        summary = {
            "user_anonymized": user_anonymized,
            "consents_withdrawn": consents_withdrawn,
            "anonymized_alias": anonymized_email,
            "revoked_services": revoked_services,
        }
        dsar_record = await self.privacy_repo.create_dsar_request(
            tenant_id=context.tenant_id,
            target_user_id=target.id if target else None,
            subject_email_hash=email_hash,
            request_type="ANONYMIZE",
            reason=reason or "Yêu cầu ẩn danh dữ liệu cá nhân theo NĐ 13/2023",
            requested_by=context.user_id,
            affected_tables=affected_tables,
            summary=summary,
        )

        await self._safe_audit(
            context=context,
            action="privacy.dsar.anonymize",
            resource_type="dsar_request",
            resource_id=uuid.UUID(dsar_record["id"]),
            payload={"subject_email_hash": email_hash, "reason": reason},
            result=summary,
            ip_address=ip_address,
        )
        if self.session is not None:
            await self.session.commit()
        return dsar_record

    async def enforce_admin_2fa(
        self,
        context: TenantContext,
        *,
        realm: str = "proteus",
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Áp CONFIGURE_TOTP (2FA bắt buộc) cho toàn bộ admin roles trong tenant."""
        users = await self.user_repo.list_by_tenant(context.tenant_id)
        admins = [
            u
            for u in users
            if u.is_active and u.keycloak_id and has_admin_role(u.roles)
        ]
        enforced = 0
        failed = 0
        details: list[dict[str, str]] = []
        for admin_user in admins:
            if self.keycloak_adapter is None or not hasattr(
                self.keycloak_adapter, "require_user_totp"
            ):
                failed += 1
                details.append({"email": admin_user.email, "status": "skipped"})
                continue
            try:
                await self.keycloak_adapter.require_user_totp(
                    realm, str(admin_user.keycloak_id)
                )
                enforced += 1
                details.append({"email": admin_user.email, "status": "enforced"})
            except Exception as exc:
                failed += 1
                details.append({"email": admin_user.email, "status": f"failed: {exc}"})

        result = {
            "realm": realm,
            "total_admins": len(admins),
            "enforced": enforced,
            "failed": failed,
            "details": details,
        }
        await self._safe_audit(
            context=context,
            action="security.admin_2fa.enforced",
            resource_type="tenant_security",
            resource_id=context.tenant_id,
            payload={"realm": realm},
            result={
                "total_admins": len(admins),
                "enforced": enforced,
                "failed": failed,
            },
            ip_address=ip_address,
        )
        if self.session is not None:
            await self.session.commit()
        return result

    async def _safe_audit(
        self,
        *,
        context: TenantContext,
        action: str,
        resource_type: str,
        resource_id: uuid.UUID | None,
        payload: dict[str, Any],
        result: dict[str, Any],
        ip_address: str | None,
    ) -> None:
        if self.audit_log_repo is None:
            return
        resolved_actor_id: uuid.UUID | None = context.user_id
        try:
            actor_db = await self.user_repo.get(context.user_id)
            if actor_db is None and hasattr(self.user_repo, "get_by_keycloak_id"):
                actor_db = await self.user_repo.get_by_keycloak_id(context.user_id)
            if actor_db is not None and isinstance(
                getattr(actor_db, "id", None), uuid.UUID
            ):
                resolved_actor_id = actor_db.id
        except Exception:
            pass
        try:
            is_real_sess = self.session is not None and type(
                self.session
            ).__module__.startswith("sqlalchemy")
            if is_real_sess:
                async with self.session.begin_nested():
                    await self.audit_log_repo.insert_log(
                        tenant_id=context.tenant_id,
                        user_id=resolved_actor_id,
                        actor_type="user",
                        action=action,
                        resource_type=resource_type,
                        resource_id=resource_id,
                        status="success",
                        payload=payload,
                        result=result,
                        ip_address=ip_address,
                    )
            else:
                await self.audit_log_repo.insert_log(
                    tenant_id=context.tenant_id,
                    user_id=resolved_actor_id,
                    actor_type="user",
                    action=action,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    status="success",
                    payload=payload,
                    result=result,
                    ip_address=ip_address,
                )
        except Exception as exc:
            logger.warning("Không thể ghi audit log %s: %s", action, exc)
