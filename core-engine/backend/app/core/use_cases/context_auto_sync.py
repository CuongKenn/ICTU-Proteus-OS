# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Tự động đồng bộ Bản sao số (Digital Twin) từ Manifest & dữ liệu Plugin.

Cung cấp:
- ManifestNGSIRegistry: đọc & lập chỉ mục khối `ngsi.entities` từ mọi `manifest.yaml`.
- ensure_plugin_outbox_triggers: tự động gắn trigger `context.fn_generic_outbox_notify`.
- backfill_plugin_entities: đồng bộ dữ liệu thật hiện có từ bảng plugin vào `context.entity_state`.
- reconcile_tenant_digital_twin / reconcile_all_tenants_digital_twin: đối soát & lấp đầy tự động.
"""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.adapters.repositories.base import AbstractPluginRepository
from app.adapters.repositories.outbox_repository import SQLAlchemyOutboxRepository
from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
from app.core.domain.plugin_manifest import ManifestNGSIEntity, PluginManifest
from app.core.domain.ports import AbstractManifestParserPort
from app.infrastructure.database import set_session_tenant

logger = logging.getLogger(__name__)

_IDENT_RE = re.compile(r"^[a-zA-Z0-9_]+$")

# Bảng ánh xạ khóa ngoại (_id) sang NGSI-LD Entity Type chuẩn dùng chung.
FK_ENTITY_TYPE_MAP: dict[str, str] = {
    "room": "Room",
    "organizer": "Employee",
    "employee": "Employee",
    "assignee": "Employee",
    "requester": "Employee",
    "user": "Employee",
    "manager": "Employee",
    "issuer": "Employee",
    "department": "Department",
    "dept": "Department",
    "asset": "Asset",
    "project": "Project",
    "customer": "Customer",
    "vendor": "Supplier",
    "supplier": "Supplier",
    "category": "AssetCategory",
    "building": "Building",
    "facility": "Building",
    "booking": "MeetingBooking",
    "ticket": "Ticket",
}


class ManifestNGSIRegistry:
    """Registry lập chỉ mục đặc tả `ngsi.entities` từ toàn bộ plugin manifests."""

    def __init__(
        self, manifest_parser: AbstractManifestParserPort | None = None
    ) -> None:
        self._parser = manifest_parser or LocalManifestParser()
        self._by_type: dict[str, ManifestNGSIEntity] = {}
        self._by_table_and_type: dict[tuple[str, str], ManifestNGSIEntity] = {}
        self._plugin_by_type: dict[str, str] = {}
        self._loaded = False

    def _load(self) -> None:
        self._by_type.clear()
        self._by_table_and_type.clear()
        self._plugin_by_type.clear()

        iter_fn = getattr(self._parser, "iter_plugin_dirs", None)
        if not callable(iter_fn):
            self._loaded = True
            return

        try:
            plugin_entries = iter_fn()
        except Exception as exc:
            logger.warning("Không thể duyệt danh sách plugin manifests: %s", exc)
            self._loaded = True
            return

        for plugin_path, _is_runtime in plugin_entries:
            try:
                manifest = self._parser.parse(plugin_path.name)
            except Exception as exc:
                logger.warning(
                    "Bỏ qua manifest NGSI không parse được (%s): %s",
                    plugin_path.name,
                    exc,
                )
                continue

            ngsi_obj = getattr(manifest, "ngsi", None)
            entities = (
                getattr(ngsi_obj, "entities", None) if ngsi_obj is not None else None
            )
            if not entities:
                continue

            for ent in entities:
                ent_type = (getattr(ent, "type", "") or "").strip()
                ent_table = (getattr(ent, "table", "") or "").strip()
                if not ent_type:
                    continue
                self._by_type.setdefault(ent_type, ent)
                self._plugin_by_type.setdefault(ent_type, plugin_path.name)
                if ent_table:
                    self._by_table_and_type[(ent_table, ent_type)] = ent

        self._loaded = True

    def reload(self) -> None:
        """Nạp lại toàn bộ đặc tả NGSI từ ổ đĩa."""
        self._loaded = False
        self._load()

    def get_plugin_code(self, entity_type: str) -> str | None:
        """Tìm code_name của plugin sở hữu `entity_type`."""
        if not self._loaded:
            self._load()
        clean_type = (entity_type or "").strip()
        if not clean_type:
            return None
        return self._plugin_by_type.get(clean_type)

    def get_spec(
        self, entity_type: str, table: str | None = None
    ) -> ManifestNGSIEntity | None:
        """Tìm ManifestNGSIEntity theo `entity_type` (ưu tiên khớp kèm `table`)."""
        if not self._loaded:
            self._load()
        clean_type = (entity_type or "").strip()
        if not clean_type:
            return None
        if table:
            hit = self._by_table_and_type.get((table.strip(), clean_type))
            if hit is not None:
                return hit
        return self._by_type.get(clean_type)


_DEFAULT_NGSI_REGISTRY: ManifestNGSIRegistry | None = None


def get_default_ngsi_registry() -> ManifestNGSIRegistry:
    """Trả về singleton ManifestNGSIRegistry dùng chung trong process."""
    global _DEFAULT_NGSI_REGISTRY
    if _DEFAULT_NGSI_REGISTRY is None:
        _DEFAULT_NGSI_REGISTRY = ManifestNGSIRegistry()
    return _DEFAULT_NGSI_REGISTRY


async def _context_entity_state_ready(session: AsyncSession) -> bool:
    """Kiểm tra bảng context.entity_state đã tồn tại thật trong PostgreSQL chưa."""
    try:
        await session.execute(text("SAVEPOINT sp_chk_entity_state"))
        res = await session.execute(
            text("SELECT to_regclass('context.entity_state')::text")
        )
        reg = res.scalar()
        await session.execute(text("RELEASE SAVEPOINT sp_chk_entity_state"))
        return isinstance(reg, str) and bool(reg.strip())
    except Exception:
        try:
            await session.execute(text("ROLLBACK TO SAVEPOINT sp_chk_entity_state"))
        except Exception:
            pass
        return False


async def ensure_plugin_outbox_triggers(
    session: AsyncSession,
    tenant_id: uuid.UUID | str,
    manifest: PluginManifest,
) -> int:
    """Đảm bảo các bảng trong `manifest.ngsi.entities` đều có trigger Outbox NGSI-LD."""
    ngsi_obj = getattr(manifest, "ngsi", None)
    ngsi_entities = (
        list(getattr(ngsi_obj, "entities", None) or []) if ngsi_obj is not None else []
    )
    if not ngsi_entities:
        return 0

    schema_name = f"tenant_{tenant_id}".replace("-", "_")
    if not _IDENT_RE.match(schema_name):
        raise ValueError(f"Invalid tenant schema identifier: {schema_name}")

    ensured = 0
    for ent in ngsi_entities:
        ent_table = (getattr(ent, "table", "") or "").strip()
        ent_type = (getattr(ent, "type", "") or "").strip()
        if not (_IDENT_RE.match(ent_table) and _IDENT_RE.match(ent_type)):
            logger.warning(
                "Bỏ qua NGSI entity identifier không hợp lệ: %s/%s",
                ent_table,
                ent_type,
            )
            continue

        trg_name = f"trg_outbox_{ent_table}"
        outbox_sql = (
            "DO $$ BEGIN\n"
            "  IF EXISTS (\n"
            "    SELECT 1 FROM pg_proc p\n"
            "    JOIN pg_namespace n ON p.pronamespace = n.oid\n"
            "    WHERE n.nspname = 'context' "
            "AND p.proname = 'fn_generic_outbox_notify'\n"
            "  ) AND EXISTS (\n"
            "    SELECT 1 FROM information_schema.tables\n"
            f"    WHERE table_schema = '{schema_name}' "
            f"AND table_name = '{ent_table}'\n"
            "  ) THEN\n"
            f'    EXECUTE $trig$DROP TRIGGER IF EXISTS "{trg_name}" '
            f'ON "{schema_name}"."{ent_table}";$trig$;\n'
            f'    EXECUTE $trig$CREATE TRIGGER "{trg_name}" '
            "AFTER INSERT OR UPDATE OR DELETE "
            f'ON "{schema_name}"."{ent_table}" '
            "FOR EACH ROW EXECUTE FUNCTION "
            f"context.fn_generic_outbox_notify('{ent_type}');$trig$;\n"
            "  END IF;\n"
            "END $$;"
        )
        sp_trg = f"sp_ensure_outbox_{ent_table}"
        try:
            await session.execute(text(f"SAVEPOINT {sp_trg}"))
            await session.execute(text(outbox_sql))
            await session.execute(text(f"RELEASE SAVEPOINT {sp_trg}"))
            ensured += 1
        except Exception as exc:
            logger.warning(
                "Không thể gắn trigger outbox cho %s.%s: %s",
                schema_name,
                ent_table,
                exc,
            )
            try:
                await session.execute(text(f"ROLLBACK TO SAVEPOINT {sp_trg}"))
            except Exception:
                pass
    return ensured


async def collect_and_sync_plugin_entities(
    session: AsyncSession,
    tenant_id: uuid.UUID | str,
    manifest: PluginManifest,
    max_rows_per_table: int = 500,
) -> tuple[int, set[str], bool]:
    """Đồng bộ dữ liệu thật từ bảng plugin sang `context.entity_state`.

    Trả về `(synced_count, valid_ngsi_ids, is_complete)`.
    """
    from app.workers.context_sync_worker import (
        format_ngsi_ld_entity_id,
        transform_to_ngsi_ld,
    )

    ngsi_obj = getattr(manifest, "ngsi", None)
    ngsi_entities = (
        list(getattr(ngsi_obj, "entities", None) or []) if ngsi_obj is not None else []
    )
    if not ngsi_entities:
        return 0, set(), True

    if not await _context_entity_state_ready(session):
        return 0, set(), False

    schema_name = f"tenant_{tenant_id}".replace("-", "_")
    if not _IDENT_RE.match(schema_name):
        raise ValueError(f"Invalid tenant schema identifier: {schema_name}")

    tenant_uuid = uuid.UUID(str(tenant_id))
    await set_session_tenant(session, str(tenant_uuid))
    repo = SQLAlchemyOutboxRepository(session)
    synced = 0
    valid_ids: set[str] = set()
    complete = True

    for ent in ngsi_entities:
        ent_table = (getattr(ent, "table", "") or "").strip()
        ent_type = (getattr(ent, "type", "") or "").strip()
        if not (_IDENT_RE.match(ent_table) and _IDENT_RE.match(ent_type)):
            continue

        sp_name = f"sp_backfill_{ent_table}"
        try:
            await session.execute(text(f"SAVEPOINT {sp_name}"))
            tbl_res = await session.execute(
                text(
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_schema = :s AND table_name = :t LIMIT 1"
                ),
                {"s": schema_name, "t": ent_table},
            )
            if not tbl_res.fetchone():
                await session.execute(text(f"RELEASE SAVEPOINT {sp_name}"))
                continue

            col_res = await session.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = :s AND table_name = :t"
                ),
                {"s": schema_name, "t": ent_table},
            )
            col_names = {str(r[0]) for r in col_res.fetchall()}
            if "id" not in col_names:
                await session.execute(text(f"RELEASE SAVEPOINT {sp_name}"))
                continue

            where_clause = (
                "WHERE deleted_at IS NULL " if "deleted_at" in col_names else ""
            )
            rows_res = await session.execute(
                text(
                    f'SELECT * FROM "{schema_name}"."{ent_table}" '
                    f"{where_clause}LIMIT :limit"
                ),
                {"limit": max_rows_per_table},
            )
            rows = rows_res.mappings().all()
            if len(rows) >= max_rows_per_table:
                complete = False

            for row_map in rows:
                row_dict = dict(row_map)
                row_id = row_dict.get("id")
                if row_id is None:
                    continue
                ngsi_id = format_ngsi_ld_entity_id(ent_type, tenant_uuid, str(row_id))
                valid_ids.add(ngsi_id)
                ngsi_attrs, lon, lat = transform_to_ngsi_ld(
                    row_dict,
                    tenant_id=tenant_uuid,
                    entity_type=ent_type,
                    entity_spec=ent,
                )
                await repo.upsert_entity_state(
                    tenant_id=tenant_uuid,
                    entity_id=ngsi_id,
                    entity_type=ent_type,
                    payload=ngsi_attrs,
                    longitude=lon,
                    latitude=lat,
                )
                synced += 1

            await session.execute(text(f"RELEASE SAVEPOINT {sp_name}"))
        except Exception as exc:
            complete = False
            logger.warning(
                "Backfill Digital Twin thất bại cho %s.%s: %s",
                schema_name,
                ent_table,
                exc,
            )
            try:
                await session.execute(text(f"ROLLBACK TO SAVEPOINT {sp_name}"))
            except Exception:
                pass

    return synced, valid_ids, complete


async def backfill_plugin_entities(
    session: AsyncSession,
    tenant_id: uuid.UUID | str,
    manifest: PluginManifest,
    max_rows_per_table: int = 500,
) -> int:
    """Đồng bộ dữ liệu thật hiện có từ bảng của plugin sang `context.entity_state`."""
    synced, _, _ = await collect_and_sync_plugin_entities(
        session=session,
        tenant_id=tenant_id,
        manifest=manifest,
        max_rows_per_table=max_rows_per_table,
    )
    return synced


async def prune_orphan_entities(
    session: AsyncSession,
    tenant_id: uuid.UUID | str,
    valid_entity_ids: set[str],
) -> int:
    """Xóa các thực thể mồ côi / demo cũ khỏi `context.entity_state` không còn ở Plugin."""
    if not await _context_entity_state_ready(session):
        return 0

    tenant_uuid = uuid.UUID(str(tenant_id))
    await set_session_tenant(session, str(tenant_uuid))

    sp_name = "sp_prune_orphans"
    try:
        await session.execute(text(f"SAVEPOINT {sp_name}"))
        if valid_entity_ids:
            res = await session.execute(
                text(
                    "DELETE FROM context.entity_state "
                    "WHERE tenant_id = :tenant_id "
                    "AND NOT (entity_id = ANY(:valid_ids)) "
                    "RETURNING entity_id;"
                ),
                {
                    "tenant_id": tenant_uuid,
                    "valid_ids": sorted(valid_entity_ids),
                },
            )
        else:
            res = await session.execute(
                text(
                    "DELETE FROM context.entity_state "
                    "WHERE tenant_id = :tenant_id "
                    "RETURNING entity_id;"
                ),
                {"tenant_id": tenant_uuid},
            )
        deleted_rows = res.fetchall()
        await session.execute(text(f"RELEASE SAVEPOINT {sp_name}"))
        return len(deleted_rows)
    except Exception as exc:
        logger.warning("Prune orphan Digital Twin entities thất bại: %s", exc)
        try:
            await session.execute(text(f"ROLLBACK TO SAVEPOINT {sp_name}"))
        except Exception:
            pass
        return 0


async def reconcile_tenant_digital_twin(
    session: AsyncSession,
    tenant_id: uuid.UUID | str,
    plugin_repo: AbstractPluginRepository,
    manifest_parser: AbstractManifestParserPort,
    max_rows_per_table: int = 500,
) -> dict[str, int]:
    """Đối soát toàn bộ plugin ACTIVE: gắn trigger, sync dữ liệu thật và dọn bản ghi rác."""
    tenant_uuid = uuid.UUID(str(tenant_id))
    plugins, _ = await plugin_repo.list_installed(tenant_id=tenant_uuid)

    plugins_checked = 0
    triggers_ensured = 0
    entities_synced = 0
    all_valid_ids: set[str] = set()
    all_complete = True

    for plugin in plugins:
        code_name = getattr(plugin, "code_name", None)
        if not code_name:
            continue
        try:
            manifest = manifest_parser.parse(code_name)
        except Exception as exc:
            all_complete = False
            logger.warning(
                "Không parse được manifest '%s' khi reconcile Digital Twin: %s",
                code_name,
                exc,
            )
            continue

        plugins_checked += 1
        triggers_ensured += await ensure_plugin_outbox_triggers(
            session, tenant_uuid, manifest
        )
        synced, valid_ids, is_complete = await collect_and_sync_plugin_entities(
            session,
            tenant_uuid,
            manifest,
            max_rows_per_table=max_rows_per_table,
        )
        entities_synced += synced
        all_valid_ids.update(valid_ids)
        if not is_complete:
            all_complete = False

    entities_pruned = 0
    if all_complete:
        entities_pruned = await prune_orphan_entities(
            session, tenant_uuid, all_valid_ids
        )

    return {
        "plugins_checked": plugins_checked,
        "triggers_ensured": triggers_ensured,
        "entities_synced": entities_synced,
        "entities_pruned": entities_pruned,
    }


async def reconcile_all_tenants_digital_twin(
    session_factory: Any,
    manifest_parser: AbstractManifestParserPort | None = None,
) -> dict[str, int]:
    """Chạy reconcile Digital Twin cho mọi tenant đang hoạt động lúc startup."""
    parser = manifest_parser or LocalManifestParser()
    totals = {
        "tenants_processed": 0,
        "plugins_checked": 0,
        "triggers_ensured": 0,
        "entities_synced": 0,
        "entities_pruned": 0,
    }

    tenant_ids: list[uuid.UUID] = []
    try:
        async with session_factory() as session:
            if not await _context_entity_state_ready(session):
                return totals
            res = await session.execute(
                text(
                    "SELECT id FROM tenants "
                    "WHERE deleted_at IS NULL AND is_active = TRUE"
                )
            )
            tenant_ids = [row[0] for row in res.fetchall() if row[0] is not None]
    except Exception as exc:
        logger.warning("Bỏ qua startup reconcile Digital Twin: %s", exc)
        return totals

    for tid in tenant_ids:
        try:
            async with session_factory() as session:
                await set_session_tenant(session, str(tid))
                plugin_repo = SQLAlchemyPluginRepository(session=session)
                stats = await reconcile_tenant_digital_twin(
                    session=session,
                    tenant_id=tid,
                    plugin_repo=plugin_repo,
                    manifest_parser=parser,
                )
                await session.commit()
                totals["tenants_processed"] += 1
                totals["plugins_checked"] += stats["plugins_checked"]
                totals["triggers_ensured"] += stats["triggers_ensured"]
                totals["entities_synced"] += stats["entities_synced"]
                totals["entities_pruned"] += stats.get("entities_pruned", 0)
        except Exception as exc:
            logger.warning(
                "Startup reconcile Digital Twin thất bại cho tenant %s: %s",
                tid,
                exc,
            )

    return totals
