# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Core Use Case — Generic Plugin Action Dispatcher
#
# Cho phép Micro-UI gọi N workflow webhook của plugin qua MỘT endpoint duy nhất:
#   POST /api/v1/plugins/{code}/actions/{action}  {payload}
# mà core backend không cần thêm endpoint riêng cho từng plugin
# (giữ tính isolated: logic nghiệp vụ nằm trong plugins/<code>/workflows/*.json).
#
# Luồng loose coupling:
#   UI --(action name)--> Use Case --(Port)--> N8nAdapter --(webhook URL)--> n8n
# UI không biết webhook URL, không biết n8n. Thay engine khác chỉ cần
# adapter mới implement cùng cách resolve action → URL.

from __future__ import annotations

import json
import logging
import re
import uuid
from pathlib import Path
from typing import Any

from app.adapters.external.n8n_adapter import N8nAdapter
from app.adapters.repositories.base import AbstractPluginRepository
from app.adapters.repositories.role_repo import RoleRepository
from app.core.domain.entities import PluginStatus, TenantContext
from app.core.domain.exceptions import (
    DSLInvalidActionError,
    DSLInvalidParametersError,
    DSLPluginNotActiveError,
    InsufficientPermissionsError,
    PluginNotFoundError,
)
from app.core.domain.permissions import (
    filter_plugin_permissions,
    has_admin_role,
    has_wildcard_permission,
)
from app.core.domain.ports import AbstractManifestParserPort
from app.infrastructure.config import settings

logger = logging.getLogger(__name__)

_ACTION_PATTERN = re.compile(r"^[a-z0-9_-]+$")
_CODE_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_MAX_PAYLOAD_BYTES = 100 * 1024  # Chặn payload quá lớn gửi sang n8n
# Timeout dispatch webhook: workflow AI (LLM local) có thể chạy ~1 phút. Để
# ngắn (30s) sẽ khiến backend timeout rồi retry → chạy LLM trùng + ghi đè điểm.
_ACTION_TIMEOUT_SECONDS = 120.0


class PluginActionUseCase:
    """
    Dispatcher generic cho workflow actions của plugin.

    Không chứa logic nghiệp vụ của bất kỳ plugin cụ thể nào:
    mọi thứ (allowlist action, webhook path, quyền) đều suy ra từ
    manifest.yaml + roles của plugin đó.
    """

    def __init__(
        self,
        plugin_repo: AbstractPluginRepository,
        manifest_parser: AbstractManifestParserPort,
        n8n_adapter: N8nAdapter,
        role_repo: RoleRepository,
    ) -> None:
        self.plugin_repo = plugin_repo
        self.manifest_parser = manifest_parser
        self.n8n_adapter = n8n_adapter
        self.role_repo = role_repo

    # ─── Helpers ──────────────────────────────────────────────

    def _resolve_plugin_root(self, plugin_code: str) -> Path | None:
        resolver = getattr(self.manifest_parser, "resolve_plugin_dir", None)
        if callable(resolver):
            resolved = resolver(plugin_code)
            if isinstance(resolved, Path) and resolved.is_dir():
                return resolved.resolve()
        raw_pdir = getattr(self.manifest_parser, "plugins_dir", None)
        if isinstance(raw_pdir, str | Path):
            candidate = Path(raw_pdir).resolve() / plugin_code
            if candidate.is_dir():
                return candidate.resolve()
        return None

    def _normalize_plugin_code(self, plugin_code: str) -> str:
        """Chuẩn hoá prefix hoặc `<prefix>-module` về `manifest.name` (#884)."""
        if not isinstance(plugin_code, str) or not _CODE_PATTERN.match(plugin_code):
            raise PluginNotFoundError(f"Plugin '{plugin_code}' không tồn tại.")
        if self._resolve_plugin_root(plugin_code) is not None:
            return plugin_code
        from app.core.use_cases.action_catalog import resolve_plugin_code

        stem = plugin_code.removesuffix("-module")
        resolved = resolve_plugin_code(stem, manifest_parser=self.manifest_parser)
        if resolved != plugin_code and self._resolve_plugin_root(resolved) is not None:
            return resolved
        return plugin_code

    def _resolve_workflow(self, plugin_code: str, action: str) -> tuple[Any, str]:
        """
        Trả về (workflow_entry, action_id hiệu dụng).
        Match theo `workflows[].id`, fallback sang stem của `file`
        cho manifest cũ chưa khai báo id.
        """
        from app.adapters.external.local_manifest_parser import ManifestParserError

        try:
            manifest = self.manifest_parser.parse(plugin_code)
        except ManifestParserError as exc:
            raise PluginNotFoundError(f"Plugin '{plugin_code}' không tồn tại.") from exc

        for wf in manifest.workflows:
            effective_id = wf.id or Path(wf.file).stem
            if effective_id == action:
                return wf, effective_id
        raise DSLInvalidActionError(
            f"Action '{action}' không thuộc plugin '{plugin_code}'. "
            f"Xem GET /plugins/{plugin_code}/actions để lấy danh sách."
        )

    async def _require_active_installation(
        self, ctx: TenantContext, plugin_code: str
    ) -> None:
        plugin = await self.plugin_repo.get_by_code_name(plugin_code)
        if not plugin:
            raise PluginNotFoundError(f"Plugin '{plugin_code}' không tồn tại.")
        status = await self.plugin_repo.get_installation_status(
            ctx.tenant_id, plugin.id
        )
        if status != PluginStatus.ACTIVE:
            raise DSLPluginNotActiveError(
                f"Plugin '{plugin_code}' chưa được cài đặt hoặc không ACTIVE "
                f"(trạng thái hiện tại: {status})."
            )

    async def _require_action_permission(
        self, ctx: TenantContext, plugin_code: str, action: str, wf: Any = None
    ) -> None:
        # Admin bypass (đồng nhất với require_permission trong dependencies).
        if has_admin_role(ctx.roles):
            return
        perms = await self.role_repo.get_user_permissions(
            ctx.user_id, tenant_id=ctx.tenant_id
        )
        if has_wildcard_permission(perms):
            return

        prefix = plugin_code.split("-")[0]
        user_plugin_perms = filter_plugin_permissions(perms, plugin_code)
        if not user_plugin_perms:
            raise InsufficientPermissionsError(
                f"Cần quyền thuộc nhóm '{prefix}:*' để gọi action '{action}'."
            )

        # Kiểm tra action có phải read-only không
        action_lower = action.lower()
        wf_name = (getattr(wf, "name", "") or "").lower()
        is_read_action = any(
            kw in action_lower or kw in wf_name
            for kw in ("read", "get", "list", "view", "fetch")
        )

        if is_read_action:
            return

        # Action ghi/duyệt/thay đổi: yêu cầu user phải có quyền ghi, không chỉ read-only
        has_write_perm = any(
            not (
                str(p).endswith(":read")
                or str(p).endswith(".read")
                or str(p).endswith(":view")
                or str(p).endswith(".view")
            )
            for p in user_plugin_perms
        )
        if not has_write_perm:
            raise InsufficientPermissionsError(
                "User chỉ có quyền đọc (read-only), không được dispatch "
                f"workflow ghi '{action}'."
            )

    def _resolve_webhook_url(
        self, plugin_code: str, wf: Any, tenant_id: Any = None
    ) -> str:
        """Đọc workflow JSON, lấy webhook node path → dựng URL n8n."""
        if not _CODE_PATTERN.match(plugin_code):
            raise PluginNotFoundError(f"Plugin '{plugin_code}' không tồn tại.")
        wf_rel = getattr(wf, "file", "") or ""
        if not isinstance(wf_rel, str) or ".." in wf_rel or wf_rel.startswith("/"):
            raise DSLInvalidParametersError(f"File workflow '{wf_rel}' không hợp lệ.")
        plugin_root = self._resolve_plugin_root(plugin_code)
        if plugin_root is None:
            plugins_dir = Path(self.manifest_parser.plugins_dir).resolve()
            plugin_root = (plugins_dir / plugin_code).resolve()
        wf_path = (plugin_root / wf_rel).resolve()
        try:
            _inside = wf_path.is_relative_to(plugin_root)
        except AttributeError:  # Python < 3.9
            _inside = plugin_root in wf_path.parents or wf_path == plugin_root
        if not _inside:
            raise DSLInvalidParametersError(
                f"File workflow '{wf_rel}' vượt ngoài plugins_dir."
            )
        if not wf_path.is_file():
            raise DSLInvalidParametersError(
                f"File workflow '{wf.file}' của action không tồn tại."
            )
        try:
            with open(wf_path, encoding="utf-8-sig") as f:
                wf_json = json.load(f)
        except (json.JSONDecodeError, OSError) as exc:
            raise DSLInvalidParametersError(
                f"File workflow '{wf.file}' không đọc được: {exc}"
            ) from exc

        path = None
        for node in wf_json.get("nodes", []):
            if node.get("type") == "n8n-nodes-base.webhook":
                path = (node.get("parameters", {}) or {}).get("path")
                if path:
                    break
        if not path and getattr(wf, "webhook_path", None):
            path = getattr(wf, "webhook_path", None)
        if not path:
            raise DSLInvalidParametersError(
                f"Workflow '{wf.file}' không có webhook node — "
                f"chỉ workflow trigger='webhook' mới gọi được qua API."
            )
        if tenant_id:
            tenant_short = str(tenant_id).replace("-", "")[:8]
            clean_path = str(path).lstrip("/")
            if not clean_path.startswith(f"t_{tenant_short}_"):
                path = f"t_{tenant_short}_{clean_path}"
        base = settings.N8N_URL.rstrip("/")
        return f"{base}/webhook/{str(path).lstrip('/')}"

    # ─── Public API ───────────────────────────────────────────

    async def list_actions(
        self, ctx: TenantContext, plugin_code: str
    ) -> list[dict[str, Any]]:
        """Liệt kê các webhook actions UI có thể gọi (để render nút động)."""
        plugin_code = self._normalize_plugin_code(plugin_code)
        from app.adapters.external.local_manifest_parser import ManifestParserError

        try:
            manifest = self.manifest_parser.parse(plugin_code)
        except ManifestParserError as exc:
            raise PluginNotFoundError(f"Plugin '{plugin_code}' không tồn tại.") from exc

        return [
            {
                "action": wf.id or Path(wf.file).stem,
                "name": wf.name,
                "description": wf.description,
                "trigger": wf.trigger,
            }
            for wf in manifest.workflows
            if wf.trigger == "webhook"
        ]

    async def execute(
        self,
        ctx: TenantContext,
        plugin_code: str,
        action: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """
        Dispatch 1 action → n8n webhook. Trả về {task_id, action, result}.
        Lỗi n8n (down/timeout/5xx) được propagate dưới dạng N8nAdapterError
        để tầng Entrypoint map sang 502 (không nuốt thành 400).
        """
        plugin_code = self._normalize_plugin_code(plugin_code)
        if ".." in action or "/" in action or "\\" in action:
            raise DSLInvalidActionError(f"Action '{action}' không hợp lệ.")
        if not _ACTION_PATTERN.match(action):
            raise DSLInvalidActionError(f"Action '{action}' không hợp lệ.")
        if not isinstance(payload, dict):
            raise DSLInvalidParametersError("Payload phải là một JSON object.")
        if len(json.dumps(payload, default=str)) > _MAX_PAYLOAD_BYTES:
            raise DSLInvalidParametersError(
                f"Payload vượt quá {_MAX_PAYLOAD_BYTES // 1024}KB."
            )

        wf, effective_action = self._resolve_workflow(plugin_code, action)
        if wf.trigger != "webhook":
            raise DSLInvalidParametersError(
                f"Action '{action}' có trigger='{wf.trigger}' — "
                f"chỉ workflow webhook mới gọi được qua API "
                f"(cron chạy theo lịch, manual chạy bởi admin/AI)."
            )

        await self._require_active_installation(ctx, plugin_code)
        await self._require_action_permission(ctx, plugin_code, action, wf)

        # Poka-Yoke guard (#902): chặn transition thiếu trường ngay trước khi gọi webhook
        from app.core.use_cases.poka_yoke import enforce_transition_guard

        try:
            manifest = self.manifest_parser.parse(plugin_code)
        except Exception:
            manifest = None
        enforce_transition_guard(
            manifest,
            table=str(payload.get("table") or ""),
            current_record=(
                payload.get("current_record")
                if isinstance(payload.get("current_record"), dict)
                else None
            ),
            update_payload=payload,
            user_roles=ctx.roles,
            action=effective_action,
        )

        # Kiểm định đầu vào dựa trên ui_schema.json (nếu có) trước khi gọi n8n
        plugin_root = self._resolve_plugin_root(plugin_code)
        if plugin_root is not None:
            ui_schema_file = plugin_root / "ui_schema.json"
            if ui_schema_file.is_file():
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
                    effective_action, payload, ui_schema
                )
                if val_errors:
                    raise DSLInvalidParametersError(
                        "Dữ liệu đầu vào không hợp lệ: " + "; ".join(val_errors)
                    )

        webhook_url = self._resolve_webhook_url(
            plugin_code, wf, tenant_id=ctx.tenant_id
        )

        task_id = idempotency_key or str(uuid.uuid4())
        # Body PHẲNG (flat): business fields của payload nằm top-level để tương
        # thích với expression sẵn có trong workflow ($json.body.asset_type…).
        # Các trường server-owned spread SAU để chống giả mạo tenant/user.
        envelope = {
            **payload,
            "tenant_id": str(ctx.tenant_id),
            "user_id": str(ctx.user_id),
            "plugin": plugin_code,
            "action": action,
            "idempotency_key": task_id,
        }
        logger.info(
            "Dispatching plugin action",
            extra={
                "plugin": plugin_code,
                "action": action,
                "tenant_id": str(ctx.tenant_id),
                "task_id": task_id,
            },
        )
        result = await self.n8n_adapter.trigger_webhook(
            webhook_url, envelope, timeout=_ACTION_TIMEOUT_SECONDS
        )
        return {"task_id": task_id, "action": action, "result": result}
