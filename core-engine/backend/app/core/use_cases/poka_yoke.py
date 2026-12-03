# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Poka-Yoke Helper — Chặn chuyển đổi trạng thái khi thiếu trường bắt buộc (#902)."""

from __future__ import annotations

from typing import Any

from app.core.domain.exceptions import (
    DSLInvalidParametersError,
    InsufficientPermissionsError,
)
from app.core.domain.permissions import has_admin_role
from app.core.domain.plugin_manifest import (
    ManifestProcessEntity,
    ManifestProcessTransition,
    PluginManifest,
)


def _is_missing_or_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, list | dict | set | tuple):
        return len(value) == 0
    return False


def _find_process_entity(
    manifest: PluginManifest,
    *,
    table: str = "",
    action: str | None = None,
) -> ManifestProcessEntity | None:
    process_cfg = getattr(manifest, "process", None)
    if process_cfg is None or not getattr(process_cfg, "entities", None):
        return None
    if table:
        for ent in process_cfg.entities:
            if ent.table == table:
                return ent
    if action:
        for ent in process_cfg.entities:
            for tr in ent.transitions:
                if tr.action == action:
                    return ent
    return None


def _match_transition(
    entity: ManifestProcessEntity,
    *,
    current_state: str,
    target_state: str,
    action: str | None = None,
) -> ManifestProcessTransition | None:
    candidates = [t for t in entity.transitions if t.to_state == target_state]
    if action:
        action_matches = [t for t in candidates if t.action in (action, None)]
        if action_matches:
            candidates = action_matches
    # Ưu tiên exact match trước wildcard "*"
    for tr in candidates:
        if current_state and tr.from_state == current_state:
            return tr
    for tr in candidates:
        if tr.from_state == "*":
            return tr
    return None


def enforce_transition_guard(
    manifest: PluginManifest | None,
    *,
    table: str = "",
    current_record: dict[str, Any] | None = None,
    update_payload: dict[str, Any] | None = None,
    user_roles: list[str] | None = None,
    action: str | None = None,
) -> ManifestProcessTransition | None:
    """Kiểm tra state machine và rào chắn Poka-Yoke trước khi chuyển trạng thái.

    Nếu vi phạm:
    - Thiếu trường bắt buộc / chuyển trạng thái không hợp lệ → DSLInvalidParametersError (400/422)
    - Thiếu vai trò được phép chuyển trạng thái → InsufficientPermissionsError (403)
    """
    if manifest is None or not isinstance(update_payload, dict):
        return None

    entity = _find_process_entity(manifest, table=table, action=action)
    if entity is None:
        return None

    status_field = entity.status_field or "status"
    raw_target = update_payload.get(status_field)
    if raw_target is None and action:
        raw_target = update_payload.get("new_status")

    # Nếu không có thay đổi trạng thái mà action được gắn trực tiếp với 1 transition có to_state
    if raw_target is None and action:
        matched_by_action = next(
            (t for t in entity.transitions if t.action == action), None
        )
        if matched_by_action is not None:
            raw_target = matched_by_action.to_state

    if raw_target is None:
        return None

    target_state = str(raw_target).strip()
    if not target_state:
        return None

    if entity.states and target_state not in entity.states:
        raise DSLInvalidParametersError(
            f"Trạng thái '{target_state}' không hợp lệ cho bảng '{entity.table}'. "
            f"Trạng thái hợp lệ: {', '.join(entity.states)}."
        )

    current_state = str(
        (current_record or {}).get(status_field) or entity.initial_state or ""
    ).strip()

    # Giữ nguyên trạng thái hiện tại (trừ khi guard chỉ định explicit self-transition)
    if (
        current_record is not None
        and str(current_record.get(status_field) or "").strip() == target_state
    ):
        return None

    matched = _match_transition(
        entity,
        current_state=current_state,
        target_state=target_state,
        action=action,
    )
    if entity.transitions and matched is None:
        raise DSLInvalidParametersError(
            f"Không cho phép chuyển trạng thái từ '{current_state or 'UNKNOWN'}' "
            f"sang '{target_state}' cho '{entity.table}'."
        )

    if matched is None:
        return None

    guard = matched.guard
    if guard and guard.allowed_roles and not has_admin_role(user_roles):
        role_set = set(user_roles or [])
        if not (role_set & set(guard.allowed_roles)):
            raise InsufficientPermissionsError(
                f"Chỉ vai trò {', '.join(guard.allowed_roles)} mới được phép chuyển "
                f"'{entity.table}' sang trạng thái '{target_state}'."
            )

    required_fields: list[str] = list(matched.required_fields or [])
    if guard:
        for f_name in [*guard.required_fields, *guard.non_empty_fields]:
            if f_name not in required_fields:
                required_fields.append(f_name)

    if not required_fields:
        return matched

    merged = {**(current_record or {}), **update_payload}
    missing = [f for f in required_fields if _is_missing_or_empty(merged.get(f))]
    if missing:
        if guard and guard.error_message:
            raise DSLInvalidParametersError(
                f"{guard.error_message} (Thiếu: {', '.join(missing)})"
            )
        raise DSLInvalidParametersError(
            f"Không thể chuyển '{entity.table}' sang trạng thái '{target_state}': "
            f"thiếu trường bắt buộc {', '.join(missing)}."
        )
    return matched
