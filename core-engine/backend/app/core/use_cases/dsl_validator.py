# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Use Case — DSL Validator Engine
# Xác thực 5 quy tắc trước khi chạy AI Command theo dsl-spec.md §6.

import uuid
from pathlib import Path
from typing import Any

import jsonschema

from app.adapters.repositories.base import AbstractPluginRepository
from app.core.domain.exceptions import (
    DSLInvalidParametersError as DomainDSLInvalidParametersError,
)
from app.core.formal_verification import Z3FormalVerifier, Z3VerificationError


class DSLValidationError(Exception):
    pass


class DSLInvalidActionError(DSLValidationError):
    pass


class DSLPermissionDeniedError(DSLValidationError):
    pass


class DSLPluginNotActiveError(DSLValidationError):
    pass


class DSLInvalidParametersError(DSLValidationError):
    pass


class DSLVersionCompatError(DSLValidationError):
    pass


class DSLValidator:
    def __init__(
        self,
        plugin_repo: AbstractPluginRepository,
        role_repo,
        tenant_id: str,
        user_id: str,
        manifest_parser=None,
        roles: list[str] | None = None,
    ):
        """
        Khởi tạo Validator với Plugin Repository để kiểm tra DB constraint.
        manifest_parser (tùy chọn): cho phép action 2-part {prefix}.{workflow_id}
        của plugin đã cài (dynamic catalog) — kiểm tra workflow tồn tại trong manifest.
        roles (tùy chọn): hỗ trợ admin bypass (#733).
        """
        self.plugin_repo = plugin_repo
        self.role_repo = role_repo
        self.tenant_id = tenant_id
        self.user_id = user_id
        self.manifest_parser = manifest_parser
        self.roles = roles or []
        self.last_z3_proof: dict[str, Any] | None = None

    async def _get_user_permissions(self) -> list[str]:
        if not self.role_repo:
            return []
        tenant_uuid = None
        if self.tenant_id:
            try:
                tenant_uuid = uuid.UUID(str(self.tenant_id))
            except (ValueError, TypeError, AttributeError):
                tenant_uuid = None
        try:
            user_uuid = uuid.UUID(str(self.user_id)) if self.user_id else None
        except (ValueError, TypeError, AttributeError):
            user_uuid = self.user_id

        try:
            perms = await self.role_repo.get_user_permissions(
                user_id=user_uuid, tenant_id=tenant_uuid
            )
        except TypeError:
            perms = await self.role_repo.get_user_permissions(user_uuid)
        return [str(p) for p in (perms or [])]

    async def validate(self, dsl_payload: dict[str, Any]):
        """
        Kiểm tra 5 quy tắc theo đặc tả DSL.
        """
        # Rule 5: Version compat
        version = dsl_payload.get("dsl_version") or dsl_payload.get("version")
        if version != "1.0":
            raise DSLVersionCompatError(
                f"Unsupported DSL version: {version}. Expected 1.0."
            )

        # Parse action structure: e.g. "hr.leave_requests.batch_approve"
        # hoặc action 2-part "hr.leave_request" (workflow của plugin đã cài).

        action = dsl_payload.get("action", "")

        # Rule 1: Effect validation & reconciliation (chống bypass approval #684)
        from app.core.use_cases.action_catalog import derive_action_effect

        derived_effect = derive_action_effect(action)
        client_effect = dsl_payload.get("effect")
        if client_effect is not None:
            if derived_effect in ("write", "critical") and client_effect == "read":
                raise DSLInvalidParametersError(
                    f"Action '{action}' là hành động '{derived_effect}', "
                    f"không thể khai báo bypass effect='{client_effect}'."
                )
        else:
            dsl_payload["effect"] = derived_effect
        parts = action.split(".")
        if len(parts) == 2 and all(parts) and self.manifest_parser is not None:
            await self._validate_plugin_workflow_action(action, dsl_payload)
            return True
        if len(parts) < 3:
            raise DSLInvalidActionError(
                f"Invalid action format: {action}. Expected plugin.resource.method"
            )

        plugin_code = parts[0]
        resource = parts[1]
        method = parts[2]

        # Rule 3: Plugin installed + ACTIVE
        if plugin_code != "core":
            from app.core.use_cases.action_catalog import resolve_plugin_code

            # Resolve prefix (VD: 'it' -> 'it-helpdesk-module', 'lab' -> 'lab-*-module')
            db_plugin_code = (
                plugin_code
                if plugin_code.endswith("-module")
                else resolve_plugin_code(
                    plugin_code, manifest_parser=self.manifest_parser
                )
            )

            status = await self.plugin_repo.get_tenant_plugin_status_by_code(
                tenant_id=self.tenant_id, plugin_code=db_plugin_code
            )
            if not status or status.value != "ACTIVE":
                # Fallback to the original plugin code just in case
                status = await self.plugin_repo.get_tenant_plugin_status_by_code(
                    tenant_id=self.tenant_id, plugin_code=plugin_code
                )

                if not status or status.value != "ACTIVE":
                    err = DSLPluginNotActiveError(
                        f"Plugin {db_plugin_code} is not installed or not ACTIVE."
                    )
                    err.plugin_code = db_plugin_code  # type: ignore[attr-defined]
                    raise err

        # Rule 2: Permission check (bỏ qua cho core public read actions:
        # docs/dsl-spec.md §3.1 "mọi role" — chỉ khi effect khai báo là read).
        from app.core.use_cases.action_catalog import CORE_PUBLIC_READ_ACTIONS

        if not (
            action in CORE_PUBLIC_READ_ACTIONS and dsl_payload.get("effect") == "read"
        ):
            from app.core.domain.permissions import (
                has_admin_role,
                has_wildcard_permission,
            )

            if not has_admin_role(self.roles):
                perms_str = await self._get_user_permissions()
                if not has_wildcard_permission(perms_str):
                    req_perms = [
                        f"{plugin_code}:{resource}:{method}",
                        f"{plugin_code}.{resource}.{method}",
                        f"{plugin_code}:*",
                        f"{plugin_code}.*",
                    ]
                    if not any(rp in perms_str for rp in req_perms):
                        err = DSLPermissionDeniedError(
                            f"User {self.user_id} lacks permission {req_perms[0]}"
                        )
                        err.plugin_code = plugin_code  # type: ignore[attr-defined]
                        err.is_read_only = False  # type: ignore[attr-defined]
                        err.action = action  # type: ignore[attr-defined]
                        raise err

        # Rule 4: Parameters JSON Schema
        params = dsl_payload.get("parameters", {})
        # Giả lập Schema đơn giản dựa vào action
        # Thực tế Schema lưu trong DB hoặc Manifest của Plugin
        schema = {"type": "object", "properties": {}, "additionalProperties": True}

        if action == "hr.leave_requests.batch_approve":
            schema = {
                "type": "object",
                "properties": {
                    "request_ids": {"type": "array", "items": {"type": "string"}},
                    "reason": {"type": "string"},
                    "raw_input": {"type": "string"},
                },
                # Bỏ qua bắt buộc "request_ids" vì AI thường chỉ trả "raw_input"
            }

        try:
            jsonschema.validate(instance=params, schema=schema)
        except jsonschema.exceptions.ValidationError as e:
            raise DSLInvalidParametersError(
                f"Parameter validation failed: {e.message}"
            ) from e

        # Rule 6: Mathematical & Logical Invariant Verification (Formal Verification)
        try:
            verifier = Z3FormalVerifier(tenant_id=self.tenant_id, user_id=self.user_id)
            verifier.verify_dsl(dsl_payload)
            self.last_z3_proof = verifier.last_proof
        except (Z3VerificationError, DomainDSLInvalidParametersError) as e:
            self.last_z3_proof = getattr(e, "proof", None)
            err = DSLInvalidParametersError(str(e))
            err.z3_proof = self.last_z3_proof  # type: ignore[attr-defined]
            raise err from e

        return True

    async def _validate_plugin_workflow_action(
        self, action: str, dsl_payload: dict[str, Any]
    ) -> None:
        """Validate action 2-part {prefix}.{workflow_id} (dynamic catalog).

        - Plugin {prefix}-module (hoặc multi-word {prefix}-*-module) phải ACTIVE.
        - Workflow webhook phải tồn tại trong manifest.
        - User phải có ít nhất 1 permission thuộc nhóm {prefix}:*
          (cùng convention với PluginActionUseCase).
        """
        from app.core.use_cases.action_catalog import split_plugin_action

        split = split_plugin_action(action, manifest_parser=self.manifest_parser)
        if split is None or self.manifest_parser is None:
            raise DSLInvalidActionError(f"Invalid action format: {action}.")
        db_plugin_code, workflow_id = split
        prefix = action.split(".")[0]

        status = await self.plugin_repo.get_tenant_plugin_status_by_code(
            tenant_id=self.tenant_id, plugin_code=db_plugin_code
        )
        if not status or status.value != "ACTIVE":
            err = DSLPluginNotActiveError(
                f"Plugin {db_plugin_code} is not installed or not ACTIVE."
            )
            err.plugin_code = db_plugin_code  # type: ignore[attr-defined]
            raise err

        try:
            manifest = self.manifest_parser.parse(db_plugin_code)
        except Exception as e:
            raise DSLInvalidActionError(
                f"Plugin '{db_plugin_code}' không tồn tại: {e}"
            ) from e
        from app.core.use_cases.action_catalog import (
            VIRTUAL_PLUGIN_WORKFLOW_IDS,
            _should_expose_record_read,
            _should_expose_record_update,
        )

        workflow_ids = {
            (getattr(wf, "id", None) or Path(wf.file).stem)
            for wf in manifest.workflows or []
            if getattr(wf, "trigger", None) == "webhook"
        }
        if workflow_id not in workflow_ids and not (
            workflow_id in VIRTUAL_PLUGIN_WORKFLOW_IDS
            and (
                _should_expose_record_update(self.manifest_parser, manifest)
                or _should_expose_record_read(self.manifest_parser, manifest)
            )
        ):
            raise DSLInvalidActionError(
                f"Action '{action}' không thuộc plugin '{db_plugin_code}'."
            )

        from app.core.domain.permissions import (
            filter_plugin_permissions,
            has_admin_role,
            has_wildcard_permission,
        )

        perms_str: list[str] = []
        user_plugin_perms: list[str] = []
        if not has_admin_role(self.roles):
            perms_str = await self._get_user_permissions()
            if not has_wildcard_permission(perms_str):
                user_plugin_perms = filter_plugin_permissions(
                    perms_str, db_plugin_code, action_prefix=prefix
                )
                if not user_plugin_perms:
                    err = DSLPermissionDeniedError(
                        f"User {self.user_id} lacks permission '{prefix}:*'."
                    )
                    err.plugin_code = db_plugin_code  # type: ignore[attr-defined]
                    err.is_read_only = False  # type: ignore[attr-defined]
                    err.action = action  # type: ignore[attr-defined]
                    raise err

        from app.core.use_cases.action_catalog import derive_action_effect

        derived_effect = derive_action_effect(action)
        client_effect = dsl_payload.get("effect")
        if client_effect is not None:
            if derived_effect in ("write", "critical") and client_effect == "read":
                raise DSLInvalidParametersError(
                    f"Action '{action}' là hành động '{derived_effect}', "
                    f"không thể khai báo bypass effect='{client_effect}'."
                )
        else:
            dsl_payload["effect"] = derived_effect

        # Action 2-part workflow write: user chỉ có quyền read thì phải REJECT (#684)
        if not has_admin_role(self.roles):
            if derived_effect in ("write", "critical") and not has_wildcard_permission(
                perms_str
            ):
                has_write_perm = any(
                    not (
                        p.endswith(":read")
                        or p.endswith(".read")
                        or p.endswith(":view")
                        or p.endswith(".view")
                    )
                    for p in user_plugin_perms
                )
                if not has_write_perm:
                    err = DSLPermissionDeniedError(
                        f"User {self.user_id} chỉ có quyền đọc (read-only), "
                        f"không được kích hoạt workflow ghi '{action}'."
                    )
                    err.plugin_code = db_plugin_code  # type: ignore[attr-defined]
                    err.is_read_only = True  # type: ignore[attr-defined]
                    err.action = action  # type: ignore[attr-defined]
                    raise err

        params = dsl_payload.get("parameters", {})
        if not isinstance(params, dict):
            raise DSLInvalidParametersError("Parameters phải là một JSON object.")

        if hasattr(self.manifest_parser, "resolve_plugin_dir"):
            plugin_root = self.manifest_parser.resolve_plugin_dir(db_plugin_code)
            if plugin_root is not None:
                ui_schema_file = Path(plugin_root) / "ui_schema.json"
                if ui_schema_file.is_file():
                    import json

                    from app.core.use_cases.plugin_contract_verifier import (
                        validate_action_payload_against_ui_schema,
                    )

                    try:
                        ui_schema = json.loads(
                            ui_schema_file.read_text(encoding="utf-8-sig")
                        )
                    except (OSError, json.JSONDecodeError):
                        ui_schema = None
                    val_errors = validate_action_payload_against_ui_schema(
                        workflow_id, params, ui_schema
                    )
                    if val_errors:
                        raise DSLInvalidParametersError(
                            "Dữ liệu đầu vào không hợp lệ: " + "; ".join(val_errors)
                        )

        try:
            verifier = Z3FormalVerifier(tenant_id=self.tenant_id, user_id=self.user_id)
            verifier.verify_dsl(dsl_payload)
            self.last_z3_proof = verifier.last_proof
        except (Z3VerificationError, DomainDSLInvalidParametersError) as e:
            self.last_z3_proof = getattr(e, "proof", None)
            err = DSLInvalidParametersError(str(e))
            err.z3_proof = self.last_z3_proof  # type: ignore[attr-defined]
            raise err from e
