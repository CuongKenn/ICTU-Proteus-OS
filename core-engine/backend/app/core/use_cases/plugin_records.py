# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Core Use Case — Generic Plugin Records CRUD
#
# Đọc/ghi trực tiếp các bảng dữ liệu của plugin qua MỘT nhóm endpoint duy nhất:
#   GET/POST /api/v1/plugins/{code}/records/{table}
#   PATCH/DELETE /api/v1/plugins/{code}/records/{table}/{id}
# Core không biết gì về asset hay CRM: tên bảng phải nằm trong
# manifest.yaml `database.tables` (allowlist), tên cột lấy từ
# information_schema (DB truth) nên không thể SQL-injection qua key.
#
# Phân vai rõ với dispatcher (plugin_action.py):
# - Quy trình có orchestration (duyệt → gán → nhắn tin) → n8n webhook.
# - CRUD hàng đơn lẻ không có workflow → endpoint này.
# Tenant isolation: mỗi tenant có schema riêng (tenant_<uuid>, do install tạo).
# Mọi query qualify "schema"."bảng" — KHÔNG dùng cột tenant_id (schema đã cách ly).
# Công thức schema phải khớp _step_1_database trong plugin_install.py.

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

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
    plugin_permission_prefixes,
)
from app.core.domain.ports import AbstractManifestParserPort

logger = logging.getLogger(__name__)

_CODE_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_TABLE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
_SCHEMA_PATTERN = re.compile(r"^[a-zA-Z0-9_]+$")
_MAX_LIMIT = 100
_UNSET = object()

# Cột server-owned: client không được set qua create/update (#697).
SERVER_OWNED_COLUMNS = frozenset(
    {
        "id",
        "tenant_id",
        "created_at",
        "updated_at",
        "deleted_at",
        "created_by",
        "updated_by",
    }
)


def _jsonable(value: Any) -> Any:
    """Chuẩn hóa row DB thành JSON-serializable (datetime/UUID/Decimal…)."""
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    return str(value)


def _expand_resource_variants(name: str) -> set[str]:
    """Sinh các biến thể số ít / số nhiều cơ bản cho tên tài nguyên."""
    variants: set[str] = set()
    if not name:
        return variants
    variants.add(name)
    stripped_s = name.rstrip("s")
    if stripped_s:
        variants.add(stripped_s)
    if name.endswith("ies") and len(name) > 3:
        variants.add(name[:-3] + "y")
    elif name.endswith("es") and len(name) > 2:
        variants.add(name[:-2])
    elif name.endswith("s") and len(name) > 1:
        variants.add(name[:-1])
    else:
        variants.add(f"{name}s")
        if name.endswith("y") and len(name) > 1:
            variants.add(name[:-1] + "ies")
        else:
            variants.add(f"{name}es")
    return variants


class PluginRecordsUseCase:
    """CRUD generic cho bảng dữ liệu plugin (allowlist từ manifest)."""

    def __init__(
        self,
        plugin_repo: AbstractPluginRepository,
        manifest_parser: AbstractManifestParserPort,
        role_repo: RoleRepository,
        session: AsyncSession,
    ) -> None:
        self.plugin_repo = plugin_repo
        self.manifest_parser = manifest_parser
        self.role_repo = role_repo
        self.session = session

    # ─── Guards ───────────────────────────────────────────────

    async def _resolve_table(self, plugin_code: str, table: str) -> None:
        if not _CODE_PATTERN.match(plugin_code):
            raise PluginNotFoundError(f"Plugin '{plugin_code}' không tồn tại.")
        if not _TABLE_PATTERN.match(table):
            raise DSLInvalidActionError(f"Bảng '{table}' không hợp lệ.")
        from app.adapters.external.local_manifest_parser import ManifestParserError

        try:
            manifest = self.manifest_parser.parse(plugin_code)
        except ManifestParserError as exc:
            raise PluginNotFoundError(f"Plugin '{plugin_code}' không tồn tại.") from exc
        allowed = manifest.database.tables if manifest.database else []
        if table not in allowed:
            raise DSLInvalidActionError(
                f"Bảng '{table}' không thuộc plugin '{plugin_code}'."
            )

    async def _require_active(self, ctx: TenantContext, plugin_code: str) -> None:
        plugin = await self.plugin_repo.get_by_code_name(plugin_code)
        if not plugin:
            raise PluginNotFoundError(f"Plugin '{plugin_code}' không tồn tại.")
        status = await self.plugin_repo.get_installation_status(
            ctx.tenant_id, plugin.id
        )
        if status != PluginStatus.ACTIVE:
            raise DSLPluginNotActiveError(
                f"Plugin '{plugin_code}' chưa ACTIVE (hiện tại: {status})."
            )

    async def _require_table_permission(
        self, ctx: TenantContext, plugin_code: str, table: str, action: str = "read"
    ) -> None:
        if has_admin_role(ctx.roles):
            return
        perms = await self.role_repo.get_user_permissions(
            ctx.user_id, tenant_id=ctx.tenant_id
        )
        if has_wildcard_permission(perms):
            return

        prefixes = plugin_permission_prefixes(plugin_code) or (
            plugin_code.split("-")[0],
        )
        prefix = prefixes[0]
        user_plugin_perms = filter_plugin_permissions(perms, plugin_code)
        if not user_plugin_perms:
            raise InsufficientPermissionsError(
                f"Cần quyền nhóm '{prefix}:*' để truy cập dữ liệu plugin."
            )

        # Trích xuất full_resource từ tên bảng (VD: hr_leave_requests -> leave_requests)
        full_resource = table
        for pfx in prefixes:
            if table.startswith(f"{pfx}_"):
                full_resource = table[len(pfx) + 1 :]
                break
        base_resources = {full_resource, table}
        if "_" in full_resource:
            parts = [seg for seg in full_resource.split("_") if seg]
            if parts:
                base_resources.add(parts[0])
            if len(parts) >= 2:
                acronym = "".join(seg[0] for seg in parts)
                if len(acronym) >= 2:
                    base_resources.add(acronym)

        candidates: set[str] = set()
        for base in base_resources:
            candidates.update(_expand_resource_variants(base))

        # Wildcard cấp plugin
        plugin_wildcards: set[str] = set()
        for pfx in prefixes:
            plugin_wildcards.update(
                {
                    f"{pfx}:*",
                    f"{pfx}:*:*",
                    f"{pfx}:*:manage",
                    f"{pfx}:*:{action}",
                }
            )
            if action == "read":
                plugin_wildcards.update(
                    {
                        f"{pfx}:*:read",
                        f"{pfx}:*:read_all",
                        f"{pfx}:*:write",
                        f"{pfx}:*:approve",
                    }
                )
            elif action in ("write", "create", "update"):
                plugin_wildcards.update({f"{pfx}:*:write", f"{pfx}:*:approve"})
            elif action == "delete":
                plugin_wildcards.update({f"{pfx}:*:delete", f"{pfx}:*:write"})

        if any(p in user_plugin_perms for p in plugin_wildcards):
            return

        for pfx in prefixes:
            for r in candidates:
                if action == "read":
                    if any(
                        p in user_plugin_perms
                        for p in (
                            f"{pfx}:{r}:read",
                            f"{pfx}:{r}:read_all",
                            f"{pfx}:{r}:write",
                            f"{pfx}:{r}:approve",
                            f"{pfx}:{r}:manage",
                            f"{pfx}:{r}:*",
                        )
                    ):
                        return
                elif action in ("write", "create", "update"):
                    allowed_write = {
                        f"{pfx}:{r}:write",
                        f"{pfx}:{r}:approve",
                        f"{pfx}:{r}:manage",
                        f"{pfx}:{r}:*",
                    }
                    if action in ("create", "update"):
                        allowed_write.add(f"{pfx}:{r}:{action}")
                    if any(p in user_plugin_perms for p in allowed_write):
                        return
                elif action == "delete":
                    if any(
                        p in user_plugin_perms
                        for p in (
                            f"{pfx}:{r}:delete",
                            f"{pfx}:{r}:write",
                            f"{pfx}:{r}:manage",
                            f"{pfx}:{r}:*",
                        )
                    ):
                        return

        raise InsufficientPermissionsError(
            f"Cần quyền '{prefix}:{full_resource}:{action}' "
            f"để thao tác trên bảng '{table}'."
        )

    async def _require_prefix_perm(self, ctx: TenantContext, plugin_code: str) -> None:
        if has_admin_role(ctx.roles):
            return
        prefix = plugin_code.split("-")[0] + ":"
        perms = await self.role_repo.get_user_permissions(
            ctx.user_id, tenant_id=ctx.tenant_id
        )
        if has_wildcard_permission(perms):
            return
        if not filter_plugin_permissions(perms, plugin_code):
            raise InsufficientPermissionsError(
                f"Cần quyền nhóm '{prefix}*' để truy cập dữ liệu plugin."
            )

    async def _columns(self, schema: str, table: str) -> dict[str, str]:
        """Map cột → data_type (dùng để coerce kiểu cho asyncpg)."""
        res = await self.session.execute(
            text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = :s AND table_name = :t"
            ),
            {"s": schema, "t": table},
        )
        cols = {r[0]: r[1] for r in res.all()}
        if not cols:
            # Manifest cho phép nhưng bảng chưa tồn tại trong schema tenant
            # (install chưa chạy xong hoặc seed thiếu CREATE TABLE).
            raise PluginNotFoundError(
                f"Bảng '{table}' chưa tồn tại — plugin có thể chưa cài xong."
            )
        return cols

    @staticmethod
    def _coerce(col_type: str, col: str, value: Any) -> Any:
        """Ép kiểu Python cho asyncpg. Sai định dạng → 400 rõ ràng thay vì 500."""
        if value is None:
            return None
        if (
            isinstance(value, str)
            and not value.strip()
            and col_type
            in (
                "uuid",
                "date",
                "timestamp with time zone",
                "timestamp without time zone",
                "numeric",
                "decimal",
                "real",
                "double precision",
                "integer",
                "bigint",
                "smallint",
            )
        ):
            return None

        if col_type == "boolean":
            if isinstance(value, bool):
                return value
            if isinstance(value, str):
                lowered = value.strip().lower()
                if lowered in ("true", "1", "yes"):
                    return True
                if lowered in ("false", "0", "no"):
                    return False
            raise DSLInvalidParametersError(
                f"Giá trị cột '{col}' không đúng định dạng ({col_type})."
            )

        if col_type in (
            "integer",
            "bigint",
            "smallint",
            "numeric",
            "decimal",
            "real",
            "double precision",
        ):
            if isinstance(value, bool):
                raise DSLInvalidParametersError(
                    f"Giá trị cột '{col}' không đúng định dạng ({col_type}): "
                    "không chấp nhận boolean."
                )

        try:
            if col_type == "date" and isinstance(value, str):
                return date.fromisoformat(value.strip()[:10])
            if col_type in (
                "timestamp with time zone",
                "timestamp without time zone",
            ):
                if isinstance(value, str):
                    return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
                return value
            if col_type == "uuid" and isinstance(value, str):
                return uuid.UUID(value.strip())
            if col_type in ("numeric", "decimal"):
                if isinstance(value, Decimal):
                    return value
                if isinstance(value, int | float):
                    return Decimal(str(value))
                if isinstance(value, str):
                    return Decimal(value.strip())
                raise DSLInvalidParametersError(
                    f"Giá trị cột '{col}' không đúng định dạng ({col_type})."
                )
            if col_type in ("real", "double precision"):
                if isinstance(value, int | float):
                    return float(value)
                if isinstance(value, str):
                    return float(value.strip())
                raise DSLInvalidParametersError(
                    f"Giá trị cột '{col}' không đúng định dạng ({col_type})."
                )
            if col_type in ("integer", "bigint", "smallint"):
                if isinstance(value, int):
                    return value
                if isinstance(value, float):
                    if value.is_integer():
                        return int(value)
                    raise DSLInvalidParametersError(
                        f"Giá trị cột '{col}' không đúng định dạng ({col_type})."
                    )
                if isinstance(value, str):
                    return int(value.strip())
                raise DSLInvalidParametersError(
                    f"Giá trị cột '{col}' không đúng định dạng ({col_type})."
                )
            if col_type in ("json", "jsonb"):
                if isinstance(value, dict | list):
                    return json.dumps(value, ensure_ascii=False)
                if isinstance(value, str):
                    try:
                        json.loads(value)
                        return value
                    except Exception:
                        return json.dumps(value, ensure_ascii=False)
        except (ValueError, InvalidOperation) as exc:
            raise DSLInvalidParametersError(
                f"Giá trị cột '{col}' không đúng định dạng ({col_type})."
            ) from exc
        return value

    def _coerce_params(
        self, col_types: dict[str, str], data: dict[str, Any]
    ) -> dict[str, Any]:
        return {
            c: self._coerce(col_types[c], c, data[c]) for c in data if c in col_types
        }

    @staticmethod
    def _schema(ctx: TenantContext) -> str:
        schema = f"tenant_{ctx.tenant_id}".replace("-", "_")
        if not _SCHEMA_PATTERN.match(schema):
            raise DSLInvalidParametersError("Tenant schema không hợp lệ.")
        return schema

    @staticmethod
    def _qt(schema: str, table: str) -> str:
        """Qualified table — cả 2 đều đã qua allowlist/regex nên an toàn."""
        return f'"{schema}"."{table}"'

    # ─── Public API ───────────────────────────────────────────

    async def list_records(
        self,
        ctx: TenantContext,
        plugin_code: str,
        table: str,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        await self._resolve_table(plugin_code, table)
        await self._require_active(ctx, plugin_code)
        await self._require_table_permission(ctx, plugin_code, table, "read")
        limit = max(1, min(limit, _MAX_LIMIT))
        offset = max(0, offset)
        schema = self._schema(ctx)
        qt = self._qt(schema, table)
        cols = await self._columns(schema, table)  # validate bảng tồn tại
        order = "ORDER BY created_at DESC " if "created_at" in cols else ""
        total_res = await self.session.execute(
            text(f"SELECT COUNT(*) FROM {qt}"),
        )
        total = total_res.scalar() or 0
        rows_res = await self.session.execute(
            text(f"SELECT * FROM {qt} {order}LIMIT :lim OFFSET :off"),
            {"lim": limit, "off": offset},
        )
        rows = [_jsonable(dict(r)) for r in rows_res.mappings().all()]
        return {"rows": rows, "total": total}

    async def create_record(
        self,
        ctx: TenantContext,
        plugin_code: str,
        table: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        await self._resolve_table(plugin_code, table)
        await self._require_active(ctx, plugin_code)
        await self._require_table_permission(ctx, plugin_code, table, "write")
        if not isinstance(data, dict) or not data:
            raise DSLInvalidParametersError("Body phải là JSON object không rỗng.")
        col_types = await self._columns(self._schema(ctx), table)
        # Cột do server sở hữu (id, tenant_id, audit) KHÔNG nhận từ client (#697).
        body = {c: v for c, v in data.items() if c not in SERVER_OWNED_COLUMNS}
        params = self._coerce_params(col_types, body)
        # Một số plugin đời đầu (VD hr-module) vẫn giữ cột tenant_id NOT NULL —
        # luôn lấy tenant_id từ context (JWT), ghi đè mọi giá trị client gửi.
        if "tenant_id" in col_types:
            params["tenant_id"] = self._coerce(
                col_types["tenant_id"], "tenant_id", str(ctx.tenant_id)
            )
        if not params:
            raise DSLInvalidParametersError("Không có cột nào hợp lệ để ghi.")
        col_sql = ", ".join(params)
        val_sql = ", ".join(f":{c}" for c in params)
        qt = self._qt(self._schema(ctx), table)
        res = await self.session.execute(
            text(f"INSERT INTO {qt} ({col_sql}) VALUES ({val_sql}) RETURNING *"),
            params,
        )
        row = res.mappings().first()
        return _jsonable(dict(row)) if row else {}

    async def _evaluate_open_children(
        self,
        ctx: TenantContext,
        *,
        record_uuid: Any,
        child_guards: list[Any],
        allowed_tables: set[str],
    ) -> list[dict[str, Any]]:
        """Đếm số bản ghi con chưa ở trạng thái đóng cho từng child guard."""
        results: list[dict[str, Any]] = []
        schema = self._schema(ctx)
        for cg in child_guards:
            if (
                cg.table not in allowed_tables
                or not _TABLE_PATTERN.match(cg.table)
                or not _TABLE_PATTERN.match(cg.foreign_key)
                or not _TABLE_PATTERN.match(cg.status_field)
                or not cg.closed_states
            ):
                raise DSLInvalidParametersError(
                    f"Cấu hình no_open_children không hợp lệ cho bảng '{cg.table}'."
                )
            closed_params = {f"cs_{i}": st for i, st in enumerate(cg.closed_states)}
            placeholders = ", ".join(f":cs_{i}" for i in range(len(cg.closed_states)))
            child_qt = self._qt(schema, cg.table)
            open_res = await self.session.execute(
                text(
                    f"SELECT COUNT(*) FROM {child_qt} "
                    f'WHERE "{cg.foreign_key}" = :rid '
                    f'AND ("{cg.status_field}" IS NULL '
                    f'OR "{cg.status_field}" NOT IN ({placeholders}))'
                ),
                {"rid": record_uuid, **closed_params},
            )
            open_count = int(open_res.scalar() or 0)
            results.append(
                {
                    "table": cg.table,
                    "foreign_key": cg.foreign_key,
                    "status_field": cg.status_field,
                    "closed_states": list(cg.closed_states),
                    "open_count": open_count,
                }
            )
        return results

    async def preview_transition_guard(
        self,
        ctx: TenantContext,
        plugin_code: str,
        table: str,
        record_id: str,
        target_state: str,
    ) -> dict[str, Any]:
        """Xem trước điều kiện Poka-Yoke cho 1 bản ghi trước khi chuyển trạng thái."""
        from app.core.use_cases.poka_yoke import (
            _find_process_entity,
            _is_missing_or_empty,
            _match_transition,
        )

        await self._resolve_table(plugin_code, table)
        await self._require_active(ctx, plugin_code)
        await self._require_table_permission(ctx, plugin_code, table, "read")
        try:
            uuid.UUID(str(record_id))
        except ValueError as exc:
            raise DSLInvalidParametersError("record id phải là UUID.") from exc

        schema = self._schema(ctx)
        await self._columns(schema, table)
        qt = self._qt(schema, table)
        rid_param = self._coerce("uuid", "id", record_id)
        existing_res = await self.session.execute(
            text(f"SELECT * FROM {qt} WHERE id = :rid"),
            {"rid": rid_param},
        )
        existing_row = existing_res.mappings().first()
        if existing_row is None:
            raise PluginNotFoundError(
                f"Bản ghi '{record_id}' không tồn tại trong '{table}'."
            )
        record_dict = dict(existing_row)

        manifest = self.manifest_parser.parse(plugin_code)
        entity = _find_process_entity(manifest, table=table)
        if entity is None:
            return {
                "plugin": plugin_code,
                "table": table,
                "record_id": str(record_id),
                "has_process": False,
                "current_state": record_dict.get("status"),
                "target_state": target_state,
                "valid_target_states": [],
                "transition_allowed": True,
                "role_allowed": True,
                "allowed_roles": [],
                "required_fields": [],
                "missing_fields": [],
                "open_children": [],
                "can_transition": True,
                "error_message": None,
            }

        status_field = entity.status_field or "status"
        current_state = str(
            record_dict.get(status_field) or entity.initial_state or ""
        ).strip()
        target_clean = str(target_state or "").strip()

        valid_targets = list(
            dict.fromkeys(
                tr.to_state
                for tr in entity.transitions
                if tr.from_state in (current_state, "*")
            )
        )

        matched = _match_transition(
            entity,
            current_state=current_state,
            target_state=target_clean,
        )
        if target_clean == current_state:
            return {
                "plugin": plugin_code,
                "table": table,
                "record_id": str(record_id),
                "has_process": True,
                "status_field": status_field,
                "current_state": current_state,
                "target_state": target_clean,
                "valid_target_states": valid_targets,
                "transition_allowed": True,
                "role_allowed": True,
                "allowed_roles": [],
                "required_fields": [],
                "missing_fields": [],
                "open_children": [],
                "can_transition": True,
                "error_message": None,
            }

        if matched is None:
            return {
                "plugin": plugin_code,
                "table": table,
                "record_id": str(record_id),
                "has_process": True,
                "status_field": status_field,
                "current_state": current_state,
                "target_state": target_clean,
                "valid_target_states": valid_targets,
                "transition_allowed": False,
                "role_allowed": False,
                "allowed_roles": [],
                "required_fields": [],
                "missing_fields": [],
                "open_children": [],
                "can_transition": False,
                "error_message": (
                    f"Không cho phép chuyển trạng thái từ '{current_state or 'UNKNOWN'}' "
                    f"sang '{target_clean}' cho '{table}'."
                ),
            }

        guard = matched.guard
        allowed_roles = list(guard.allowed_roles) if guard else []
        role_allowed = True
        if allowed_roles and not has_admin_role(ctx.roles):
            role_allowed = bool(set(ctx.roles or []) & set(allowed_roles))

        req_fields: list[str] = list(matched.required_fields or [])
        if guard:
            for f_name in [*guard.required_fields, *guard.non_empty_fields]:
                if f_name not in req_fields:
                    req_fields.append(f_name)

        missing_fields = [
            f for f in req_fields if _is_missing_or_empty(record_dict.get(f))
        ]
        open_children: list[dict[str, Any]] = []
        if guard and guard.no_open_children:
            allowed_tables = set(
                manifest.database.tables if manifest and manifest.database else []
            )
            open_children = await self._evaluate_open_children(
                ctx,
                record_uuid=rid_param,
                child_guards=guard.no_open_children,
                allowed_tables=allowed_tables,
            )

        can_transition = (
            role_allowed
            and not missing_fields
            and all(item["open_count"] == 0 for item in open_children)
        )
        return {
            "plugin": plugin_code,
            "table": table,
            "record_id": str(record_id),
            "has_process": True,
            "status_field": status_field,
            "current_state": current_state,
            "target_state": target_clean,
            "valid_target_states": valid_targets,
            "transition_allowed": True,
            "role_allowed": role_allowed,
            "allowed_roles": allowed_roles,
            "required_fields": req_fields,
            "missing_fields": missing_fields,
            "open_children": open_children,
            "can_transition": can_transition,
            "error_message": (
                (guard.error_message if guard else None) if not can_transition else None
            ),
        }

    async def update_record(
        self,
        ctx: TenantContext,
        plugin_code: str,
        table: str,
        record_id: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        await self._resolve_table(plugin_code, table)
        await self._require_active(ctx, plugin_code)
        await self._require_table_permission(ctx, plugin_code, table, "write")
        try:
            uuid.UUID(str(record_id))
        except ValueError as exc:
            raise DSLInvalidParametersError("record id phải là UUID.") from exc
        if not isinstance(data, dict) or not data:
            raise DSLInvalidParametersError("Body phải là JSON object không rỗng.")
        col_types = await self._columns(self._schema(ctx), table)
        body = {c: v for c, v in data.items() if c not in SERVER_OWNED_COLUMNS}
        coerced = self._coerce_params(col_types, body)
        allowed = list(coerced)
        if not allowed:
            raise DSLInvalidParametersError("Không có cột nào hợp lệ để cập nhật.")
        qt = self._qt(self._schema(ctx), table)
        rid_param = self._coerce("uuid", "id", record_id)

        # Poka-Yoke guard (#902): kiểm tra chuyển trạng thái và trường bắt buộc
        from app.core.use_cases.poka_yoke import enforce_transition_guard

        try:
            manifest = self.manifest_parser.parse(plugin_code)
        except Exception:
            manifest = None

        process_cfg = getattr(manifest, "process", None) if manifest else None
        if process_cfg is not None:
            proc_ent = next(
                (e for e in (process_cfg.entities or []) if e.table == table),
                None,
            )
            if proc_ent is not None and (proc_ent.status_field or "status") in coerced:
                existing_res = await self.session.execute(
                    text(f"SELECT * FROM {qt} WHERE id = :rid"),
                    {"rid": rid_param},
                )
                existing_row = existing_res.mappings().first()
                if existing_row is None:
                    raise PluginNotFoundError(
                        f"Bản ghi '{record_id}' không tồn tại trong '{table}'."
                    )
                matched_transition = enforce_transition_guard(
                    manifest,
                    table=table,
                    current_record=dict(existing_row),
                    update_payload={**body, **coerced},
                    user_roles=ctx.roles,
                )
                if (
                    matched_transition is not None
                    and matched_transition.guard is not None
                    and matched_transition.guard.no_open_children
                ):
                    allowed_tables = set(
                        manifest.database.tables
                        if manifest and manifest.database
                        else []
                    )
                    target_status_val = coerced.get(proc_ent.status_field or "status")
                    child_results = await self._evaluate_open_children(
                        ctx,
                        record_uuid=rid_param,
                        child_guards=matched_transition.guard.no_open_children,
                        allowed_tables=allowed_tables,
                    )
                    for child in child_results:
                        if child["open_count"] > 0:
                            base_msg = (
                                matched_transition.guard.error_message
                                or f"Không thể chuyển '{table}' sang trạng thái '{target_status_val}'"
                            )
                            raise DSLInvalidParametersError(
                                f"{base_msg} (Còn {child['open_count']} bản ghi chưa hoàn tất "
                                f"trong '{child['table']}' ngoài trạng thái "
                                f"{', '.join(child['closed_states'])})."
                            )

        set_sql = ", ".join(f"{c} = :{c}" for c in allowed)
        params: dict[str, Any] = {c: coerced[c] for c in allowed}
        params["rid"] = rid_param
        res = await self.session.execute(
            text(f"UPDATE {qt} SET {set_sql} WHERE id = :rid RETURNING *"),
            params,
        )
        row = res.mappings().first()
        if row is None:
            raise PluginNotFoundError(
                f"Bản ghi '{record_id}' không tồn tại trong '{table}'."
            )
        return _jsonable(dict(row))

    async def delete_record(
        self,
        ctx: TenantContext,
        plugin_code: str,
        table: str,
        record_id: str,
    ) -> None:
        await self._resolve_table(plugin_code, table)
        await self._require_active(ctx, plugin_code)
        await self._require_table_permission(ctx, plugin_code, table, "delete")
        try:
            uuid.UUID(str(record_id))
        except ValueError as exc:
            raise DSLInvalidParametersError("record id phải là UUID.") from exc
        await self._columns(self._schema(ctx), table)  # probe bảng tồn tại
        try:
            rid = uuid.UUID(str(record_id))
        except ValueError as exc:
            raise DSLInvalidParametersError("record id phải là UUID.") from exc
        params: dict[str, Any] = {"rid": rid}
        qt = self._qt(self._schema(ctx), table)
        res = await self.session.execute(
            text(f"DELETE FROM {qt} WHERE id = :rid"),
            params,
        )
        if (res.rowcount or 0) == 0:
            raise PluginNotFoundError(
                f"Bản ghi '{record_id}' không tồn tại trong '{table}'."
            )
