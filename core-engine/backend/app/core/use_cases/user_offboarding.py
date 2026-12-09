# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""One-Click Ecosystem Offboarding Use Case (Mục 4.2.1 & 10.5.2 DX-OS)."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from app.core.domain.entities import TenantContext
from app.core.domain.exceptions import NotFoundError

logger = logging.getLogger(__name__)


class ServiceRevocationResult(BaseModel):
    status: str  # revoked | partial | skipped | not_found | failed
    detail: str | None = None
    external_id: str | None = None


class OffboardingReport(BaseModel):
    user_id: uuid.UUID
    email: str
    database: ServiceRevocationResult
    keycloak: ServiceRevocationResult
    mattermost: ServiceRevocationResult
    outline: ServiceRevocationResult
    audit_logged: bool = False
    completed_at: datetime


class UserOffboardingUseCase:
    """Cắt quyền 1 chạm toàn hệ sinh thái: Keycloak + Mattermost + Outline + DB + AuditLog."""

    def __init__(
        self,
        *,
        user_repo: Any,
        audit_log_repo: Any | None = None,
        keycloak_adapter: Any | None = None,
        mattermost_adapter: Any | None = None,
        outline_adapter: Any | None = None,
        session: Any | None = None,
    ) -> None:
        self.user_repo = user_repo
        self.audit_log_repo = audit_log_repo
        self.keycloak_adapter = keycloak_adapter
        self.mattermost_adapter = mattermost_adapter
        self.outline_adapter = outline_adapter
        self.session = session

    async def execute(
        self,
        *,
        target_user_id: uuid.UUID,
        actor_context: TenantContext,
        realm: str,
        reason: str | None = None,
        ip_address: str | None = None,
    ) -> OffboardingReport:
        target = await self.user_repo.get(target_user_id)
        if not target or str(target.tenant_id) != str(actor_context.tenant_id):
            raise NotFoundError("Không tìm thấy user.")

        if (
            target.keycloak_id == actor_context.user_id
            or target.id == actor_context.user_id
        ):
            raise ValueError("Không thể vô hiệu hóa tài khoản của chính mình.")

        kc_res = await self._revoke_keycloak(target.keycloak_id, realm)
        mm_res = await self._revoke_mattermost(target.email)
        outline_res = await self._revoke_outline(target.email)

        await self.user_repo.deactivate(user_id=target_user_id)
        db_res = ServiceRevocationResult(
            status="revoked", detail="Đã vô hiệu hóa tài khoản trên PostgreSQL"
        )

        report_summary = {
            "keycloak": kc_res.model_dump(),
            "mattermost": mm_res.model_dump(),
            "outline": outline_res.model_dump(),
            "database": db_res.model_dump(),
        }

        audit_logged = False
        if self.audit_log_repo is not None:
            resolved_actor_id: uuid.UUID | None = actor_context.user_id
            try:
                actor_db = await self.user_repo.get(actor_context.user_id)
                if actor_db is None and hasattr(self.user_repo, "get_by_keycloak_id"):
                    actor_db = await self.user_repo.get_by_keycloak_id(
                        actor_context.user_id
                    )
                resolved_actor_id = (
                    getattr(actor_db, "id", None) if actor_db is not None else None
                )
            except Exception:
                resolved_actor_id = None
            try:
                is_real_sess = self.session is not None and type(
                    self.session
                ).__module__.startswith("sqlalchemy")
                if is_real_sess:
                    async with self.session.begin_nested():
                        await self.audit_log_repo.insert_log(
                            tenant_id=actor_context.tenant_id,
                            user_id=resolved_actor_id,
                            actor_type="user",
                            action="user.offboard.one_click",
                            resource_type="user",
                            resource_id=target.id,
                            status="success",
                            payload={"target_email": target.email, "reason": reason},
                            result=report_summary,
                            ip_address=ip_address,
                        )
                else:
                    await self.audit_log_repo.insert_log(
                        tenant_id=actor_context.tenant_id,
                        user_id=resolved_actor_id,
                        actor_type="user",
                        action="user.offboard.one_click",
                        resource_type="user",
                        resource_id=target.id,
                        status="success",
                        payload={"target_email": target.email, "reason": reason},
                        result=report_summary,
                        ip_address=ip_address,
                    )
                audit_logged = True
            except Exception as exc:
                logger.warning(
                    "Không thể ghi audit log offboarding %s: %s", target.id, exc
                )

        if self.session is not None:
            await self.session.commit()

        logger.info(
            "One-click ecosystem offboarding completed",
            extra={
                "user_id": str(target_user_id),
                "tenant_id": str(actor_context.tenant_id),
                "keycloak": kc_res.status,
                "mattermost": mm_res.status,
                "outline": outline_res.status,
                "audit_logged": audit_logged,
            },
        )

        return OffboardingReport(
            user_id=target.id,
            email=target.email,
            database=db_res,
            keycloak=kc_res,
            mattermost=mm_res,
            outline=outline_res,
            audit_logged=audit_logged,
            completed_at=datetime.now(UTC),
        )

    async def _revoke_keycloak(
        self, keycloak_id: uuid.UUID | None, realm: str
    ) -> ServiceRevocationResult:
        if not keycloak_id or self.keycloak_adapter is None:
            return ServiceRevocationResult(
                status="skipped", detail="Người dùng không liên kết Keycloak"
            )
        disabled = False
        logged_out = False
        errors: list[str] = []
        kid_str = str(keycloak_id)
        try:
            await self.keycloak_adapter.disable_user(realm=realm, user_id=kid_str)
            disabled = True
        except Exception as exc:
            logger.error("Không thể disable user trên Keycloak: %s", exc)
            errors.append(f"disable={exc}")
        try:
            await self.keycloak_adapter.logout_user(realm=realm, user_id=kid_str)
            logged_out = True
        except Exception as exc:
            logger.error("Không thể logout user trên Keycloak: %s", exc)
            errors.append(f"logout={exc}")

        if disabled and logged_out:
            return ServiceRevocationResult(
                status="revoked",
                external_id=kid_str,
                detail="Đã khóa tài khoản & thu hồi toàn bộ SSO sessions",
            )
        if disabled or logged_out:
            return ServiceRevocationResult(
                status="partial",
                external_id=kid_str,
                detail="; ".join(errors) or "Hoàn tất một phần",
            )
        return ServiceRevocationResult(
            status="failed",
            external_id=kid_str,
            detail="; ".join(errors) or "Không thể khóa Keycloak",
        )

    async def _revoke_mattermost(self, email: str) -> ServiceRevocationResult:
        if self.mattermost_adapter is None or not hasattr(
            self.mattermost_adapter, "deactivate_user_by_email"
        ):
            return ServiceRevocationResult(
                status="skipped", detail="Mattermost adapter không khả dụng"
            )
        try:
            res = await self.mattermost_adapter.deactivate_user_by_email(email)
            return ServiceRevocationResult(
                status=str(res.get("status") or "revoked"),
                external_id=res.get("external_id"),
                detail=res.get("detail"),
            )
        except Exception as exc:
            logger.warning("Offboarding Mattermost lỗi cho %s: %s", email, exc)
            return ServiceRevocationResult(status="failed", detail=str(exc))

    async def _revoke_outline(self, email: str) -> ServiceRevocationResult:
        if self.outline_adapter is None or not hasattr(
            self.outline_adapter, "suspend_user_by_email"
        ):
            return ServiceRevocationResult(
                status="skipped", detail="Outline adapter không khả dụng"
            )
        try:
            res = await self.outline_adapter.suspend_user_by_email(email)
            return ServiceRevocationResult(
                status=str(res.get("status") or "revoked"),
                external_id=res.get("external_id"),
                detail=res.get("detail"),
            )
        except Exception as exc:
            logger.warning("Offboarding Outline lỗi cho %s: %s", email, exc)
            return ServiceRevocationResult(status="failed", detail=str(exc))
