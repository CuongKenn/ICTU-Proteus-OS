# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.repositories.base import AbstractAuditLogRepository


def _to_json_str(value) -> str | None:
    """Chuẩn hoá dict/list/str → chuỗi JSON cho cột JSONB (pattern codebase)."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, default=str)


class SQLAlchemyAuditLogRepository(AbstractAuditLogRepository):
    """Adapter: Implement Audit Log Repository dùng SQLAlchemy (schema mới)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _resolve_audit_user_id(
        self, user_id: uuid.UUID | None
    ) -> uuid.UUID | None:
        if user_id is None or not type(self._session).__module__.startswith(
            "sqlalchemy"
        ):
            return user_id
        try:
            uid_val = (
                user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))
            )
            res = await self._session.execute(
                text(
                    "SELECT id FROM users WHERE id = :uid OR keycloak_id = :uid LIMIT 1"
                ),
                {"uid": uid_val},
            )
            row = res.first()
            return row[0] if row else None
        except Exception:
            return None

    async def insert_log(
        self,
        tenant_id: uuid.UUID | None,
        actor_type: str,
        action: str,
        resource_type: str,
        resource_id: uuid.UUID | None,
        status: str = "success",
        payload: dict | None = None,
        result: dict | None = None,
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
        **kwargs,
    ) -> None:
        # Backward-compat: caller cũ truyền command_id / metadata_json / metadata.
        if resource_id is None and kwargs.get("command_id") is not None:
            resource_id = kwargs.get("command_id")
        if payload is None:
            legacy_meta = kwargs.get("metadata_json", kwargs.get("metadata"))
            if isinstance(legacy_meta, str):
                try:
                    payload = json.loads(legacy_meta)
                except (ValueError, TypeError):
                    payload = {"raw": legacy_meta}
            elif isinstance(legacy_meta, dict):
                payload = legacy_meta
        now = datetime.now(UTC)
        sql_audit = text("""
            INSERT INTO audit_logs (
                tenant_id, user_id, actor_type, action, resource_type,
                resource_id, payload, result, status, ip_address, created_at
            ) VALUES (
                :tenant_id, :user_id, :actor_type, :action, :resource_type,
                :resource_id, CAST(:payload AS JSONB), CAST(:result AS JSONB),
                :status, :ip_address, :now
            )
        """)
        if type(self._session).__module__.startswith("sqlalchemy"):
            async with self._session.begin_nested():
                resolved_uid = await self._resolve_audit_user_id(user_id)
                await self._session.execute(
                    sql_audit,
                    {
                        "tenant_id": tenant_id,
                        "user_id": resolved_uid,
                        "actor_type": actor_type,
                        "action": action,
                        "resource_type": resource_type,
                        "resource_id": resource_id,
                        "payload": _to_json_str(payload),
                        "result": _to_json_str(result),
                        "status": status or "success",
                        "ip_address": ip_address,
                        "now": now,
                    },
                )
        else:
            await self._session.execute(
                sql_audit,
                {
                    "tenant_id": tenant_id,
                    "user_id": user_id,
                    "actor_type": actor_type,
                    "action": action,
                    "resource_type": resource_type,
                    "resource_id": resource_id,
                    "payload": _to_json_str(payload),
                    "result": _to_json_str(result),
                    "status": status or "success",
                    "ip_address": ip_address,
                    "now": now,
                },
            )

    async def query_logs(
        self,
        *,
        tenant_id: uuid.UUID,
        action: str | None = None,
        user_id: uuid.UUID | None = None,
        actor_type: str | None = None,
        resource_type: str | None = None,
        status: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        """Truy vấn audit_logs theo tenant với các bộ lọc kiểm toán."""
        where_clauses = ["tenant_id = :tenant_id"]
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "limit": limit,
            "offset": offset,
        }

        if action and action.strip():
            where_clauses.append("action ILIKE :action_like")
            params["action_like"] = f"%{action.strip()}%"
        if user_id is not None:
            where_clauses.append("user_id = :user_id")
            params["user_id"] = user_id
        if actor_type and actor_type.strip():
            where_clauses.append("actor_type = :actor_type")
            params["actor_type"] = actor_type.strip()
        if resource_type and resource_type.strip():
            where_clauses.append("resource_type ILIKE :resource_type_like")
            params["resource_type_like"] = f"%{resource_type.strip()}%"
        if status and status.strip():
            where_clauses.append("status = :status")
            params["status"] = status.strip()
        if date_from is not None:
            where_clauses.append("created_at >= :date_from")
            params["date_from"] = date_from
        if date_to is not None:
            where_clauses.append("created_at <= :date_to")
            params["date_to"] = date_to

        where_sql = " AND ".join(where_clauses)
        count_sql = text(f"SELECT COUNT(*) FROM audit_logs WHERE {where_sql}")
        total_res = await self._session.execute(count_sql, params)
        total = int(total_res.scalar() or 0)

        rows_sql = text(f"""
            SELECT id, tenant_id, user_id, actor_type, action, resource_type,
                   resource_id, payload, result, status, ip_address, created_at
            FROM audit_logs
            WHERE {where_sql}
            ORDER BY created_at DESC
            LIMIT :limit OFFSET :offset
            """)
        rows_res = await self._session.execute(rows_sql, params)
        items: list[dict[str, Any]] = []
        for row in rows_res.mappings().all():
            created = row.get("created_at")
            items.append(
                {
                    "id": str(row["id"]) if row.get("id") is not None else None,
                    "tenant_id": (
                        str(row["tenant_id"])
                        if row.get("tenant_id") is not None
                        else None
                    ),
                    "user_id": (
                        str(row["user_id"]) if row.get("user_id") is not None else None
                    ),
                    "actor_type": row.get("actor_type"),
                    "action": row.get("action"),
                    "resource_type": row.get("resource_type"),
                    "resource_id": (
                        str(row["resource_id"])
                        if row.get("resource_id") is not None
                        else None
                    ),
                    "payload": row.get("payload"),
                    "result": row.get("result"),
                    "status": row.get("status"),
                    "ip_address": row.get("ip_address"),
                    "created_at": (
                        created.isoformat()
                        if hasattr(created, "isoformat")
                        else (str(created) if created is not None else None)
                    ),
                }
            )
        return items, total
