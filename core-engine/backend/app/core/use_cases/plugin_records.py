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
import os
import re
import uuid
from contextlib import nullcontext
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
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

_UUID_ACTOR_FIELDS = frozenset(
    {
        "approved_by",
        "assignee_id",
        "owner_id",
        "organizer_id",
        "manager_id",
        "requester_id",
    }
)

_CROSS_INVARIANT_KEYS = frozenset(
    {
        "start_date",
        "end_date",
        "from_date",
        "to_date",
        "issue_date",
        "due_date",
        "borrow_date",
        "check_in_date",
        "check_out_date",
        "departure_date",
        "return_date",
        "effective_date",
        "expiry_date",
        "start_time",
        "end_time",
        "room_id",
        "attendees",
        "participant_count",
        "category",
        "amount",
        "allocated_amount",
        "spent_amount",
        "requested_qty",
        "borrow_qty",
        "order_qty",
        "issue_qty",
        "copies_requested",
        "seats_requested",
        "quantity",
        "qty",
        "from_location",
        "to_location",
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

    async def _resolve_uuid_actor_fields(
        self,
        ctx: TenantContext,
        col_types: dict[str, str],
        body: dict[str, Any],
    ) -> dict[str, Any]:
        """Chuyển tên/email/mã nhân sự sang UUID cho các cột actor kiểu uuid (#1003)."""
        resolved = dict(body)
        candidates: list[tuple[str, str]] = []
        for field in _UUID_ACTOR_FIELDS:
            if col_types.get(field) != "uuid":
                continue
            raw = resolved.get(field)
            if raw is None or isinstance(raw, uuid.UUID):
                continue
            raw_str = str(raw).strip()
            if not raw_str:
                continue
            try:
                uuid.UUID(raw_str)
            except ValueError:
                candidates.append((field, raw_str))

        if not candidates:
            return resolved

        schema = self._schema(ctx)
        user_email = str(getattr(ctx, "email", "") or "").strip().lower()
        use_savepoint = isinstance(self.session, AsyncSession)
        for field, query_val in candidates:
            mapped_uuid: str | None = None
            qt_emp = self._qt(schema, "hr_employees")
            for sql_expr in (
                f"SELECT COALESCE(user_id, id) AS actor_uuid FROM {qt_emp} "
                f"WHERE LOWER(email) = LOWER(:q) OR LOWER(full_name) = LOWER(:q) "
                f"OR LOWER(employee_code) = LOWER(:q) LIMIT 1",
                f"SELECT id AS actor_uuid FROM {qt_emp} "
                f"WHERE LOWER(email) = LOWER(:q) OR LOWER(full_name) = LOWER(:q) "
                f"OR LOWER(employee_code) = LOWER(:q) LIMIT 1",
            ):
                try:
                    sp = self.session.begin_nested() if use_savepoint else nullcontext()
                    async with sp:
                        res = await self.session.execute(
                            text(sql_expr),  # nosec B608
                            {"q": query_val},
                        )
                        row = res.first()
                        if row and row[0] is not None:
                            mapped_uuid = str(row[0])
                            break
                except Exception:
                    continue

            if not mapped_uuid and (
                field == "approved_by"
                or (user_email and query_val.lower() == user_email)
            ):
                if getattr(ctx, "user_id", None) is not None:
                    mapped_uuid = str(ctx.user_id)

            if mapped_uuid:
                resolved[field] = mapped_uuid

        return resolved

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
        body = await self._resolve_uuid_actor_fields(ctx, col_types, body)
        params = self._coerce_params(col_types, body)
        # Một số plugin đời đầu (VD hr-module) vẫn giữ cột tenant_id NOT NULL —
        # luôn lấy tenant_id từ context (JWT), ghi đè mọi giá trị client gửi.
        if "tenant_id" in col_types:
            params["tenant_id"] = self._coerce(
                col_types["tenant_id"], "tenant_id", str(ctx.tenant_id)
            )
        if not params:
            raise DSLInvalidParametersError("Không có cột nào hợp lệ để ghi.")
        self._validate_studio_required_fields(plugin_code, table, params)
        await self._validate_universal_record_invariants(
            ctx, plugin_code, table, params, is_create=True
        )
        if plugin_code == "hr-module" and table == "hr_leave_requests":
            await self._validate_hr_leave_balance(
                ctx,
                employee_id=params.get("employee_id"),
                duration_days=params.get("duration_days"),
                start_date=params.get("start_date"),
                end_date=params.get("end_date"),
                status_val=params.get("status"),
            )
        col_sql = ", ".join(params)
        val_sql = ", ".join(f":{c}" for c in params)
        qt = self._qt(self._schema(ctx), table)
        res = await self.session.execute(
            text(f"INSERT INTO {qt} ({col_sql}) VALUES ({val_sql}) RETURNING *"),
            params,
        )
        row = res.mappings().first()
        return _jsonable(dict(row)) if row else {}

    def _load_ui_schema_dict(self, plugin_code: str) -> dict[str, Any] | None:
        if self.manifest_parser is None or not hasattr(
            self.manifest_parser, "resolve_plugin_dir"
        ):
            return None
        try:
            pdir = self.manifest_parser.resolve_plugin_dir(plugin_code)
        except Exception:
            return None
        if not isinstance(pdir, str | os.PathLike):
            return None
        ui_file = Path(pdir) / "ui_schema.json"
        if not ui_file.is_file():
            return None
        try:
            data = json.loads(ui_file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def _validate_studio_required_fields(
        self, plugin_code: str, table: str, params: dict[str, Any]
    ) -> None:
        """Kiểm tra trường `required: true` trong `ui_schema.json` khi tạo bản ghi mới."""
        ui_schema = self._load_ui_schema_dict(plugin_code)
        if not ui_schema:
            return
        tab = next(
            (
                t
                for t in (ui_schema.get("tabs") or [])
                if isinstance(t, dict) and t.get("table") == table
            ),
            None,
        )
        if tab is None:
            return
        status_field = str(tab.get("status_field") or "status")
        missing: list[str] = []
        for col in tab.get("columns") or []:
            if not isinstance(col, dict) or not col.get("required"):
                continue
            key = str(col.get("key") or "").strip()
            if not key or key == status_field or key in SERVER_OWNED_COLUMNS:
                continue
            val = params.get(key)
            if val is None or (isinstance(val, str) and not val.strip()):
                missing.append(str(col.get("label") or key))
        if missing:
            raise DSLInvalidParametersError(
                f"Thiếu thông tin bắt buộc khi tạo bản ghi trong '{table}': "
                f"{', '.join(missing)}."
            )

    async def _validate_universal_record_invariants(
        self,
        ctx: TenantContext,
        plugin_code: str,
        table: str,
        payload: dict[str, Any],
        *,
        existing_row: dict[str, Any] | None = None,
        is_create: bool = False,
    ) -> None:
        """Rào chắn Poka-Yoke phổ quát cho mọi plugin (số âm, %, ngày tháng, sức chứa/tồn kho)."""
        if str(payload.get("status") or "").strip().upper() in {
            "REJECTED",
            "CANCELLED",
        }:
            return

        strictly_pos = {
            "duration_days",
            "days",
            "hours",
            "worked_hours",
            "attendees",
            "participant_count",
            "passengers",
            "requested_qty",
            "borrow_qty",
            "order_qty",
            "issue_qty",
            "copies_requested",
            "seats_requested",
        }
        non_neg = {
            "amount",
            "total_amount",
            "estimated_amount",
            "estimated_cost",
            "cost",
            "total_cost",
            "price",
            "unit_price",
            "purchase_price",
            "budget",
            "allocated_amount",
            "spent_amount",
            "value",
            "estimated_value",
            "salary",
            "base_salary",
            "allowance",
            "stock",
            "stock_qty",
            "available_qty",
            "copies",
            "capacity",
            "max_capacity",
            "seats",
            "available_seats",
            "annual_leave_balance",
            "book_value_remaining",
            "quantity",
            "qty",
            "score",
        }

        for k, raw in payload.items():
            if raw is None or isinstance(raw, bool):
                continue
            if k.endswith(("_pct", "_percent")) or k in {
                "progress",
                "completion_rate",
                "discount_percent",
            }:
                try:
                    num = float(raw)
                except (TypeError, ValueError):
                    continue
                if num < 0 or num > 100:
                    raise DSLInvalidParametersError(
                        f"Giá trị phần trăm '{k}' ({raw}) phải nằm trong khoảng 0 đến 100."
                    )
            elif k in strictly_pos:
                try:
                    num = float(raw)
                except (TypeError, ValueError):
                    continue
                if num <= 0:
                    raise DSLInvalidParametersError(
                        f"Trường '{k}' ({raw}) phải lớn hơn 0."
                    )
            elif k in non_neg:
                try:
                    num = float(raw)
                except (TypeError, ValueError):
                    continue
                if num < 0:
                    raise DSLInvalidParametersError(
                        f"Trường '{k}' ({raw}) không được nhỏ hơn 0."
                    )

        merged = {**(existing_row or {}), **payload}
        for s_key, e_key in (
            ("start_date", "end_date"),
            ("from_date", "to_date"),
            ("issue_date", "due_date"),
            ("borrow_date", "due_date"),
            ("check_in_date", "check_out_date"),
        ):
            if s_key not in payload and e_key not in payload:
                continue
            s_raw = merged.get(s_key)
            e_raw = merged.get(e_key)
            if s_raw is None or e_raw is None:
                continue
            try:
                s_d = (
                    s_raw
                    if isinstance(s_raw, date) and not isinstance(s_raw, datetime)
                    else date.fromisoformat(str(s_raw)[:10])
                )
                e_d = (
                    e_raw
                    if isinstance(e_raw, date) and not isinstance(e_raw, datetime)
                    else date.fromisoformat(str(e_raw)[:10])
                )
            except (TypeError, ValueError):
                continue
            if e_d < s_d:
                raise DSLInvalidParametersError(
                    f"Ngày kết thúc '{e_key}' ({e_d}) không được nhỏ hơn ngày bắt đầu '{s_key}' ({s_d})."
                )

        if (
            "start_time" in merged
            and "end_time" in merged
            and ("start_time" in payload or "end_time" in payload)
        ):
            st_r = merged.get("start_time")
            et_r = merged.get("end_time")
            if isinstance(st_r, datetime) and isinstance(et_r, datetime):
                st_cmp = (
                    st_r.replace(tzinfo=UTC)
                    if st_r.tzinfo is None
                    else st_r.astimezone(UTC)
                )
                et_cmp = (
                    et_r.replace(tzinfo=UTC)
                    if et_r.tzinfo is None
                    else et_r.astimezone(UTC)
                )
                if et_cmp <= st_cmp:
                    raise DSLInvalidParametersError(
                        "Thời gian kết thúc (end_time) phải lớn hơn thời gian bắt đầu (start_time)."
                    )

        schema = self._schema(ctx)

        # Kiểm tra chéo bảng cho Meeting
        if plugin_code == "meeting-module" and table == "meeting_bookings":
            att_raw = merged.get("attendees") or merged.get("participant_count")
            room_id = merged.get("room_id")
            if room_id is not None and att_raw is not None:
                try:
                    att_num = float(att_raw)
                    qt_room = self._qt(schema, "meeting_rooms")
                    r_res = await self.session.execute(
                        text(
                            f"SELECT name, capacity FROM {qt_room} "  # nosec B608
                            f"WHERE id = :rid LIMIT 1"
                        ),
                        {"rid": room_id},
                    )
                    r_row = r_res.mappings().first()
                    if (
                        r_row
                        and isinstance(r_row.get("capacity"), int | float | Decimal)
                        and not isinstance(r_row.get("capacity"), bool)
                    ):
                        cap_val = float(r_row["capacity"])
                        if att_num > cap_val:
                            raise DSLInvalidParametersError(
                                f"Số người tham gia ({att_num:g}) vượt quá sức chứa của phòng "
                                f"'{r_row.get('name') or room_id}' ({cap_val:g} chỗ)."
                            )
                except DSLInvalidParametersError:
                    raise
                except Exception:
                    pass

        # Kiểm tra chéo bảng ngân sách cho Finance
        if plugin_code == "finance-module" and table == "finance_expense_requests":
            amt_raw = merged.get("amount")
            cat_raw = merged.get("category")
            if amt_raw is not None and cat_raw:
                try:
                    amt_num = float(amt_raw)
                    qt_bud = self._qt(schema, "finance_budgets")
                    b_res = await self.session.execute(
                        text(
                            f"SELECT category, allocated_amount, spent_amount "  # nosec B608
                            f"FROM {qt_bud} WHERE LOWER(category) = LOWER(:cat) LIMIT 1"
                        ),
                        {"cat": str(cat_raw).strip()},
                    )
                    b_row = b_res.mappings().first()
                    if b_row:
                        alloc = b_row.get("allocated_amount")
                        spent = b_row.get("spent_amount") or 0
                        if (
                            isinstance(alloc, int | float | Decimal)
                            and not isinstance(alloc, bool)
                            and isinstance(spent, int | float | Decimal)
                            and not isinstance(spent, bool)
                        ):
                            rem = max(0.0, float(alloc) - float(spent))
                            if amt_num > rem:
                                raise DSLInvalidParametersError(
                                    f"Khoản chi ({amt_num:g}) vượt quá ngân sách còn lại của "
                                    f"danh mục '{b_row['category']}' ({rem:g})."
                                )
                except DSLInvalidParametersError:
                    raise
                except Exception:
                    pass

        # Kiểm tra chéo tab cho Studio Plugin (VD: phiếu mượn/đặt hàng/đăng ký không vượt quá tồn kho/sức chứa tab danh mục)
        if not is_create and not (
            {
                "quantity",
                "qty",
                "requested_qty",
                "borrow_qty",
                "order_qty",
                "copies_requested",
                "attendees",
                "seats_requested",
                "enrolled_count",
            }
            & set(payload)
        ):
            return

        ui_schema = self._load_ui_schema_dict(plugin_code)
        if not ui_schema:
            return
        tabs = [t for t in (ui_schema.get("tabs") or []) if isinstance(t, dict)]
        if len(tabs) < 2:
            return
        primary_tbl = str(tabs[0].get("table") or "")
        if table == primary_tbl:
            return

        req_val: float | None = None
        for r_key in (
            "requested_qty",
            "borrow_qty",
            "order_qty",
            "issue_qty",
            "copies_requested",
            "seats_requested",
            "enrolled_count",
            "attendees",
            "participant_count",
            "quantity",
            "qty",
        ):
            raw_r = merged.get(r_key)
            if isinstance(raw_r, int | float | Decimal) and not isinstance(raw_r, bool):
                req_val = float(raw_r)
                break
        if req_val is None:
            return

        id_candidates = [
            "book_title",
            "item_name",
            "course_name",
            "room_name",
            "vehicle_name",
            "product_name",
            "name",
            "title",
            "code",
            "isbn",
            "sku",
        ]
        hint_val = next(
            (str(merged[k]).strip() for k in id_candidates if merged.get(k)),
            None,
        )
        if not hint_val:
            return

        cap_col_names = (
            "available_qty",
            "stock_qty",
            "stock",
            "remaining_qty",
            "available_copies",
            "copies",
            "max_quantity",
            "capacity",
            "max_capacity",
            "seats",
            "available_seats",
        )
        for sib_tab in tabs:
            sib_tbl = str(sib_tab.get("table") or "").strip()
            if not sib_tbl or sib_tbl == table or not _TABLE_PATTERN.match(sib_tbl):
                continue
            sib_cols = [
                str(c.get("key") or "")
                for c in (sib_tab.get("columns") or [])
                if isinstance(c, dict) and c.get("key")
            ]
            sib_id_col = next((c for c in id_candidates if c in sib_cols), None)
            sib_cap_col = next((c for c in cap_col_names if c in sib_cols), None)
            if (
                not sib_id_col
                or not sib_cap_col
                or not _TABLE_PATTERN.match(sib_cap_col)
            ):
                continue
            try:
                qt_sib = self._qt(schema, sib_tbl)
                sib_res = await self.session.execute(
                    text(
                        f'SELECT "{sib_id_col}" AS item_label, "{sib_cap_col}" AS cap_val '  # nosec B608
                        f'FROM {qt_sib} WHERE LOWER("{sib_id_col}") = LOWER(:lbl) LIMIT 1'
                    ),
                    {"lbl": hint_val},
                )
                sib_row = sib_res.mappings().first()
            except Exception:
                continue
            if sib_row:
                raw_cap = sib_row.get("cap_val")
                if isinstance(raw_cap, int | float | Decimal) and not isinstance(
                    raw_cap, bool
                ):
                    avail = float(raw_cap)
                    if req_val > avail:
                        raise DSLInvalidParametersError(
                            f"Số lượng yêu cầu ({req_val:g}) vượt quá tồn kho / sức chứa "
                            f"hiện có của '{sib_row.get('item_label') or hint_val}' ({avail:g})."
                        )
                    break

    async def _validate_hr_leave_balance(
        self,
        ctx: TenantContext,
        *,
        employee_id: Any,
        duration_days: Any,
        start_date: Any = None,
        end_date: Any = None,
        status_val: Any = None,
    ) -> None:
        """Kiểm tra số ngày nghỉ phép không vượt quá phép năm còn lại (HR Core UI guard)."""
        if str(status_val or "").strip().upper() in {"REJECTED", "CANCELLED"}:
            return

        days_val: float | None = None
        if duration_days is not None and not isinstance(duration_days, bool):
            try:
                days_val = float(duration_days)
            except (TypeError, ValueError):
                days_val = None
        elif isinstance(start_date, date) and isinstance(end_date, date):
            days_val = float((end_date - start_date).days + 1)

        if days_val is None:
            return
        if days_val <= 0:
            raise DSLInvalidParametersError("Số ngày nghỉ phép phải lớn hơn 0.")
        if employee_id is None:
            return

        schema = self._schema(ctx)
        qt_emp = self._qt(schema, "hr_employees")
        try:
            emp_res = await self.session.execute(
                text(
                    f"SELECT full_name, employee_code, "  # nosec B608
                    f"COALESCE(annual_leave_balance, 0) AS annual_leave_balance "
                    f"FROM {qt_emp} WHERE id = :eid LIMIT 1"
                ),
                {"eid": employee_id},
            )
            emp_row = emp_res.mappings().first()
        except Exception:
            return

        if not emp_row:
            return
        raw_bal = emp_row.get("annual_leave_balance")
        if not isinstance(raw_bal, int | float | Decimal) or isinstance(raw_bal, bool):
            return
        bal_val = float(raw_bal)
        if days_val > bal_val:
            emp_name = str(
                emp_row.get("full_name") or emp_row.get("employee_code") or "Nhân sự"
            )
            raise DSLInvalidParametersError(
                f"Không đủ ngày phép năm: {emp_name} chỉ còn {bal_val:g} ngày phép "
                f"nhưng đơn yêu cầu {days_val:g} ngày."
            )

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
            with_effective_process,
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

        manifest = with_effective_process(
            self.manifest_parser.parse(plugin_code),
            manifest_parser=self.manifest_parser,
            plugin_code=plugin_code,
        )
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
        body = await self._resolve_uuid_actor_fields(ctx, col_types, body)
        coerced = self._coerce_params(col_types, body)
        allowed = list(coerced)
        if not allowed:
            raise DSLInvalidParametersError("Không có cột nào hợp lệ để cập nhật.")
        qt = self._qt(self._schema(ctx), table)
        rid_param = self._coerce("uuid", "id", record_id)

        # Poka-Yoke guard (#902): kiểm tra chuyển trạng thái và trường bắt buộc
        from app.core.use_cases.poka_yoke import (
            enforce_transition_guard,
            with_effective_process,
        )

        try:
            manifest = with_effective_process(
                self.manifest_parser.parse(plugin_code),
                manifest_parser=self.manifest_parser,
                plugin_code=plugin_code,
            )
        except Exception:
            manifest = None

        cached_existing_row: dict[str, Any] | None = None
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
                cached_existing_row = dict(existing_row)
                matched_transition = enforce_transition_guard(
                    manifest,
                    table=table,
                    current_record=cached_existing_row,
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

        if plugin_code == "hr-module" and table == "hr_leave_requests":
            check_fields = {"duration_days", "start_date", "end_date"}
            target_status = str(coerced.get("status") or "").strip().upper()
            if (check_fields & set(coerced)) or target_status == "APPROVED":
                if cached_existing_row is None:
                    existing_res = await self.session.execute(
                        text(f"SELECT * FROM {qt} WHERE id = :rid"),
                        {"rid": rid_param},
                    )
                    row_map = existing_res.mappings().first()
                    if row_map is not None:
                        cached_existing_row = dict(row_map)
                merged_leave = {**(cached_existing_row or {}), **coerced}
                await self._validate_hr_leave_balance(
                    ctx,
                    employee_id=merged_leave.get("employee_id"),
                    duration_days=merged_leave.get("duration_days"),
                    start_date=merged_leave.get("start_date"),
                    end_date=merged_leave.get("end_date"),
                    status_val=merged_leave.get("status"),
                )

        if cached_existing_row is None and (_CROSS_INVARIANT_KEYS & set(coerced)):
            existing_res = await self.session.execute(
                text(f"SELECT * FROM {qt} WHERE id = :rid"),
                {"rid": rid_param},
            )
            row_map = existing_res.mappings().first()
            if row_map is None:
                raise PluginNotFoundError(
                    f"Bản ghi '{record_id}' không tồn tại trong '{table}'."
                )
            cached_existing_row = dict(row_map)

        await self._validate_universal_record_invariants(
            ctx,
            plugin_code,
            table,
            coerced,
            existing_row=cached_existing_row,
            is_create=False,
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
