# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Repository cho bảng append-only data_snapshots."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import DataSnapshotModel


class SQLAlchemyDataSnapshotRepository:
    """Repository chỉ cho phép ghi mới và truy vấn snapshot (append-only)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        tenant_id: uuid.UUID,
        path: str,
        checksum: str,
        export_format: str,
        tables: list[str],
        row_count: int = 0,
        size_bytes: int = 0,
    ) -> DataSnapshotModel:
        model = DataSnapshotModel(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            path=path,
            checksum=checksum,
            format=export_format,
            tables=list(tables),
            row_count=row_count,
            size_bytes=size_bytes,
        )
        self.session.add(model)
        await self.session.flush()
        return model

    async def get_by_id(
        self, tenant_id: uuid.UUID, snapshot_id: uuid.UUID
    ) -> DataSnapshotModel | None:
        stmt = select(DataSnapshotModel).where(
            DataSnapshotModel.id == snapshot_id,
            DataSnapshotModel.tenant_id == tenant_id,
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def list_by_tenant(
        self, tenant_id: uuid.UUID, limit: int = 50
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(limit, 200))
        stmt = (
            select(DataSnapshotModel)
            .where(DataSnapshotModel.tenant_id == tenant_id)
            .order_by(DataSnapshotModel.created_at.desc())
            .limit(safe_limit)
        )
        res = await self.session.execute(stmt)
        rows = res.scalars().all()
        return [
            {
                "id": str(r.id),
                "tenant_id": str(r.tenant_id),
                "path": r.path,
                "checksum": r.checksum,
                "format": r.format,
                "tables": list(r.tables or []),
                "row_count": r.row_count,
                "size_bytes": r.size_bytes,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
