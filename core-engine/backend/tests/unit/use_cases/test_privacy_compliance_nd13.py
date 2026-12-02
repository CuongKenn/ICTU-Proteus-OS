# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho tuân thủ Nghị định 13/2023 & 2FA Admin Keycloak."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest

from app.adapters.external.keycloak_adapter import KeycloakAdapter
from app.core.domain.entities import TenantContext, UserEntity
from app.core.domain.privacy import DataClassification
from app.core.use_cases.privacy_compliance import PrivacyComplianceUseCase


@pytest.mark.asyncio
async def test_consent_lifecycle_and_4_level_classification():
    tenant_id = uuid.uuid4()
    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        email="dpo@ictu.vn",
        full_name="DPO",
    )

    privacy_repo = AsyncMock()
    privacy_repo.count_consents_by_classification.return_value = {
        "PUBLIC": 2,
        "CONFIDENTIAL": 5,
    }
    consent_id = uuid.uuid4()
    privacy_repo.create_consent.return_value = {
        "id": str(consent_id),
        "tenant_id": str(tenant_id),
        "subject_email": "customer@abc.vn",
        "purpose": "Chăm sóc khách hàng & SLA",
        "data_classification": DataClassification.CONFIDENTIAL.value,
        "status": "GRANTED",
    }
    privacy_repo.withdraw_consent.return_value = {
        "id": str(consent_id),
        "tenant_id": str(tenant_id),
        "subject_email": "customer@abc.vn",
        "purpose": "Chăm sóc khách hàng & SLA",
        "data_classification": DataClassification.CONFIDENTIAL.value,
        "status": "WITHDRAWN",
    }

    audit_repo = AsyncMock()
    session = AsyncMock()
    use_case = PrivacyComplianceUseCase(
        privacy_repo=privacy_repo,
        user_repo=AsyncMock(),
        audit_log_repo=audit_repo,
        session=session,
    )

    classes = await use_case.get_classifications(tenant_id)
    assert [c["code"] for c in classes] == [
        "PUBLIC",
        "INTERNAL",
        "CONFIDENTIAL",
        "SECRET",
    ]
    assert classes[2]["active_consents"] == 5

    created = await use_case.record_consent(
        ctx,
        subject_email="Customer@abc.vn",
        purpose="Chăm sóc khách hàng & SLA",
        data_classification="CONFIDENTIAL",
        ip_address="127.0.0.1",
    )
    assert created["status"] == "GRANTED"

    withdrawn = await use_case.withdraw_consent(ctx, consent_id=consent_id)
    assert withdrawn["status"] == "WITHDRAWN"
    assert audit_repo.insert_log.await_count == 2


@pytest.mark.asyncio
async def test_dsar_anonymize_scrubs_pii_and_revokes_services():
    tenant_id = uuid.uuid4()
    target_id = uuid.uuid4()
    target_kid = uuid.uuid4()
    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        email="admin@ictu.vn",
        full_name="Admin",
    )
    target_user = UserEntity(
        id=target_id,
        tenant_id=tenant_id,
        keycloak_id=target_kid,
        email="nguyenvana@ictu.vn",
        full_name="Nguyễn Văn A",
        roles=["user"],
        is_active=True,
    )

    user_repo = AsyncMock()
    user_repo.get_by_email.return_value = target_user
    privacy_repo = AsyncMock()
    privacy_repo.anonymize_user_record.return_value = True
    privacy_repo.withdraw_all_for_subject.return_value = 3
    dsar_id = uuid.uuid4()
    privacy_repo.create_dsar_request.return_value = {
        "id": str(dsar_id),
        "request_type": "ANONYMIZE",
        "status": "COMPLETED",
        "affected_tables": ["users", "data_consents"],
    }
    keycloak = AsyncMock()
    mattermost = AsyncMock()
    mattermost.deactivate_user_by_email.return_value = {"status": "revoked"}
    outline = AsyncMock()
    outline.suspend_user_by_email.return_value = {"status": "revoked"}
    audit_repo = AsyncMock()
    session = AsyncMock()

    use_case = PrivacyComplianceUseCase(
        privacy_repo=privacy_repo,
        user_repo=user_repo,
        audit_log_repo=audit_repo,
        keycloak_adapter=keycloak,
        mattermost_adapter=mattermost,
        outline_adapter=outline,
        session=session,
    )

    receipt = await use_case.execute_dsar_anonymize(
        ctx,
        target_email="nguyenvana@ictu.vn",
        reason="Yêu cầu xóa dữ liệu NĐ13",
        realm="proteus",
    )

    assert receipt["status"] == "COMPLETED"
    anon_call = privacy_repo.anonymize_user_record.call_args.kwargs
    assert anon_call["anonymized_email"].startswith("anon_")
    assert anon_call["anonymized_email"].endswith("@redacted.local")
    assert anon_call["anonymized_name"] == "Đã ẩn danh (NĐ13)"
    keycloak.disable_user.assert_awaited_once()
    keycloak.logout_user.assert_awaited_once()
    mattermost.deactivate_user_by_email.assert_awaited_once_with("nguyenvana@ictu.vn")
    outline.suspend_user_by_email.assert_awaited_once_with("nguyenvana@ictu.vn")
    assert audit_repo.insert_log.call_args.kwargs["action"] == "privacy.dsar.anonymize"


@pytest.mark.asyncio
async def test_enforce_admin_2fa_and_realm_import_config():
    tenant_id = uuid.uuid4()
    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        email="superadmin@ictu.vn",
        full_name="Superadmin",
    )
    admin_kid = uuid.uuid4()
    user_repo = AsyncMock()
    user_repo.list_by_tenant.return_value = [
        UserEntity(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            keycloak_id=admin_kid,
            email="admin@ictu.vn",
            full_name="Admin",
            roles=["tenant_admin"],
            is_active=True,
        ),
        UserEntity(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            keycloak_id=uuid.uuid4(),
            email="staff@ictu.vn",
            full_name="Staff",
            roles=["user"],
            is_active=True,
        ),
    ]

    put_payloads: list[dict] = []

    def kc_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/realms/master/protocol/openid-connect/token":
            return httpx.Response(200, json={"access_token": "adm-tok"})
        if request.url.path == f"/admin/realms/proteus/users/{admin_kid}":
            if request.method == "GET":
                return httpx.Response(
                    200,
                    json={
                        "id": str(admin_kid),
                        "username": "admin",
                        "requiredActions": [],
                    },
                )
            if request.method == "PUT":
                put_payloads.append(json.loads(request.content.decode("utf-8")))
                return httpx.Response(204)
        return httpx.Response(404)

    client = httpx.AsyncClient(transport=httpx.MockTransport(kc_handler))
    kc_adapter = KeycloakAdapter(client=client)
    use_case = PrivacyComplianceUseCase(
        privacy_repo=AsyncMock(),
        user_repo=user_repo,
        audit_log_repo=AsyncMock(),
        keycloak_adapter=kc_adapter,
        session=AsyncMock(),
    )

    summary = await use_case.enforce_admin_2fa(ctx, realm="proteus")
    await client.aclose()

    assert summary["total_admins"] == 1
    assert summary["enforced"] == 1
    assert put_payloads and "CONFIGURE_TOTP" in put_payloads[0]["requiredActions"]

    realm_path = (
        Path(__file__).resolve().parents[5]
        / "deploy"
        / "keycloak"
        / "realm-import.json"
    )
    realm_data = json.loads(realm_path.read_text(encoding="utf-8"))
    assert realm_data["otpPolicyType"] == "totp"
    admin_user = next(u for u in realm_data["users"] if u["username"] == "admin")
    assert "CONFIGURE_TOTP" in admin_user["requiredActions"]
