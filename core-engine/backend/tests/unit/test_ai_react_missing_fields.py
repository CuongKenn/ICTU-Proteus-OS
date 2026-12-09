# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho non-retryable ReAct failures (missing_fields / RBAC) và core.chat.reply."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.domain.entities import AICommandStatus, TenantContext
from app.core.use_cases.ai_chat import AIChatDTO, AIChatUseCase
from app.core.use_cases.ai_command import AICommandDTO, AICommandUseCase


def _make_dto(text: str = "Thêm nhân viên Lê Văn Đức vào công ty") -> AIChatDTO:
    return AIChatDTO(session_id=uuid.uuid4(), natural_language_input=text)


def _make_cmd(
    action: str = "hr.wf_employee_onboarding",
    effect: str = "write",
    params: dict | None = None,
) -> AICommandDTO:
    return AICommandDTO(
        command_id=uuid.uuid4(),
        dsl_version="1.0",
        action=action,
        effect=effect,
        parameters=params or {"raw_input": "Thêm nhân viên Lê Văn Đức vào công ty"},
    )


@pytest.mark.asyncio
async def test_run_react_stops_immediately_on_missing_fields_without_calling_llm():
    llm_mock = AsyncMock()
    llm_mock.ainvoke_json.return_value = SimpleNamespace(
        content='{"thought": "should not run", "next_action": {"action": "core.chat.reply", "effect": "read"}}'
    )

    missing_msg = (
        "Thiếu thông tin bắt buộc cho Thêm nhân viên: Phòng ban, Chức vụ. "
        "Vui lòng bổ sung rồi thử lại."
    )
    uc_mock = AsyncMock()
    uc_mock.execute.return_value = (
        AICommandStatus.FAILED,
        missing_msg,
        {
            "error": missing_msg,
            "action": "hr.wf_employee_onboarding",
            "missing_fields": ["department", "position", "hire_date", "email"],
        },
    )
    uc_mock.ai_command_repo = AsyncMock()

    chat = AIChatUseCase(llm_port=llm_mock, ai_command_use_case=uc_mock)
    status, message, result = await chat._run_react(
        [_make_cmd()], _make_dto(), {"tenant_id": uuid.uuid4()}
    )

    assert status == AICommandStatus.FAILED
    assert missing_msg in message
    assert "Xin chào! Tôi có thể giúp gì cho bạn?" not in message
    assert len(result["steps"]) == 1
    llm_mock.ainvoke_json.assert_not_awaited()
    llm_mock.ainvoke.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_react_stops_immediately_on_rbac_denial_without_calling_llm():
    llm_mock = AsyncMock()
    rbac_msg = "Bạn chưa có quyền thực hiện thao tác hr.wf_employee_onboarding."
    uc_mock = AsyncMock()
    uc_mock.execute.return_value = (
        AICommandStatus.FAILED,
        rbac_msg,
        {"error": rbac_msg},
    )
    uc_mock.ai_command_repo = AsyncMock()

    chat = AIChatUseCase(llm_port=llm_mock, ai_command_use_case=uc_mock)
    status, message, result = await chat._run_react(
        [_make_cmd()], _make_dto(), {"tenant_id": uuid.uuid4()}
    )

    assert status == AICommandStatus.FAILED
    assert rbac_msg in message
    assert len(result["steps"]) == 1
    llm_mock.ainvoke_json.assert_not_awaited()
    llm_mock.ainvoke.assert_not_awaited()


@pytest.mark.asyncio
async def test_execute_local_read_core_chat_reply_accepts_alternate_text_keys():
    uc = AICommandUseCase(
        plugin_repo=AsyncMock(),
        ai_command_repo=AsyncMock(),
        dsl_dry_run_repo=AsyncMock(),
        role_repo=AsyncMock(),
        mattermost_adapter=AsyncMock(),
        n8n_adapter=AsyncMock(),
    )
    ctx = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), roles=["user"])

    handled1, res1 = await uc._execute_local_read(
        _make_cmd(
            "core.chat.reply", "read", {"message": "Vui lòng bổ sung phòng ban."}
        ),
        ctx,
    )
    handled2, res2 = await uc._execute_local_read(
        _make_cmd("core.chat.reply", "read", {"text": "Bạn cần nhập email công việc."}),
        ctx,
    )
    dto_approval = AICommandDTO(
        command_id=uuid.uuid4(),
        dsl_version="1.0",
        action="core.chat.reply",
        effect="read",
        parameters={"raw_input": "hello"},
        approval_message="Phản hồi từ approval_message.",
    )
    handled3, res3 = await uc._execute_local_read(dto_approval, ctx)

    assert (handled1, res1) == (True, "Vui lòng bổ sung phòng ban.")
    assert (handled2, res2) == (True, "Bạn cần nhập email công việc.")
    assert (handled3, res3) == (True, "Phản hồi từ approval_message.")


def test_summarize_does_not_overwrite_earlier_failure_with_default_empty_greeting():
    chat = AIChatUseCase(llm_port=AsyncMock(), ai_command_use_case=AsyncMock())
    outcomes = [
        {
            "index": 1,
            "action": "hr.wf_employee_onboarding",
            "status": AICommandStatus.FAILED.value,
            "message": "Thiếu thông tin bắt buộc: Phòng ban.",
            "result": {"missing_fields": ["department"]},
        },
        {
            "index": 2,
            "action": "core.chat.reply",
            "status": AICommandStatus.COMPLETED.value,
            "message": "ok",
            "result": "Xin chào! Tôi có thể giúp gì cho bạn?",
        },
    ]

    overall, summary, _ = chat._summarize(
        outcomes, 1, thoughts=["fallback"], end_reason="finish"
    )
    assert overall == AICommandStatus.FAILED
    assert "Thiếu thông tin bắt buộc: Phòng ban." in summary
    assert "Xin chào! Tôi có thể giúp gì cho bạn?" not in summary
