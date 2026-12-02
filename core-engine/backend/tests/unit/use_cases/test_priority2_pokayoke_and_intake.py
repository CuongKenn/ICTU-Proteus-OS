# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho Poka-Yoke 4 core plugins & Public Intake Form (DX-Ticket Ch. 6.2.1)."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.core.domain.entities import PluginStatus, TenantEntity
from app.core.domain.exceptions import (
    DSLInvalidParametersError,
    InsufficientPermissionsError,
    PluginNotFoundError,
    TenantNotFoundError,
)
from app.core.use_cases.poka_yoke import enforce_transition_guard
from app.core.use_cases.public_intake import PublicIntakeUseCase


class _BeginNestedCtx:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


def test_crm_poka_yoke_blocks_won_and_lost_without_required_fields():
    manifest = LocalManifestParser().parse("crm-module")
    assert manifest.process is not None
    assert manifest.sla is not None

    with pytest.raises(DSLInvalidParametersError, match="WON"):
        enforce_transition_guard(
            manifest,
            table="crm_opportunities",
            current_record={"stage": "NEGOTIATION", "value": 100_000_000},
            update_payload={"stage": "WON"},
            user_roles=["crm_sales"],
        )

    enforce_transition_guard(
        manifest,
        table="crm_opportunities",
        current_record={"stage": "NEGOTIATION", "value": 100_000_000},
        update_payload={"stage": "WON", "expected_close_date": "2026-12-30"},
        user_roles=["crm_sales"],
    )

    with pytest.raises(DSLInvalidParametersError, match="LOST"):
        enforce_transition_guard(
            manifest,
            table="crm_opportunities",
            current_record={"stage": "PROPOSAL"},
            update_payload={"stage": "LOST", "lost_reason": "   "},
            user_roles=["crm_sales"],
        )

    enforce_transition_guard(
        manifest,
        table="crm_opportunities",
        current_record={"stage": "PROPOSAL"},
        update_payload={"stage": "LOST", "lost_reason": "Khách chọn đối thủ"},
        user_roles=["crm_sales"],
    )


def test_procurement_poka_yoke_blocks_po_approval_without_vendor_or_voucher():
    manifest = LocalManifestParser().parse("procurement-module")
    assert manifest.process is not None
    assert manifest.sla is not None

    with pytest.raises(DSLInvalidParametersError, match="voucher_code"):
        enforce_transition_guard(
            manifest,
            table="procurement_purchase_orders",
            current_record={"status": "pending", "total_amount": 50_000_000},
            update_payload={"status": "approved"},
            user_roles=["procurement_manager"],
        )

    with pytest.raises(InsufficientPermissionsError):
        enforce_transition_guard(
            manifest,
            table="procurement_purchase_orders",
            current_record={"status": "pending", "total_amount": 50_000_000},
            update_payload={
                "status": "approved",
                "vendor_id": str(uuid.uuid4()),
                "voucher_code": "PO-2026-001",
            },
            user_roles=["procurement_staff"],
        )

    enforce_transition_guard(
        manifest,
        table="procurement_purchase_orders",
        current_record={"status": "pending", "total_amount": 50_000_000},
        update_payload={
            "status": "approved",
            "vendor_id": str(uuid.uuid4()),
            "voucher_code": "PO-2026-001",
        },
        user_roles=["procurement_manager"],
    )


def test_finance_poka_yoke_blocks_expense_approval_without_voucher_and_vendor():
    manifest = LocalManifestParser().parse("finance-module")
    assert manifest.process is not None
    assert manifest.sla is not None

    with pytest.raises(DSLInvalidParametersError, match="voucher_code"):
        enforce_transition_guard(
            manifest,
            table="finance_expense_requests",
            current_record={"status": "PENDING", "amount": 12_000_000},
            update_payload={"status": "APPROVED"},
            user_roles=["finance_manager"],
        )

    with pytest.raises(InsufficientPermissionsError):
        enforce_transition_guard(
            manifest,
            table="finance_expense_requests",
            current_record={"status": "PENDING", "amount": 12_000_000},
            update_payload={
                "status": "APPROVED",
                "voucher_code": "PC-2026-099",
                "vendor_name": "FPT IS",
            },
            user_roles=["finance_accountant"],
        )

    enforce_transition_guard(
        manifest,
        table="finance_expense_requests",
        current_record={"status": "PENDING", "amount": 12_000_000},
        update_payload={
            "status": "APPROVED",
            "voucher_code": "PC-2026-099",
            "vendor_name": "FPT IS",
        },
        user_roles=["finance_manager"],
    )


def test_hr_poka_yoke_blocks_leave_approval_and_rejection_without_required_fields():
    manifest = LocalManifestParser().parse("hr-module")
    assert manifest.process is not None
    assert manifest.sla is not None

    with pytest.raises(DSLInvalidParametersError, match="approved_by"):
        enforce_transition_guard(
            manifest,
            table="hr_leave_requests",
            current_record={"status": "PENDING_APPROVAL"},
            update_payload={"status": "APPROVED"},
            user_roles=["hr_manager"],
        )

    with pytest.raises(DSLInvalidParametersError, match="reviewer_note"):
        enforce_transition_guard(
            manifest,
            table="hr_leave_requests",
            current_record={"status": "PENDING_APPROVAL"},
            update_payload={"status": "REJECTED"},
            user_roles=["leave_approver"],
        )

    enforce_transition_guard(
        manifest,
        table="hr_leave_requests",
        current_record={"status": "PENDING_APPROVAL"},
        update_payload={"status": "APPROVED", "approved_by": str(uuid.uuid4())},
        user_roles=["leave_approver"],
    )


@pytest.mark.asyncio
async def test_public_intake_creates_ticket_and_automatch_crm_customer():
    tenant_id = uuid.uuid4()
    plugin_id = uuid.uuid4()
    cat_id = uuid.uuid4()
    cust_id = uuid.uuid4()
    contact_id = uuid.uuid4()

    tenant_repo = AsyncMock()
    tenant_repo.get_by_slug.return_value = TenantEntity(
        id=tenant_id,
        name="ICTU Demo Corp",
        slug="ictu-demo",
        keycloak_realm="proteus",
        plan="pro",
        is_active=True,
    )
    plugin_repo = AsyncMock()
    plugin_repo.get_by_code_name.return_value = SimpleNamespace(id=plugin_id)
    plugin_repo.get_installation_status.return_value = PluginStatus.ACTIVE
    audit_repo = AsyncMock()

    cat_res = MagicMock()
    cat_res.mappings.return_value.all.return_value = [
        {"id": cat_id, "name": "Phần mềm", "description": "Lỗi ứng dụng"}
    ]
    crm_res = MagicMock()
    crm_res.mappings.return_value.first.return_value = {
        "contact_id": contact_id,
        "contact_name": "Nguyễn Văn A",
        "customer_id": cust_id,
        "customer_name": "Công ty Cổ phần Công nghệ ABC",
    }
    sla_res = MagicMock()
    sla_res.first.return_value = (4,)
    insert_res = MagicMock()

    session = MagicMock()
    session.begin_nested.return_value = _BeginNestedCtx()
    session.execute = AsyncMock(side_effect=[cat_res, crm_res, sla_res, insert_res])
    session.commit = AsyncMock()

    use_case = PublicIntakeUseCase(
        tenant_repo=tenant_repo,
        plugin_repo=plugin_repo,
        audit_log_repo=audit_repo,
        session=session,
    )

    with patch("app.core.use_cases.public_intake.set_session_tenant", AsyncMock()):
        receipt = await use_case.submit_ticket(
            "ictu-demo",
            reporter_name="Nguyễn Văn A",
            reporter_email="nguyenvana@abc.com",
            reporter_phone="0901234567",
            title="Lỗi không đồng bộ hóa đơn",
            description="Khi bấm đồng bộ hóa đơn bị báo lỗi timeout.",
            priority="P2",
            ip_address="127.0.0.1",
        )

    assert receipt["ticket_code"].startswith("DXT-")
    assert receipt["matched_customer_id"] == str(cust_id)
    assert receipt["matched_customer_name"] == "Công ty Cổ phần Công nghệ ABC"
    assert receipt["priority"] == "P2"
    audit_repo.insert_log.assert_awaited_once()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_public_intake_rejects_inactive_helpdesk_or_missing_tenant():
    tenant_repo = AsyncMock()
    tenant_repo.get_by_slug.return_value = None
    plugin_repo = AsyncMock()
    audit_repo = AsyncMock()
    session = MagicMock()

    use_case = PublicIntakeUseCase(
        tenant_repo=tenant_repo,
        plugin_repo=plugin_repo,
        audit_log_repo=audit_repo,
        session=session,
    )

    with patch("app.core.use_cases.public_intake.set_session_tenant", AsyncMock()):
        with pytest.raises(TenantNotFoundError):
            await use_case.get_portal_metadata("non-existent")

        tenant_repo.get_by_slug.return_value = TenantEntity(
            id=uuid.uuid4(),
            name="Acme",
            slug="acme",
            keycloak_realm="proteus",
            plan="basic",
            is_active=True,
        )
        plugin_repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())
        plugin_repo.get_installation_status.return_value = PluginStatus.DISABLED
        with pytest.raises(PluginNotFoundError):
            await use_case.get_portal_metadata("acme")
