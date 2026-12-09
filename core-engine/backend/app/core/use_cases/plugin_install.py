# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Core Domain — Plugin Install Use Case
# Xử lý 6 bước cài đặt Plugin theo mô hình Saga (Compensating Transaction).

import asyncio  # noqa: F401
import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.repositories.base import AbstractPluginRepository
from app.adapters.repositories.role_repo import RoleRepository
from app.core.domain.entities import CredentialInput, PluginStatus, TenantContext
from app.core.domain.plugin_manifest import PluginManifest
from app.core.domain.ports import (
    AbstractAnalyticsPort,
    AbstractChatOpsPort,
    AbstractEventBusPort,
    AbstractIdentityProviderPort,
    AbstractManifestParserPort,
    AbstractWorkflowEnginePort,
)
from app.infrastructure.config import settings

logger = structlog.get_logger(__name__)

# ─── Seed sandbox policy (C4) ──────────────────────────────────
# Allowlist: seed chỉ được CREATE TABLE / CREATE INDEX / INSERT.
# Mọi statement khác (kể cả SELECT đơn lẻ) đều bị từ chối để giữ
# seed là schema+data init thuần túy, không phải kênh thực thi SQL tùy ý.
_SEED_ALLOWED_STMT = re.compile(
    r"^\s*(CREATE\s+(UNIQUE\s+)?(TABLE|INDEX)\b|INSERT\s+INTO\b)",
    re.IGNORECASE,
)
# Denylist bổ sung: chặn sandbox-escape / side-effect ngoài schema tenant.
_SEED_FORBIDDEN = re.compile(
    r"(public\.|pg_\w+|pg_catalog|information_schema"
    r"|\bCOPY\b|\bDO\b(?!\s+(?:NOTHING|UPDATE)\b)|\bLISTEN\b|\bNOTIFY\b"
    r"|\bCREATE\s+(OR\s+REPLACE\s+)?(TRIGGER|VIEW|RULE|FUNCTION|PROCEDURE"
    r"|EXTENSION|SCHEMA|DATABASE|ROLE|USER|PUBLICATION|SUBSCRIPTION)\b"
    r"|\bALTER\b|\bDROP\b|\bDELETE\b|\bUPDATE\b|\bTRUNCATE\b"
    r"|\bGRANT\b|\bREVOKE\b|\bSET\b|\bRESET\b|\bSHOW\b"
    r"|\bSECURITY\s+DEFINER\b|\bVACUUM\b|\bANALYSE\b|\bANALYZE\b"
    r"|dblink|pg_exec|lo_|pg_read_file|pg_ls_dir)",
    re.IGNORECASE,
)
_PLUGIN_CODE_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_SEED_FILE_PATTERN = re.compile(r"^[a-zA-Z0-9_./-]+\.sql$")
_SEED_STATEMENT_TIMEOUT = "10s"
_INTERNAL_N8N_CRED_KEYS: frozenset[str] = frozenset(
    {"postgres", "mattermostApi", "ollamaApi"}
)


def _strip_sql_comments(sql: str) -> str:
    """Bỏ comment -- và /* */ trước khi kiểm tra policy."""
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    sql = re.sub(r"--[^\n]*", " ", sql)
    return sql


_INSERT_TARGET_RE = re.compile(
    r'^\s*INSERT\s+INTO\s+(?:(?:"?[a-zA-Z0-9_]+"?\.)?"?([a-zA-Z0-9_]+)"?)',
    re.IGNORECASE,
)


def _extract_insert_target_table(stmt: str) -> str | None:
    """Trích xuất tên bảng đích từ câu INSERT INTO (bỏ qua comment đầu dòng)."""
    cleaned = _strip_sql_comments(stmt or "")
    match = _INSERT_TARGET_RE.match(cleaned)
    return match.group(1).lower() if match else None


def _split_seed_statements_safe(sql: str) -> list[str]:
    """Split seed SQL thành từng statement, tôn trọng $$, quotes, comments.

    Ưu tiên sqlparse nếu có; ngược lại dùng splitter thủ công xử lý
    dollar-quoting ($$...$$ / $tag$...$tag$), single/double quotes,
    line comments (--) và block comments (/* */). Chỉ split tại ';'
    ở top-level.
    """
    try:
        import sqlparse  # type: ignore

        return [s.strip() for s in sqlparse.split(sql) if s and s.strip()]
    except ImportError:
        pass
    statements: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(sql)
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    dollar_tag: str | None = None
    while i < n:
        ch = sql[i]
        nxt2 = sql[i : i + 2]
        # Thoát line comment
        if in_line_comment:
            buf.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        # Thoát block comment
        if in_block_comment:
            buf.append(ch)
            if nxt2 == "*/":
                buf.append(sql[i + 1])
                i += 2
                in_block_comment = False
            else:
                i += 1
            continue
        # Trong dollar-quoting: chỉ tìm tag đóng
        if dollar_tag is not None:
            if ch == "$":
                m = re.match(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$", sql[i:])
                if m and m.group(0) == dollar_tag:
                    buf.append(m.group(0))
                    i += len(m.group(0))
                    dollar_tag = None
                    continue
            buf.append(ch)
            i += 1
            continue
        # Trong single quote
        if in_single:
            buf.append(ch)
            if ch == "'" and nxt2 != "''":
                in_single = False
            elif ch == "'" and nxt2 == "''":
                buf.append(sql[i + 1])
                i += 1
            i += 1
            continue
        # Trong double quote
        if in_double:
            buf.append(ch)
            if ch == '"':
                in_double = False
            i += 1
            continue
        # Mở comment
        if nxt2 == "--":
            # '--' trong toán tử? Trong seed DDL hiếm; coi là comment cho an toàn.
            in_line_comment = True
            buf.append(ch)
            i += 1
            continue
        if nxt2 == "/*":
            in_block_comment = True
            buf.append(ch)
            i += 1
            continue
        # Mở quote
        if ch == "'":
            in_single = True
            buf.append(ch)
            i += 1
            continue
        if ch == '"':
            in_double = True
            buf.append(ch)
            i += 1
            continue
        # Mở dollar-quoting
        if ch == "$":
            m = re.match(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$", sql[i:])
            if m:
                dollar_tag = m.group(0)
                buf.append(dollar_tag)
                i += len(dollar_tag)
                continue
            buf.append(ch)
            i += 1
            continue
        # Split tại ';' top-level
        if ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def _validate_seed_statement(stmt: str) -> None:
    """Raise PluginInstallError nếu statement vi phạm seed policy."""
    raw_stripped = stmt.strip().rstrip(";").strip()
    if not raw_stripped:
        raise PluginInstallError("Seed file chứa statement rỗng.")
    no_comments = _strip_sql_comments(stmt).strip()
    stripped = no_comments.rstrip(";").strip()
    if not stripped:
        return
    # Strip single-quoted string literals (kể cả escaped '') trước khi quét denylist
    # để chuỗi tiếng Việt như 'reset mật khẩu' không bị chặn nhầm (#885).
    no_literals = re.sub(r"'(?:''|[^'])*'", "''", stripped)
    scan = re.sub(
        r"\bON\s+CONFLICT\b.*?\bDO\s+(?:NOTHING|UPDATE\s+SET)\b.*$",
        "",
        no_literals,
        flags=re.IGNORECASE | re.DOTALL,
    )
    # Bỏ referential action hợp lệ trong DDL Foreign Key (ON DELETE CASCADE /
    # ON DELETE SET NULL / ON UPDATE CASCADE...) để không chặn nhầm từ khóa
    # DELETE / UPDATE / SET trong CREATE TABLE.
    scan = re.sub(
        r"\bON\s+(?:DELETE|UPDATE)\s+(?:NO\s+ACTION|RESTRICT|CASCADE|SET\s+NULL|SET\s+DEFAULT)\b",
        "",
        scan,
        flags=re.IGNORECASE,
    )
    if _SEED_FORBIDDEN.search(scan):
        raise PluginInstallError(
            "Seed file chứa từ khóa/kênh không được phép "
            "(public./pg_/information_schema/COPY/DO/TRIGGER/VIEW/RULE...)."
        )
    if not _SEED_ALLOWED_STMT.match(no_literals):
        raise PluginInstallError(
            "Seed file chỉ cho phép CREATE TABLE / CREATE INDEX / INSERT. "
            f"Statement bị chặn: {stripped[:80]}"
        )


class PluginInstallError(Exception):
    """Lỗi khi cài đặt Plugin."""


class PluginInstallUseCase:
    """
    Quản lý luồng cài đặt Plugin cho một Tenant.
    Thực hiện tuần tự 6 bước, rollback nếu có lỗi.
    """

    def __init__(
        self,
        plugin_repo: AbstractPluginRepository,
        manifest_parser: AbstractManifestParserPort,
        n8n_adapter: AbstractWorkflowEnginePort,
        metabase_adapter: AbstractAnalyticsPort,
        keycloak_adapter: AbstractIdentityProviderPort,
        mattermost_adapter: AbstractChatOpsPort,
        session: AsyncSession,
        event_bus: AbstractEventBusPort | None = None,
        tenant_repo=None,
    ) -> None:
        self.plugin_repo = plugin_repo
        self.manifest_parser = manifest_parser
        self.n8n_adapter = n8n_adapter
        self.metabase_adapter = metabase_adapter
        self.keycloak_adapter = keycloak_adapter
        self.mattermost_adapter = mattermost_adapter
        self.session = session
        self.event_bus = event_bus
        self.tenant_repo = tenant_repo
        # ─ Install steps log (mược lướu theo từng execute() call)
        self._steps_log: list[dict[str, Any]] = []
        self._credential_ids: list[dict[str, str]] = []
        self._smoke_test_targets: list[tuple[str, str, str]] = []

    def _resolve_plugin_root(self, plugin_code_name: str) -> Path:
        """Tìm thư mục plugin (hỗ trợ cả PLUGINS_DIR và RUNTIME_PLUGINS_DIR)."""
        resolver = getattr(self.manifest_parser, "resolve_plugin_dir", None)
        if callable(resolver):
            resolved = resolver(plugin_code_name)
            if isinstance(resolved, Path):
                return resolved.resolve()
        plugins_base = Path(self.manifest_parser.plugins_dir).resolve()
        return (plugins_base / plugin_code_name).resolve()

    async def _is_own_install(
        self,
        tenant_id: uuid.UUID,
        plugin_id: uuid.UUID,
        install_task_id: uuid.UUID | None,
    ) -> bool:
        """True nếu trạng thái INSTALLING do chính request này tạo (cùng task_id).

        Endpoint upsert INSTALLING (kèm install_task_id) trước khi queue worker;
        worker phải nhận ra bản ghi của mình thay vì tự chặn chính nó (#682).
        """
        if install_task_id is None:
            return False
        found = await self.plugin_repo.get_installation_status_by_task_id(
            tenant_id, install_task_id
        )
        return (
            found is not None
            and found[0] == PluginStatus.INSTALLING
            and found[1] == plugin_id
        )

    async def execute(
        self,
        context: TenantContext,
        plugin_code_name: str,
        credentials: list[CredentialInput] | None = None,
        install_task_id: uuid.UUID | None = None,
    ) -> None:
        logger.info(
            "Bắt đầu cài đặt plugin",
            plugin_code_name=plugin_code_name,
            tenant_id=context.tenant_id,
        )

        # Reset state
        self._steps_log = []
        self._credential_ids = []
        self._smoke_test_targets = []
        # Asset thu thập DẦN trong từng step (kể cả khi step fail giữa chừng)
        # để rollback dọn được cả partial imports (trước đây chỉ lưu khi step
        # DONE nên workflow import dở bị mồ côi → trùng tên ở lần cài lại).
        created_assets_init: dict[str, list[str]] = {
            "n8n": [],
            "metabase": [],
            "keycloak": [],
            "db_roles": [],
            "events": [],
            "credentials": [],
        }

        # 1. Fetch plugin metadata and tenant
        plugin = await self.plugin_repo.get_by_code_name(plugin_code_name)
        tenant = None
        if getattr(self, "tenant_repo", None):
            tenant = await self.tenant_repo.get_by_id(context.tenant_id)

        if not plugin:
            raise PluginInstallError(
                f"Plugin '{plugin_code_name}' không tồn tại trên Marketplace."
            )

        # 2. Chống double-install (M10) bằng advisory lock + guard trạng thái.
        # Lock theo (tenant, plugin) để 2 request cài đồng thời phải serialize:
        # request thứ 2 đợi lock, sau đó thấy ACTIVE/INSTALLING và bị chặn.
        # Best-effort: mock session trong unit-test không hỗ trợ vẫn không fail.
        try:
            await self.session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
                {
                    "key": f"plugin_install:{context.tenant_id}:{plugin.id}",
                },
            )
        except Exception as lock_err:  # noqa: BLE001
            logger.warning(
                "Không lấy được pg_advisory_xact_lock (best-effort)",
                error=str(lock_err),
                plugin_code_name=plugin_code_name,
                tenant_id=str(context.tenant_id),
            )
        # 2b. Check if already installed, installing, or being removed.
        # INSTALLING được chặn để request thứ 2 không cài đè khi request đầu
        # đang chạy. LƯU Ý: endpoint POST /{id}/install hiện upsert INSTALLING
        # trước khi queue background task — endpoint cần check status trước khi
        # upsert (trả 409 nếu ACTIVE/INSTALLING/UNINSTALLING), nếu không task
        # nền hợp lệ sẽ tự thấy INSTALLING của chính nó. Guard ở đây là tuyến
        # phòng thủ cuối trong worker.
        status = await self.plugin_repo.get_installation_status(
            context.tenant_id, plugin.id
        )
        if status == PluginStatus.ACTIVE:
            raise PluginInstallError(
                f"Plugin '{plugin_code_name}' đã được cài đặt và đang ACTIVE."
            )
        if status == PluginStatus.INSTALLING and not await self._is_own_install(
            context.tenant_id, plugin.id, install_task_id
        ):
            raise PluginInstallError(
                f"Plugin '{plugin_code_name}' đang trong quá trình cài đặt, "
                "vui lòng thử lại sau."
            )
        if status == PluginStatus.UNINSTALLING:
            raise PluginInstallError(
                f"Plugin '{plugin_code_name}' đang trong quá trình gỡ cài đặt, "
                "vui lòng thử lại sau."
            )

        # 3-5. Load manifest, check compatibility, mark INSTALLING inside try (#792)
        manifest: PluginManifest | None = None
        completed_steps: list[str] = []
        created_assets: dict[str, list[str]] = created_assets_init
        try:
            manifest = self.manifest_parser.parse(plugin_code_name)
            self._check_version_compatibility(manifest)

            await self.plugin_repo.upsert_installation(
                tenant_id=context.tenant_id,
                plugin_id=plugin.id,
                status=PluginStatus.INSTALLING,
                installed_version=manifest.version,
            )
            await self.session.commit()

            # BƯỚC 1: Database Setup
            logger.info(
                "Chạy bước cài đặt",
                step="database",
                status="RUNNING",
                plugin_code_name=plugin_code_name,
                tenant_id=context.tenant_id,
            )
            self._log_step("database", "RUNNING")
            await self._step_1_database(context, plugin_code_name, manifest)
            self._log_step("database", "DONE")
            logger.info(
                "Hoàn thành cài đặt",
                step="database",
                status="DONE",
                plugin_code_name=plugin_code_name,
                tenant_id=context.tenant_id,
            )
            completed_steps.append("database")
            await self._persist_steps(context, plugin.id)

            # BƯỚC 1.5: External Credentials (n8n)
            credential_mapping: dict[str, str] = {}
            if credentials:
                self._log_step("credentials", "RUNNING")
                cred_mapping, cred_assets = await self._step_1_5_credentials(
                    context, plugin_code_name, manifest, credentials
                )
                credential_mapping = cred_mapping
                created_assets["credentials"] = cred_assets
                self._log_step("credentials", "DONE")
                completed_steps.append("credentials")
                await self.plugin_repo.update_credential_ids(
                    context.tenant_id, plugin.id, created_assets["credentials"]
                )

            # BƯỚC 2: n8n Import (thu thập id dần vào created_assets
            # để fail giữa chừng vẫn rollback được partial imports)
            self._log_step("n8n", "RUNNING")
            await self._step_2_n8n(
                context,
                plugin_code_name,
                manifest,
                credential_mapping,
                collected=created_assets["n8n"],
            )
            self._log_step("n8n", "DONE")
            completed_steps.append("n8n")
            await self._persist_steps(context, plugin.id)

            # BƯỚC 2.5: Smoke-test workflow đọc dữ liệu (read-only) sau activate
            if (
                self._smoke_test_targets
                and getattr(settings, "PLUGIN_INSTALL_SMOKE_TEST_ENABLED", True)
                and hasattr(self.n8n_adapter, "trigger_webhook")
            ):
                self._log_step("smoke_test", "RUNNING")
                await self._step_2_5_smoke_test(context, plugin_code_name)
                self._log_step("smoke_test", "DONE")
                completed_steps.append("smoke_test")
                await self._persist_steps(context, plugin.id)

            # BƯỚC 3: Metabase Import (thu thập dần như bước n8n)
            self._log_step("metabase", "RUNNING")
            await self._step_3_metabase(
                context,
                plugin_code_name,
                manifest,
                collected=created_assets["metabase"],
            )
            self._log_step("metabase", "DONE")
            completed_steps.append("metabase")
            await self._persist_steps(context, plugin.id)

            # BƯỚC 4: Keycloak Roles + DB Roles
            self._log_step("keycloak", "RUNNING")
            kc_roles, db_roles = await self._step_5_keycloak(
                context, plugin_code_name, manifest
            )
            created_assets["keycloak"] = kc_roles
            created_assets["db_roles"] = db_roles
            self._log_step("keycloak", "DONE")
            completed_steps.append("keycloak")
            await self._persist_steps(context, plugin.id)

            # BƯỚC 5: Event Subscriptions
            self._log_step("events", "RUNNING")
            events = await self._step_6_events(context, plugin_code_name, manifest)
            created_assets["events"] = events
            self._log_step("events", "DONE")
            completed_steps.append("events")
            await self._persist_steps(context, plugin.id)

            # SUCCESS
            await self.plugin_repo.update_config(
                tenant_id=context.tenant_id,
                plugin_id=plugin.id,
                config_override=created_assets,
            )
            await self.plugin_repo.update_status(
                tenant_id=context.tenant_id,
                plugin_id=plugin.id,
                status=PluginStatus.ACTIVE,
            )
            self._log_step("complete", "DONE")
            await self._persist_steps(context, plugin.id)
            await self.session.commit()

            # Notify Mattermost (Best effort)
            try:
                msg = (
                    f"✅ Đã cài đặt thành công Plugin "
                    f"**{manifest.display_name}** ({manifest.version})."
                )
                channel_id = (
                    tenant.notify_channel_id or settings.MATTERMOST_SYSTEM_CHANNEL_ID
                    if tenant
                    else settings.MATTERMOST_SYSTEM_CHANNEL_ID
                )
                await self.mattermost_adapter.send_message(channel_id, msg)
            except Exception as e:
                logger.warning("Đang bỏ qua thông báo Mattermost: %s", e)

            # Publish lifecycle event
            if self.event_bus:
                try:
                    await self.event_bus.publish_plugin_lifecycle(
                        action="installed",
                        tenant_id=str(context.tenant_id),
                        plugin_name=plugin_code_name,
                        plugin_version=manifest.version,
                    )
                except Exception as e:
                    logger.warning("Không thể publish event plugin.installed: %s", e)

            logger.info(
                "Cài đặt plugin thành công.",
                plugin_code_name=plugin_code_name,
                tenant_id=context.tenant_id,
            )

        except Exception as e:
            logger.error(
                "Plugin installation failed",
                step=len(completed_steps) + 1,
                error=str(e),
                plugin_code_name=plugin_code_name,
                tenant_id=context.tenant_id,
                exc_info=True,
            )

            # Log lỗi vào step cuối
            if self._steps_log and self._steps_log[-1].get("status") == "RUNNING":
                last_step = self._steps_log[-1]["step"]
                self._log_step(last_step, "FAILED", str(e))

            # ROLLBACK: reset trước nếu session đang ở aborted transaction, rồi rollback + commit dọn DB (#1003)
            try:
                await self.session.rollback()
                await self.session.execute(text("SET search_path TO public"))
            except Exception as reset_err:
                logger.warning("Không thể reset session trước rollback: %s", reset_err)

            if manifest is not None:
                await self._rollback(
                    completed_steps, context, plugin_code_name, manifest, created_assets
                )

            try:
                await self.session.commit()
            except Exception as rb_commit_err:
                logger.warning("Không thể commit sau rollback: %s", rb_commit_err)
                try:
                    await self.session.rollback()
                    await self.session.execute(text("SET search_path TO public"))
                except Exception:
                    pass

            # Update status to FAILED_DIRTY
            await self.plugin_repo.update_status(
                tenant_id=context.tenant_id,
                plugin_id=plugin.id,
                status=PluginStatus.FAILED_DIRTY,
                error_log=str(e),
            )
            try:
                await self.plugin_repo.update_install_steps_log(
                    tenant_id=context.tenant_id,
                    plugin_id=plugin.id,
                    steps_log=self._steps_log,
                )
            except Exception as log_err:
                logger.warning("Không thể lưu steps_log: %s", log_err)
            await self.session.commit()

            # Notify Mattermost (Best effort)
            try:
                p_label = (
                    manifest.display_name if manifest is not None else plugin_code_name
                )
                msg = f"❌ Lỗi cài đặt Plugin **{p_label}**: {e}"
                channel_id = (
                    tenant.notify_channel_id or settings.MATTERMOST_SYSTEM_CHANNEL_ID
                    if tenant
                    else settings.MATTERMOST_SYSTEM_CHANNEL_ID
                )
                await self.mattermost_adapter.send_message(channel_id, msg)
            except Exception:
                pass

            # Publish failed lifecycle event
            if self.event_bus:
                try:
                    await self.event_bus.publish_plugin_lifecycle(
                        action="failed",
                        tenant_id=str(context.tenant_id),
                        plugin_name=plugin_code_name,
                        plugin_version=(
                            manifest.version if manifest is not None else "unknown"
                        ),
                        extra_data={"error": str(e)},
                    )
                except Exception as ev_err:
                    logger.warning("Không thể publish event plugin.failed: %s", ev_err)

            raise PluginInstallError(f"Cài đặt plugin thất bại: {e}") from e

    async def _step_1_database(
        self,
        context: TenantContext,
        plugin_code_name: str,
        manifest: PluginManifest,
    ) -> None:
        """Thực thi seed_file của plugin, setup RLS và gắn trigger Outbox NGSI-LD."""
        ngsi_obj = getattr(manifest, "ngsi", None)
        ngsi_entities = (
            list(getattr(ngsi_obj, "entities", None) or [])
            if ngsi_obj is not None
            else []
        )
        if not manifest.database and not ngsi_entities:
            return

        has_schema = False
        try:
            schema_name = f"tenant_{context.tenant_id}".replace("-", "_")
            if not re.match(r"^[a-zA-Z0-9_]+$", schema_name):
                raise PluginInstallError("Invalid schema name.")

            if manifest.database and manifest.database.seed_file:
                # Chặn path traversal: plugin_code + seed_file đều phải sạch,
                # resolve cuối cùng phải nằm trong plugins_dir.
                if not _PLUGIN_CODE_PATTERN.match(plugin_code_name):
                    raise PluginInstallError(
                        f"Invalid plugin_code_name: {plugin_code_name}"
                    )
                seed_rel = manifest.database.seed_file
                if (
                    not isinstance(seed_rel, str)
                    or ".." in seed_rel
                    or seed_rel.startswith("/")
                    or not _SEED_FILE_PATTERN.match(seed_rel)
                ):
                    raise PluginInstallError(f"Seed file path không hợp lệ: {seed_rel}")
                plugin_root = self._resolve_plugin_root(plugin_code_name)
                seed_path = (plugin_root / seed_rel).resolve()
                try:
                    if not seed_path.is_relative_to(plugin_root):
                        raise PluginInstallError(
                            "Seed file path vượt ngoài plugins_dir."
                        )
                except AttributeError:
                    # Python < 3.9 fallback
                    if plugin_root not in seed_path.parents:
                        raise PluginInstallError(
                            "Seed file path vượt ngoài plugins_dir."
                        ) from None
                if seed_path.exists():
                    with open(seed_path, encoding="utf-8-sig") as f:
                        sql = f.read()

                    # Sandbox policy (C4): allowlist CREATE TABLE/INDEX + INSERT,
                    # denylist public./pg_/information_schema/COPY/DO/TRIGGER/VIEW/RULE.
                    # Split an toàn tôn trọng $$ dollar-quoting (sqlparse/fallback).
                    statements = _split_seed_statements_safe(sql)
                    if not statements:
                        raise PluginInstallError("Seed file rỗng hoặc không hợp lệ.")
                    for stmt in statements:
                        _validate_seed_statement(stmt)

                    # Set search_path để sandbox SQL execution trong schema của Tenant.
                    # Giữ "public" thứ 2 để seed dùng được shared extensions
                    # (VD: public.uuid_generate_v4()) — unqualified CREATE vẫn
                    # rơi vào schema tenant vì nó đứng đầu.
                    # schema_name đã validate regex ^[a-zA-Z0-9_]+$ nên quote an toàn.
                    await self.session.execute(
                        text(f'CREATE SCHEMA IF NOT EXISTS "{schema_name}"')
                    )
                    # SET LOCAL: tự rollback khi transaction kết thúc, không rò rỉ
                    # sang session tiếp theo. statement_timeout chặn seed treo.
                    await self.session.execute(
                        text(f'SET LOCAL search_path TO "{schema_name}", public')
                    )
                    await self.session.execute(
                        text(
                            "SET LOCAL statement_timeout TO "
                            f"'{_SEED_STATEMENT_TIMEOUT}'"
                        )
                    )
                    has_schema = True

                    # app.current_tenant_id được set tự động bởi after_begin listener
                    # khi current_tenant_id contextvar được thiết lập ở background task.
                    # KHÔNG dùng set_config('role', ...) vì 'tenant_admin' chưa có.

                    sample_entity_tables = (
                        {
                            ent.table.lower()
                            for ent in ngsi_entities
                            if getattr(ent, "table", None)
                        }
                        if settings.PLUGIN_INSTALL_SKIP_SAMPLE_ROWS
                        else set()
                    )

                    # asyncpg không hỗ trợ nhiều statement trong một execute().
                    # Execute từng câu đã validate allowlist.
                    # Dùng SAVEPOINT cho từng câu để lỗi seed không hỏng transaction.
                    for i, stmt in enumerate(statements):
                        if sample_entity_tables:
                            target_tbl = _extract_insert_target_table(stmt)
                            if target_tbl and target_tbl in sample_entity_tables:
                                logger.info(
                                    "Skipped sample seed row insert for entity table %s (PLUGIN_INSTALL_SKIP_SAMPLE_ROWS=true)",
                                    target_tbl,
                                )
                                continue
                        sp_name = f"seed_stmt_{i}"
                        if not re.match(r"^[a-zA-Z0-9_]+$", sp_name):
                            raise PluginInstallError("Invalid savepoint name.")
                        try:
                            await self.session.execute(text(f"SAVEPOINT {sp_name}"))
                            # stmt đã qua allowlist CREATE TABLE/INDEX + INSERT và
                            # denylist sandbox-escape nên execute trực tiếp an toàn.
                            await self.session.execute(text(stmt))
                            await self.session.execute(
                                text(f"RELEASE SAVEPOINT {sp_name}")
                            )
                        except Exception as stmt_err:
                            stmt_upper = stmt.strip().upper()
                            is_ddl = (
                                stmt_upper.startswith("CREATE")
                                or stmt_upper.startswith("ALTER")
                                or stmt_upper.startswith("DROP")
                            )
                            if is_ddl:
                                await self.session.execute(
                                    text(f"ROLLBACK TO SAVEPOINT {sp_name}")
                                )
                                raise PluginInstallError(
                                    "DDL execution failed in seed statement: "
                                    f"{stmt_err}"
                                ) from stmt_err
                            logger.warning(
                                "Seed statement %d failed (skipped): %s — %s",
                                i,
                                stmt[:80],
                                stmt_err,
                            )
                            await self.session.execute(
                                text(f"ROLLBACK TO SAVEPOINT {sp_name}")
                            )

            # Tự động tạo RLS cho các bảng (best-effort — table có thể chưa tồn tại)
            if manifest.database and manifest.database.tables:
                # BẮT BUỘC set search_path mọi lần: seed block đã reset về public,
                # nếu bỏ qua (chỉ set khi not has_schema) thì ALTER TABLE tìm sai
                # schema → "relation does not exist" và RLS không bao giờ được bật.
                await self.session.execute(
                    text(f'CREATE SCHEMA IF NOT EXISTS "{schema_name}"')
                )
                await self.session.execute(
                    text(f'SET search_path TO "{schema_name}", public')
                )
                has_schema = True

                # Role app_user phải tồn tại thì CREATE POLICY mới chạy được
                # (fresh install chưa có → tạo best-effort, đã có thì skip).
                await self.session.execute(text("SAVEPOINT rls_role"))
                try:
                    await self.session.execute(text("CREATE ROLE app_user NOLOGIN"))
                    await self.session.execute(text("RELEASE SAVEPOINT rls_role"))
                except Exception:
                    await self.session.execute(text("ROLLBACK TO SAVEPOINT rls_role"))

                # Chỉ bảng có cột tenant_id mới áp được policy (đa số bảng plugin
                # cách ly bằng schema-per-tenant, không có cột này → bỏ qua).
                res_cols = await self.session.execute(
                    text(
                        "SELECT table_name FROM information_schema.columns "
                        "WHERE table_schema = :s AND column_name = 'tenant_id'",
                    ),
                    {"s": schema_name},
                )
                tenant_tables = {row[0] for row in res_cols.fetchall()}

                for table in manifest.database.tables:
                    if not re.match(r"^[a-zA-Z0-9_]+$", table):
                        raise PluginInstallError("Invalid table name.")
                    if table not in tenant_tables:
                        continue
                    sp = f"rls_{table}"
                    if not re.match(r"^[a-zA-Z0-9_]+$", sp):
                        raise PluginInstallError(f"Tên savepoint không hợp lệ: {sp}")
                    try:
                        await self.session.execute(text(f"SAVEPOINT {sp}"))
                        await self.session.execute(
                            text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
                        )
                        await self.session.execute(
                            text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
                        )
                        await self.session.execute(
                            text(
                                "DROP POLICY IF EXISTS "
                                f'tenant_isolation_policy ON "{table}"'
                            )
                        )
                        rls_cond = (
                            "current_setting('app.current_tenant_id', true) "
                            "= '__system__' OR tenant_id = NULLIF("
                            "current_setting('app.current_tenant_id', true), "
                            "'')::uuid"
                        )
                        policy_sql = (
                            f'CREATE POLICY tenant_isolation_policy ON "{table}" '
                            f"FOR ALL TO public USING ({rls_cond}) "
                            f"WITH CHECK ({rls_cond})"
                        )
                        await self.session.execute(text(policy_sql))
                        await self.session.execute(text(f"RELEASE SAVEPOINT {sp}"))
                    except Exception as rls_err:
                        logger.warning(
                            "RLS setup failed for table %s (skipped): %s",
                            table,
                            rls_err,
                        )
                        await self.session.execute(text(f"ROLLBACK TO SAVEPOINT {sp}"))

            # Hook #862: Tự động gắn trigger Outbox cho các bảng manifest.ngsi.entities
            if ngsi_entities:
                for ent in ngsi_entities:
                    ent_table = getattr(ent, "table", "") or ""
                    ent_type = getattr(ent, "type", "") or ""
                    if not (
                        re.match(r"^[a-zA-Z0-9_]+$", schema_name)
                        and re.match(r"^[a-zA-Z0-9_]+$", ent_table)
                        and re.match(r"^[a-zA-Z0-9_]+$", ent_type)
                    ):
                        raise PluginInstallError(
                            "Invalid NGSI entity table/type identifier: "
                            f"{ent_table}/{ent_type}"
                        )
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
                    sp_trg = f"outbox_{ent_table}"
                    try:
                        await self.session.execute(text(f"SAVEPOINT {sp_trg}"))
                        await self.session.execute(text(outbox_sql))
                        await self.session.execute(text(f"RELEASE SAVEPOINT {sp_trg}"))
                    except Exception as trg_err:
                        logger.warning(
                            "Outbox trigger setup skipped for %s.%s: %s",
                            schema_name,
                            ent_table,
                            trg_err,
                        )
                        try:
                            await self.session.execute(
                                text(f"ROLLBACK TO SAVEPOINT {sp_trg}")
                            )
                        except Exception:
                            pass

                # Tự động đồng bộ dữ liệu seed/hiện có của plugin lên Bản sao số
                try:
                    from app.core.use_cases.context_auto_sync import (
                        backfill_plugin_entities,
                    )

                    await self.session.execute(text("SAVEPOINT backfill_ngsi"))
                    await backfill_plugin_entities(
                        self.session, context.tenant_id, manifest
                    )
                    await self.session.execute(text("RELEASE SAVEPOINT backfill_ngsi"))
                except Exception as backfill_err:
                    logger.warning(
                        "Digital Twin backfill skipped during install for %s: %s",
                        plugin_code_name,
                        backfill_err,
                    )
                    try:
                        await self.session.execute(
                            text("ROLLBACK TO SAVEPOINT backfill_ngsi")
                        )
                    except Exception:
                        pass
        finally:
            if has_schema:
                await self.session.execute(
                    text("SET search_path TO public, ag_catalog")
                )

    # Chúng ta tạm thiết kế DB adapter bằng session execute.

    async def _step_2_n8n(
        self,
        context: TenantContext,
        plugin_code_name: str,
        manifest: PluginManifest,
        credential_mapping: dict[str, str] = None,
        collected: list[str] | None = None,
    ) -> list[str]:
        """Import workflows vào n8n kèm Dynamic Workflow Injection."""
        workflow_ids = []
        self._smoke_test_targets = []

        # Kiểm tra xung đột webhook path với các workflow đang active trên n8n
        active_webhook_paths: set[str] = set()
        if hasattr(self.n8n_adapter, "list_workflows"):
            try:
                existing_wfs = await self.n8n_adapter.list_workflows()
                if isinstance(existing_wfs, list):
                    for existing_wf in existing_wfs:
                        if not isinstance(existing_wf, dict) or not existing_wf.get(
                            "active"
                        ):
                            continue
                        for existing_node in existing_wf.get("nodes") or []:
                            if (
                                isinstance(existing_node, dict)
                                and existing_node.get("type")
                                == "n8n-nodes-base.webhook"
                            ):
                                p = (
                                    (existing_node.get("parameters") or {}).get("path")
                                    or ""
                                ).strip("/")
                                if p:
                                    active_webhook_paths.add(p)
            except Exception as list_err:  # noqa: BLE001
                logger.warning("Không liệt kê được workflows n8n hiện có: %s", list_err)

        # 1. Lấy Credential ID của ProteusDB_Real (Internal DB)
        proteus_db_cred_id = None
        if self.session:
            res = await self.session.execute(
                text(
                    "SELECT id FROM n8n.credentials_entity "
                    "WHERE name = 'ProteusDB_Real' LIMIT 1"
                )
            )
            row = res.fetchone()
            if row:
                proteus_db_cred_id = row[0]

        # 1b. Đảm bảo credential Mattermost dùng chung (ProteusMM) để gắn vào
        # các node Mattermost. Thiếu nó workflow import được nhưng không
        # activate được ("Missing required credential: mattermostApi").
        proteus_mm_cred_id = None
        proteus_mm_cred_name = None
        if self.session:
            try:
                res = await self.session.execute(
                    text(
                        "SELECT id FROM n8n.credentials_entity "
                        "WHERE name = 'ProteusMM' LIMIT 1"
                    )
                )
                row = res.fetchone()
                if row:
                    proteus_mm_cred_id = str(row[0])
                    proteus_mm_cred_name = "ProteusMM"
                elif settings.MATTERMOST_BOT_TOKEN:
                    created = await self.n8n_adapter.create_credential(
                        credential_type="mattermostApi",
                        credential_name="ProteusMM",
                        data={
                            "baseUrl": settings.MATTERMOST_URL,
                            "accessToken": settings.MATTERMOST_BOT_TOKEN,
                        },
                    )
                    proteus_mm_cred_id = str(created.get("id"))
                    proteus_mm_cred_name = "ProteusMM"
                    logger.info("Đã tạo n8n credential ProteusMM dùng chung")
            except Exception as e:
                logger.warning("Không đảm bảo được credential ProteusMM: %s", e)

        # 1c. Đảm bảo credential Ollama dùng chung (ProteusOllama) cho các node
        # AI (lmChatOllama...). File workflow mẫu thường mang credential ID cũ
        # của máy dev (VD: "OllamaLocal") → phải ghi đè, nếu không workflow lỗi
        # missing credential khi chạy.
        proteus_ollama_cred_id = None
        proteus_ollama_cred_name = None
        if self.session:
            try:
                res = await self.session.execute(
                    text(
                        "SELECT id FROM n8n.credentials_entity "
                        "WHERE name = 'ProteusOllama' LIMIT 1"
                    )
                )
                row = res.fetchone()
                if row:
                    proteus_ollama_cred_id = str(row[0])
                    proteus_ollama_cred_name = "ProteusOllama"
                else:
                    ollama_base = (settings.LLM_BASE_URL or "").rstrip("/")
                    if ollama_base.endswith("/v1"):
                        ollama_base = ollama_base[: -len("/v1")]
                    if ollama_base:
                        created = await self.n8n_adapter.create_credential(
                            credential_type="ollamaApi",
                            credential_name="ProteusOllama",
                            data={"baseUrl": ollama_base},
                        )
                        proteus_ollama_cred_id = str(created.get("id"))
                        proteus_ollama_cred_name = "ProteusOllama"
                        logger.info("Đã tạo n8n credential ProteusOllama dùng chung")
            except Exception as e:
                logger.warning("Không đảm bảo được credential ProteusOllama: %s", e)

        tenant_schema = f"tenant_{str(context.tenant_id).replace('-', '_')}"

        # Kênh mặc định cho node Mattermost thiếu channelId (file mẫu thường bỏ
        # trống → n8n từ chối activate "Missing channelId").
        alerts_channel_id = None
        if self.tenant_repo is not None:
            try:
                from app.core.use_cases.tenant_onboarding import (
                    get_tenant_alerts_channel_id,
                )

                alerts_channel_id = await get_tenant_alerts_channel_id(
                    self.tenant_repo,
                    self.mattermost_adapter,
                    context.tenant_id,
                )
            except Exception as e:
                logger.warning("Không resolve được alerts channel: %s", e)

        plugin_root = self._resolve_plugin_root(plugin_code_name)
        for wf in manifest.workflows:
            wf_rel = wf.file or ""
            if ".." in wf_rel or wf_rel.startswith("/"):
                logger.warning("Bỏ qua workflow path không hợp lệ", path=wf_rel)
                continue
            wf_path = (plugin_root / wf_rel).resolve()
            try:
                _inside = wf_path.is_relative_to(plugin_root)
            except AttributeError:
                _inside = plugin_root in wf_path.parents
            if not _inside:
                logger.warning("Bỏ qua workflow vượt ngoài plugins_dir", path=wf_rel)
                continue
            if wf_path.exists():
                with open(wf_path, encoding="utf-8-sig") as f:
                    wf_json = json.load(f)

                tenant_short = str(context.tenant_id).replace("-", "")[:8]
                wf_orig_name = wf_json.get("name") or wf.file or "workflow"
                wf_json["name"] = f"t_{tenant_short}_{wf_orig_name}"

                # Dynamic Workflow Injection
                has_external_cred = False
                webhook_paths_in_wf: list[str] = []
                for node in wf_json.get("nodes", []):
                    # Webhook nodes thiếu httpMethod mặc định về GET trong n8n
                    # trong khi backend trigger POST → 404. Ép POST nếu thiếu.
                    if (node.get("type") or "") == "n8n-nodes-base.webhook":
                        params = node.setdefault("parameters", {})
                        if isinstance(params, dict):
                            if not params.get("httpMethod"):
                                params["httpMethod"] = "POST"
                            raw_path = params.get("path") or ""
                            if raw_path and not raw_path.startswith(
                                f"t_{tenant_short}_"
                            ):
                                params["path"] = (
                                    f"t_{tenant_short}_{raw_path.lstrip('/')}"
                                )
                            if params.get("path"):
                                webhook_paths_in_wf.append(
                                    str(params["path"]).strip("/")
                                )
                    # Inject Tenant Schema
                    if "parameters" in node and "query" in node["parameters"]:
                        query = node["parameters"]["query"]
                        if "{{TENANT_SCHEMA}}" in query:
                            node["parameters"]["query"] = query.replace(
                                "{{TENANT_SCHEMA}}", tenant_schema
                            )

                    # Standardize queryParams -> options.queryReplacement (Postgres)
                    if node.get("type") == "n8n-nodes-base.postgres":
                        params = node.setdefault("parameters", {})
                        if isinstance(params, dict):
                            af = params.get("additionalFields")
                            if isinstance(af, dict) and "queryParams" in af:
                                qp = af.pop("queryParams")
                                params.setdefault("options", {})[
                                    "queryReplacement"
                                ] = qp

                    # Auto-bind Credentials (Internal & External).
                    # credentials có thể là null (export từ n8n) → chuẩn hóa
                    # thành dict trước, nếu không setdefault crash AttributeError.
                    _ntype = (node.get("type") or "").lower()
                    _needs_creds = (
                        node.get("type") == "n8n-nodes-base.postgres"
                        or "mattermost" in _ntype
                        or "ollama" in _ntype
                    )
                    if _needs_creds and not isinstance(node.get("credentials"), dict):
                        node["credentials"] = {}
                    # Postgres nodes thiếu skeleton credentials vẫn được gắn
                    # ProteusDB_Real để workflow import xong chạy được ngay.
                    if node.get("type") == "n8n-nodes-base.postgres":
                        node["credentials"].setdefault("postgres", {})
                    # Mattermost nodes (kể cả file cũ không khai credentials)
                    # được gắn ProteusMM dùng chung để activate được ngay.
                    # Node thiếu channelId được điền kênh alerts của tenant
                    # (file mẫu hay bỏ trống → n8n từ chối activate).
                    if "mattermost" in _ntype:
                        node["credentials"].setdefault("mattermostApi", {})
                        params = node.get("parameters")
                        if (
                            isinstance(params, dict)
                            and params.get("resource", "message")
                            in ("message", "post", None)
                            and (
                                not params.get("channelId")
                                or params.get("channelId")
                                in ("hr-announcements-channel-id", "YOUR_CHANNEL_ID")
                                or str(params.get("channelId", "")).startswith(
                                    "={{$json.channel_id"
                                )
                                or str(params.get("channelId", "")).startswith(
                                    "={{$json.alert_channel_id"
                                )
                                or str(params.get("channelId", "")).startswith(
                                    "={{$('Split Vendors').item.json.channel_id"
                                )
                            )
                            and alerts_channel_id
                        ):
                            params["channelId"] = alerts_channel_id
                        if proteus_mm_cred_id:
                            node["credentials"]["mattermostApi"][
                                "id"
                            ] = proteus_mm_cred_id
                            node["credentials"]["mattermostApi"][
                                "name"
                            ] = proteus_mm_cred_name
                    # Ollama/AI nodes: ghi đè credential ID cũ của máy dev
                    # (VD: "OllamaLocal") bằng ProteusOllama dùng chung.
                    if "ollama" in _ntype:
                        node["credentials"].setdefault("ollamaApi", {})
                        if proteus_ollama_cred_id:
                            node["credentials"]["ollamaApi"][
                                "id"
                            ] = proteus_ollama_cred_id
                            node["credentials"]["ollamaApi"][
                                "name"
                            ] = proteus_ollama_cred_name
                    if isinstance(node.get("credentials"), dict):
                        for cred_key, _cred_val in node["credentials"].items():
                            if cred_key not in _INTERNAL_N8N_CRED_KEYS:
                                has_external_cred = True
                            # Internal DB (Proteus)
                            if (
                                node.get("type") == "n8n-nodes-base.postgres"
                                and cred_key == "postgres"
                                and proteus_db_cred_id
                            ):
                                node["credentials"][cred_key]["id"] = proteus_db_cred_id
                                node["credentials"][cred_key]["name"] = "ProteusDB_Real"
                            # External (e.g. gmailOAuth2) from user input
                            elif credential_mapping and cred_key in credential_mapping:
                                node["credentials"][cred_key]["id"] = (
                                    credential_mapping[cred_key]
                                )
                                cred_name = (
                                    f"tenant_{context.tenant_id}_"
                                    f"{plugin_code_name}_{cred_key}"
                                )
                                node["credentials"][cred_key]["name"] = cred_name

                for wh_path in webhook_paths_in_wf:
                    if wh_path in active_webhook_paths:
                        raise PluginInstallError(
                            f"Webhook path '{wh_path}' đã tồn tại trên n8n "
                            "(xung đột workflow active)."
                        )

                wid = await self.n8n_adapter.import_workflow(wf_json)
                workflow_ids.append(wid)
                if collected is not None:
                    collected.append(wid)

                # Webhook/cron chỉ chạy khi workflow ACTIVE — bật ngay sau import.
                # Workflow nội bộ (không dùng external credential) bắt buộc activate thành công;
                # workflow cần external credential có thể thiếu cấu hình ngoài → warn nếu strict bật.
                activated = False
                try:
                    await self.n8n_adapter.activate_workflow(wid)
                    activated = True
                except Exception as act_err:  # noqa: BLE001
                    if not has_external_cred and getattr(
                        settings, "PLUGIN_INSTALL_STRICT_WORKFLOW_ACTIVATE", True
                    ):
                        raise PluginInstallError(
                            f"Không thể kích hoạt workflow '{wf.file}' (id={wid}) trên n8n: {act_err}"
                        ) from act_err
                    logger.warning(
                        "Không activate được workflow %s (%s): %s",
                        wid,
                        wf.file,
                        act_err,
                    )

                if activated:
                    active_webhook_paths.update(webhook_paths_in_wf)
                    wf_eff_id = getattr(wf, "id", None) or Path(wf.file).stem
                    if (
                        not has_external_cred
                        and getattr(wf, "trigger", None) == "webhook"
                        and str(wf_eff_id).endswith("_read")
                        and webhook_paths_in_wf
                    ):
                        wh_url = (
                            f"{settings.N8N_URL.rstrip('/')}/webhook/"
                            f"{webhook_paths_in_wf[0].lstrip('/')}"
                        )
                        self._smoke_test_targets.append((wid, wf.file, wh_url))
        return workflow_ids

    async def _step_2_5_smoke_test(
        self,
        context: TenantContext,
        plugin_code_name: str,
    ) -> None:
        """Chạy kiểm thử nhẹ workflow đọc (*_read) ngay sau khi kích hoạt trên n8n."""
        max_attempts = 3
        for wid, wf_file, wh_url in self._smoke_test_targets:
            last_exc: Exception | None = None
            for attempt in range(max_attempts):
                try:
                    res = await self.n8n_adapter.trigger_webhook(
                        wh_url,
                        {
                            "tenant_id": str(context.tenant_id),
                            "plugin": plugin_code_name,
                            "smoke_test": True,
                            "parameters": {},
                        },
                        timeout=15.0,
                    )
                    if isinstance(res, dict) and (
                        res.get("ok") is False or res.get("error")
                    ):
                        detail = res.get("error") or res.get("message") or "ok=false"
                        raise PluginInstallError(
                            f"Smoke-test workflow '{wf_file}' trả về lỗi: {detail}"
                        )
                    last_exc = None
                    break
                except PluginInstallError:
                    raise
                except Exception as exc:
                    last_exc = exc
                    err_text = str(exc).lower()
                    is_transient_404 = "404" in err_text or "not registered" in err_text
                    if is_transient_404 and attempt < max_attempts - 1:
                        logger.warning(
                            "Smoke-test webhook '%s' chưa sẵn sàng (404), thử lại (%d/%d)...",
                            wf_file,
                            attempt + 1,
                            max_attempts,
                        )
                        await asyncio.sleep(1.0)
                        continue
                    break

            if last_exc is not None:
                diag_text = ""
                if hasattr(self.n8n_adapter, "get_latest_failed_execution"):
                    try:
                        diag = await self.n8n_adapter.get_latest_failed_execution(wid)
                        if isinstance(diag, dict) and (
                            diag.get("node") or diag.get("message")
                        ):
                            diag_text = (
                                f" (node='{diag.get('node')}', "
                                f"lỗi='{diag.get('message')}')"
                            )
                    except Exception:  # noqa: BLE001
                        pass
                raise PluginInstallError(
                    f"Smoke-test workflow '{wf_file}' thất bại: {last_exc}{diag_text}"
                ) from last_exc

    async def _step_3_metabase(
        self,
        context: TenantContext,
        plugin_code_name: str,
        manifest: PluginManifest,
        collected: list[str] | None = None,
    ) -> list[str]:
        """Import dashboards vào Metabase (hỗ trợ cả fallback auto-dashboard từ ui_schema.json)."""
        from app.core.use_cases.metabase_dashboard_builder import (
            build_default_metabase_dashboard,
            import_dashboard_with_tenant,
        )

        dashboard_ids: list[str] = []
        tenant_id_str = str(context.tenant_id)
        tenant_schema = f"tenant_{tenant_id_str.replace('-', '_')}"
        plugin_root = self._resolve_plugin_root(plugin_code_name)
        for db in manifest.dashboards:
            db_rel = db.file or ""
            if ".." in db_rel or db_rel.startswith("/"):
                logger.warning("Bỏ qua dashboard path không hợp lệ", path=db_rel)
                continue
            db_path = (plugin_root / db_rel).resolve()
            try:
                _inside = db_path.is_relative_to(plugin_root)
            except AttributeError:
                _inside = plugin_root in db_path.parents
            if not _inside:
                logger.warning("Bỏ qua dashboard vượt ngoài plugins_dir", path=db_rel)
                continue
            if db_path.exists():
                with open(db_path, encoding="utf-8-sig") as f:
                    try:
                        content_str = f.read()
                        content_str = content_str.replace(
                            "{{TENANT_SCHEMA}}", tenant_schema
                        ).replace("{{TENANT_ID}}", tenant_id_str)
                        db_json = json.loads(content_str)
                    except Exception:
                        with open(db_path, encoding="utf-8-sig") as f2:
                            db_json = json.load(f2)
                did = await import_dashboard_with_tenant(
                    self.metabase_adapter, db_json, tenant_id=tenant_id_str
                )
                if did:
                    dashboard_ids.append(did)
                    if collected is not None:
                        collected.append(did)
                else:
                    logger.warning(
                        "Bỏ qua lưu dashboard ID không hợp lệ cho %s (%s)",
                        plugin_code_name,
                        db_rel,
                    )

        if not manifest.dashboards and plugin_root.exists():
            ui_file = plugin_root / "ui_schema.json"
            if ui_file.is_file():
                try:
                    ui_data = json.loads(ui_file.read_text(encoding="utf-8-sig"))
                    auto_json = build_default_metabase_dashboard(
                        plugin_code=plugin_code_name,
                        display_name=getattr(
                            manifest, "display_name", plugin_code_name
                        ),
                        tenant_schema=tenant_schema,
                        tabs=ui_data.get("tabs"),
                    )
                    did = await import_dashboard_with_tenant(
                        self.metabase_adapter, auto_json, tenant_id=tenant_id_str
                    )
                    if did:
                        dashboard_ids.append(did)
                        if collected is not None:
                            collected.append(did)
                except Exception as exc:
                    logger.warning(
                        "Không thể tự động tạo dashboard BI từ ui_schema cho %s: %s",
                        plugin_code_name,
                        exc,
                    )
        return dashboard_ids

    async def _step_5_keycloak(
        self, context: TenantContext, plugin_code_name: str, manifest: PluginManifest
    ) -> tuple[list[str], list[str]]:
        """Tạo Roles trong Keycloak + bảng ROLE (PostgreSQL).

        Trả về (keycloak_role_names, db_role_names) để rollback dọn đúng.
        DB roles dùng tên manifest gốc (VD: hr_manager) — khớp Launchpad filter
        và API gán role. Idempotent: role đã tồn tại thì bỏ qua.
        """
        keycloak_realm = "proteus"
        if self.tenant_repo:
            tenant = await self.tenant_repo.get_by_id(context.tenant_id)
            if tenant:
                keycloak_realm = tenant.keycloak_realm

        kc_roles: list[str] = []
        for role in manifest.roles:
            kc_name = f"{plugin_code_name}_{role.name}"
            if hasattr(self.keycloak_adapter, "create_role"):
                await self.keycloak_adapter.create_role(
                    realm=keycloak_realm,
                    role_name=kc_name,
                )
            kc_roles.append(kc_name)

        db_roles: list[str] = []
        try:
            role_repo = RoleRepository(self.session)
            existing = {
                r.name for r in await role_repo.list_by_tenant(context.tenant_id)
            }
            for role in manifest.roles:
                if role.name in existing:
                    continue
                await role_repo.create_role(
                    {
                        "tenant_id": context.tenant_id,
                        "plugin_code_name": plugin_code_name,
                        "name": role.name,
                        "display_name": role.display_name
                        or role.description
                        or role.name,
                        "description": role.description,
                        "permissions": list(role.permissions),
                    }
                )
                db_roles.append(role.name)
        except Exception as e:
            logger.warning("Không thể tạo DB roles cho %s: %s", plugin_code_name, e)
        return kc_roles, db_roles

    async def _step_6_events(
        self, context: TenantContext, plugin_code_name: str, manifest: PluginManifest
    ) -> list[str]:
        """Tạo n8n webhooks cho Event Subscriptions & Context Broker mapping (#838)."""
        registered_events = []
        for sub in manifest.event_subscriptions:
            # Dummy logic until event bus registry is fully spec'd
            registered_events.append(f"{sub.source_plugin}_{'-'.join(sub.event_types)}")

        # Hook Context Sync (#838): Đăng ký mapping thực thể NGSI-LD nếu có
        if getattr(manifest, "ngsi", None) and manifest.ngsi.entities:
            for ent in manifest.ngsi.entities:
                registered_events.append(f"context_entity:{ent.type}")

        return registered_events

    async def _step_1_5_credentials(
        self,
        context: TenantContext,
        plugin_code_name: str,
        manifest: PluginManifest,
        credentials: list[CredentialInput],
    ) -> tuple[dict[str, str], list[str]]:
        """
        Bước 1.5: Tạo n8n Credentials từ danh sách được cung cấp.
        Nhóm các trường dữ liệu theo credential_type_name.
        Trả về (credential_mapping, list_of_created_asset_ids).
        credential_mapping có dạng: {"gmailOAuth2": "n8n_id_123"}
        """
        schema_map = {f.key: f for f in manifest.credentials_schema}

        # Group by credential_type_name
        grouped_creds = {}
        for cred_input in credentials:
            schema_field = schema_map.get(cred_input.key)
            cred_type = (
                cred_input.credential_type_name
                or (schema_field.credential_type_name if schema_field else None)
                or cred_input.key
            )
            if cred_type not in grouped_creds:
                grouped_creds[cred_type] = {}
            grouped_creds[cred_type][cred_input.key] = cred_input.value

        if not hasattr(self.n8n_adapter, "create_credential"):
            logger.warning("n8n_adapter không có create_credential, bỏ qua.")
            return {}, []

        credential_mapping: dict[str, str] = {}
        created_asset_ids: list[str] = []

        for cred_type, data in grouped_creds.items():
            tenant_clean = str(context.tenant_id).replace("-", "_")
            safe_name = f"tenant_{tenant_clean}_{plugin_code_name}_{cred_type}"
            try:
                result = await self.n8n_adapter.create_credential(
                    credential_type=cred_type,
                    credential_name=safe_name,
                    data=data,
                )
                new_id = str(result.get("id", ""))
                if new_id:
                    credential_mapping[cred_type] = new_id
                    created_asset_ids.append(new_id)
                    self._credential_ids.append({"id": new_id, "name": safe_name})
                logger.info(
                    "Tạo n8n credential '%s' cho plugin %s tenant %s",
                    safe_name,
                    plugin_code_name,
                    context.tenant_id,
                )
            except Exception as e:
                logger.error("Không thể tạo credential '%s': %s", safe_name, e)

        return credential_mapping, created_asset_ids

    def _check_version_compatibility(self, manifest: PluginManifest) -> None:
        """
        Kiểm tra compatibility: proteus_os_min_version.
        Nếu không đáp ứng → raise PluginInstallError.
        """
        min_ver_str = manifest.compatibility.proteus_os_min_version
        current_ver_str = getattr(settings, "PROTEUS_VERSION", "1.0.0")
        try:
            min_ver = tuple(int(x) for x in min_ver_str.split(".")[:3])
            current_ver = tuple(int(x) for x in current_ver_str.split(".")[:3])
            if current_ver < min_ver:
                raise PluginInstallError(
                    f"Plugin yêu cầu Proteus OS ≥ {min_ver_str}, "
                    f"phiên bản hiện tại là {current_ver_str}."
                )
        except PluginInstallError:
            raise
        except Exception:
            # Version parsing error → bỏ qua check (không fail install)
            logger.warning(
                "Không thể kiểm tra version compatibility: %s vs %s",
                min_ver_str,
                current_ver_str,
            )

    def _log_step(
        self,
        step_name: str,
        status: str,
        message: str | None = None,
    ) -> None:
        """Ghi một bước vào _steps_log (in-memory) và in ra console."""
        now_iso = datetime.now(UTC).isoformat()

        # In log rõ ràng ra console
        emoji = "⏳"
        if status == "DONE":
            emoji = "✅"
        elif status == "FAILED":
            emoji = "❌"

        msg_suffix = f" - {message}" if message else ""
        logger.info(f"{emoji} [INSTALL] Bước {step_name.upper()}: {status}{msg_suffix}")

        # Cập nhật entry nếu cùng step_name
        for entry in self._steps_log:
            if entry["step"] == step_name:
                entry["status"] = status
                if message:
                    entry["message"] = message
                entry["at"] = now_iso
                return
        # Thêm mới
        self._steps_log.append(
            {
                "step": step_name,
                "status": status,
                "at": now_iso,
                "message": message,
            }
        )
        # In log rõ ràng ra console
        emoji = "⏳"
        if status == "DONE":
            emoji = "✅"
        elif status == "FAILED":
            emoji = "❌"

        msg_suffix = f" - {message}" if message else ""
        logger.info(f"{emoji} [INSTALL] Bước {step_name.upper()}: {status}{msg_suffix}")

    async def _persist_steps(
        self,
        context: TenantContext,
        plugin_id: uuid.UUID,
    ) -> None:
        """Lưu _steps_log hiện tại vào DB và commit ngay để status polling thấy được."""
        try:
            await self.plugin_repo.update_install_steps_log(
                tenant_id=context.tenant_id,
                plugin_id=plugin_id,
                steps_log=self._steps_log,
            )
            # Commit ngay để status endpoint thấy progress realtime
            await self.session.commit()
        except Exception as e:
            await self.session.rollback()
            logger.error("Không thể persist steps_log, session rolled back: %s", e)

    async def _rollback(
        self,
        completed_steps: list[str],
        context: TenantContext,
        plugin_code_name: str,
        manifest: PluginManifest,
        created_assets: dict[str, list[str]],
    ) -> None:
        """Thực hiện compensating transactions (kể cả asset tạo dở trước khi fail)."""
        logger.info("Bắt đầu rollback cài đặt plugin %s...", plugin_code_name)

        rollback_steps = list(completed_steps)
        if created_assets.get("metabase") and "metabase" not in rollback_steps:
            rollback_steps.append("metabase")
        if created_assets.get("n8n") and "n8n" not in rollback_steps:
            rollback_steps.append("n8n")

        for step in reversed(rollback_steps):
            try:
                if step == "events":
                    pass
                elif step == "keycloak":
                    if hasattr(self.keycloak_adapter, "delete_role"):
                        keycloak_realm = "proteus"
                        if self.tenant_repo:
                            tenant = await self.tenant_repo.get_by_id(context.tenant_id)
                            if tenant:
                                keycloak_realm = tenant.keycloak_realm

                        roles = created_assets.get("keycloak", [])
                        for role_name in reversed(roles):
                            await self.keycloak_adapter.delete_role(
                                realm=keycloak_realm,
                                role_name=role_name,
                            )
                    # Dọn DB roles đã tạo ở step 5 (chỉ những role mới tạo,
                    # không đụng role trùng tên có sẵn từ trước).
                    try:
                        role_repo = RoleRepository(self.session)
                        existing = {
                            r.name: r
                            for r in await role_repo.list_by_tenant(context.tenant_id)
                        }
                        for role_name in reversed(created_assets.get("db_roles", [])):
                            role = existing.get(role_name)
                            if role is not None:
                                await role_repo.delete_role(role.id, context.tenant_id)
                    except Exception as e:
                        logger.warning(
                            "Rollback không xóa được DB roles của %s: %s",
                            plugin_code_name,
                            e,
                        )
                elif step == "metabase":
                    if hasattr(self.metabase_adapter, "delete_dashboard"):
                        db_ids = created_assets.get("metabase", [])
                        for did in reversed(db_ids):
                            await self.metabase_adapter.delete_dashboard(did)
                elif step == "n8n":
                    if hasattr(self.n8n_adapter, "delete_workflow"):
                        wf_ids = created_assets.get("n8n", [])
                        for wid in reversed(wf_ids):
                            await self.n8n_adapter.delete_workflow(wid)
                elif step == "database":
                    if manifest.database and manifest.database.tables:
                        schema_name = f"tenant_{context.tenant_id}".replace("-", "_")
                        if not re.match(r"^[a-zA-Z0-9_]+$", schema_name):
                            continue
                        try:
                            await self.session.execute(
                                text(f'SET search_path TO "{schema_name}"')
                            )
                            for table in reversed(manifest.database.tables):
                                if not re.match(r"^[a-zA-Z0-9_]+$", table):
                                    continue
                                await self.session.execute(
                                    text(f'DROP TABLE IF EXISTS "{table}" CASCADE')
                                )
                        finally:
                            await self.session.execute(
                                text("SET search_path TO public")
                            )
                elif step == "credentials":
                    if hasattr(self.n8n_adapter, "delete_credential"):
                        creds_to_delete = getattr(
                            self, "_credential_ids", []
                        ) or created_assets.get("credentials", [])
                        for cred in creds_to_delete:
                            cid = cred["id"] if isinstance(cred, dict) else str(cred)
                            cname = (
                                cred.get("name", cid)
                                if isinstance(cred, dict)
                                else str(cred)
                            )
                            try:
                                await self.n8n_adapter.delete_credential(cid)
                                logger.info(
                                    "Rollback: Deleted n8n credential %s", cname
                                )
                            except Exception as e:
                                logger.error(
                                    "Rollback credential %s failed: %s", cid, e
                                )
            except Exception as e:
                logger.error(
                    "Rollback step %s thất bại cho plugin %s: %s",
                    step,
                    plugin_code_name,
                    e,
                )
        logger.info("Hoàn thành rollback cho %s.", plugin_code_name)
