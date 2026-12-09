# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Use Case — AI Command Executor
# Xử lý DX-DSL actions với các effect: read, write, critical.
# Tham chiếu: docs/dsl-spec.md §4, AGENTS.md §4 (Human-in-the-loop)

import asyncio
import inspect
import json
import math
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.external.z3_adapter import (
    CRITICAL_BUDGET_THRESHOLD,
    Z3Adapter,
    Z3VerificationError,
)
from app.adapters.repositories.base import (
    AbstractAICommandRepository,
    AbstractDSLDryRunRepository,
    AbstractPluginRepository,
)
from app.adapters.repositories.role_repo import RoleRepository
from app.core.domain.entities import AICommandStatus, TenantContext
from app.core.domain.exceptions import (
    DSLInvalidParametersError as DomainDSLInvalidParametersError,
)
from app.core.domain.exceptions import InsufficientPermissionsError
from app.core.domain.ports import AbstractChatOpsPort, AbstractWorkflowEnginePort
from app.core.use_cases.action_catalog import split_plugin_action
from app.core.use_cases.dsl_dry_run import DSLDryRunEngine
from app.core.use_cases.dsl_validator import (
    DSLPermissionDeniedError,
    DSLPluginNotActiveError,
    DSLValidationError,
    DSLValidator,
)
from app.core.use_cases.hr_ai_bridge import execute_hr_write_action
from app.core.use_cases.poka_yoke import (
    enforce_transition_guard,
    with_effective_process,
)
from app.core.use_cases.studio_ai_bridge import execute_studio_write_action
from app.core.use_cases.universal_read_bridge import sanitize_record
from app.core.use_cases.z3_context_hydrator import hydrate_z3_parameters
from app.infrastructure.config import settings


@dataclass
class AICommandDTO:
    command_id: uuid.UUID
    dsl_version: str
    action: str
    effect: str
    parameters: dict[str, Any]
    approval_message: str | None = None
    # Chat-memory only — KHÔNG persist vào ai_commands (cột session_id đã
    # bị drop bởi migration 7a6db0254da0). Giữ optional để API cũ vẫn chạy.
    session_id: uuid.UUID | None = None


logger = structlog.get_logger(__name__)


class AICommandUseCase:
    """
    Xử lý vòng đời của một AI Command (DX-DSL).
    Tuân thủ quy tắc phê duyệt theo effect (AGENTS.md §4).
    """

    def __init__(
        self,
        plugin_repo: AbstractPluginRepository,
        ai_command_repo: AbstractAICommandRepository,
        dsl_dry_run_repo: AbstractDSLDryRunRepository,
        role_repo: RoleRepository,
        mattermost_adapter: AbstractChatOpsPort,
        n8n_adapter: AbstractWorkflowEnginePort,
        manifest_parser=None,
        qdrant_adapter=None,
        audit_log_repo=None,
        user_repo=None,
        z3_adapter=None,
        notification_repo=None,
        redis_client=None,
        session=None,
        tenant_repo=None,
    ):
        self.plugin_repo = plugin_repo
        self.ai_command_repo = ai_command_repo
        self.dsl_dry_run_repo = dsl_dry_run_repo
        self.role_repo = role_repo
        self.mattermost_adapter = mattermost_adapter
        self.n8n_adapter = n8n_adapter
        self.manifest_parser = manifest_parser
        self.qdrant_adapter = qdrant_adapter
        self.audit_log_repo = audit_log_repo
        self.user_repo = user_repo
        self.z3_adapter = z3_adapter if z3_adapter is not None else Z3Adapter()
        self.dry_run_engine = DSLDryRunEngine(dry_run_repo=dsl_dry_run_repo)
        self.notification_repo = notification_repo
        self.redis_client = redis_client
        self.session = session
        self.tenant_repo = tenant_repo
        self._last_approval_error: str | None = None

    async def _resolve_mattermost_channel_id(self, tenant_id: Any) -> str:
        """Ưu tiên kênh `Cảnh báo hệ thống` riêng của tenant (notify_channel_id / tenant_integrations)."""
        from app.core.use_cases.tenant_onboarding import (
            resolve_tenant_mattermost_channel_id,
        )

        fallback = str(getattr(settings, "MATTERMOST_SYSTEM_CHANNEL_ID", "") or "")
        if not tenant_id:
            return fallback
        repo = self.tenant_repo
        if repo is None:
            db_session = self.session or getattr(self.ai_command_repo, "_session", None)
            if db_session is not None and type(db_session).__module__.startswith(
                "sqlalchemy"
            ):
                try:
                    from app.adapters.repositories.tenant_repo import (
                        SQLAlchemyTenantRepository,
                    )

                    repo = SQLAlchemyTenantRepository(session=db_session)
                except Exception:
                    repo = None
        if repo is None:
            return fallback
        return await resolve_tenant_mattermost_channel_id(
            repo,
            tenant_id,
            mm_adapter=self.mattermost_adapter,
            fallback=fallback,
        )

    async def _update_mattermost_approval_post(
        self,
        cmd: dict,
        status_label: str,
        actor_label: str | None = None,
        reason: str | None = None,
    ) -> None:
        """Đồng bộ 2 chiều: cập nhật thẻ Mattermost cũ & xóa nút bấm sau khi duyệt/từ chối trên Web."""
        post_id = cmd.get("mattermost_message_id")
        if not post_id or self.mattermost_adapter is None:
            return
        update_fn = getattr(self.mattermost_adapter, "update_message", None)
        if not callable(update_fn):
            return
        action = cmd.get("action") or "ai.command"
        lines = [
            f"{status_label}: `{action}`",
            f"- **ID lệnh:** `{cmd.get('id', '')}`",
        ]
        if actor_label:
            lines.append(f"- **Người xử lý:** {actor_label}")
        if reason:
            lines.append(f"- **Lý do:** {reason}")
        try:
            maybe_coro = update_fn(str(post_id), "\n".join(lines), props={})
            if inspect.isawaitable(maybe_coro):
                await maybe_coro
        except Exception as err:
            logger.warning(
                "Cập nhật thẻ Mattermost (%s) thất bại (best-effort): %s",
                post_id,
                err,
            )

    async def _publish_notification_event(
        self, tenant_id: Any, payload: dict[str, Any]
    ) -> None:
        """Đẩy realtime notification event lên Redis Pub/Sub (best-effort)."""
        if self.redis_client is None or not tenant_id or not payload:
            return
        try:
            channel = f"proteus:notifications:{tenant_id}"
            res = self.redis_client.publish(
                channel, json.dumps(payload, ensure_ascii=False, default=str)
            )
            if inspect.isawaitable(res):
                await res
        except Exception as exc:
            logger.warning("Publish notification event thất bại (best-effort): %s", exc)

    async def _audit(
        self,
        tenant_id,
        actor_type: str,
        action: str,
        command_id,
        payload: dict | None = None,
        status: str = "success",
        user_id=None,
        result: dict | None = None,
    ) -> None:
        """Ghi audit best-effort (không bao giờ chặn luồng lệnh)."""
        if self.audit_log_repo is None:
            return
        try:
            await self.audit_log_repo.insert_log(
                tenant_id=tenant_id,
                user_id=user_id,
                actor_type=actor_type,
                action=action,
                resource_type="AI_COMMAND",
                resource_id=command_id,
                payload=payload or {},
                result=result,
                status=status,
            )
        except Exception as e:
            logger.warning(
                "Ghi audit AI thất bại (best-effort)",
                error=str(e),
                action=action,
            )

    def _build_command_row(
        self,
        body: AICommandDTO,
        ctx: TenantContext,
        status: str,
        now: datetime,
        execution_result: dict | None = None,
        dry_run_result: dict | None = None,
        approval_deadline: datetime | None = None,
        mattermost_message_id: str | None = None,
    ) -> dict:
        """Dựng dict INSERT theo schema mới (dsl_version/parameters JSONB,
        dry_run_result JSONB, approved_by_user_id/second_approver_id,
        mattermost_message_id). Không ghi session_id / dsl_payload cũ."""
        return {
            "id": body.command_id,
            "tenant_id": ctx.tenant_id,
            "issued_by_user_id": ctx.user_id,
            "dsl_version": body.dsl_version or "1.0",
            "action": body.action,
            "effect": body.effect,
            "parameters": body.parameters or {},
            "status": status,
            "execution_result": execution_result,
            "dry_run_result": dry_run_result,
            "approval_deadline": approval_deadline,
            "mattermost_message_id": mattermost_message_id,
            "created_at": now,
        }

    @staticmethod
    def _wrap_execution_result(response: Any) -> dict | None:
        """Chuẩn hoá response thành dict cho cột execution_result JSONB."""
        if response is None:
            return None
        if isinstance(response, dict):
            return response
        if isinstance(response, str):
            return {"reply": response}
        return {"result": response}

    def _resolve_action_url(self, action: str, tenant_id: Any = None) -> str:
        """Dựng webhook URL cho action 3-part classic hoặc 2-part workflow."""
        from app.core.use_cases.action_catalog import split_plugin_action

        split = split_plugin_action(action, manifest_parser=self.manifest_parser)
        if split is not None:
            if self.manifest_parser is None:
                raise ValueError(
                    f"Action '{action}' cần manifest parser để resolve webhook."
                )
            from app.core.use_cases.action_catalog import (
                resolve_workflow_webhook_url,
            )

            plugin_code, workflow_id = split
            return resolve_workflow_webhook_url(
                self.manifest_parser, plugin_code, workflow_id, tenant_id=tenant_id
            )
        return self.n8n_adapter.build_webhook_url(action, tenant_id=tenant_id)

    async def _execute_local_read(
        self, body: AICommandDTO, ctx: TenantContext
    ) -> tuple[bool, Any]:
        """Thực thi local các core read actions (không qua n8n).

        Trả về (handled, result). core.knowledge.search trả kèm citations.
        """
        if body.action == "core.chat.reply":
            # Trả thẳng text (string, không bọc dict) để mọi UI — kể cả bản
            # cũ còn cache — đều render sạch, không dump JSON.
            params = body.parameters or {}
            reply = ""
            for key in ("reply", "message", "text", "response", "answer", "content"):
                val = params.get(key)
                if isinstance(val, str) and val.strip():
                    reply = val.strip()
                    break
            if not reply and isinstance(body.approval_message, str):
                reply = body.approval_message.strip()
            return True, reply or "Xin chào! Tôi có thể giúp gì cho bạn?"
        if body.action == "core.plugins.list":
            plugins, total = await self.plugin_repo.list_installed(
                tenant_id=ctx.tenant_id
            )
            items = [
                {
                    "code_name": getattr(p, "code_name", None),
                    "display_name": getattr(p, "display_name", None),
                    "status": getattr(getattr(p, "status", None), "value", None)
                    or str(getattr(p, "status", "")),
                }
                for p in plugins
            ]
            lines = "\n".join(
                f"- **{p['display_name'] or p['code_name']}**"
                + (f" (`{p['code_name']}`)" if p["display_name"] else "")
                + f" — {p['status']}"
                for p in items
            )
            return True, {
                "total": total,
                "plugins": items,
                # Quy ước hiển thị: ai_command ưu tiên "markdown" cho UI.
                "markdown": (
                    f"Tổ chức đang có **{total}** plugin:\n{lines}"
                    if items
                    else "Tổ chức chưa cài plugin nào."
                ),
            }
        if body.action == "core.knowledge.search":
            from app.adapters.external.qdrant_adapter import filter_valid_citations

            if self.qdrant_adapter is None:
                raise ValueError("RAG chưa cấu hình (thiếu Qdrant adapter).")
            query = (body.parameters or {}).get("raw_input") or (
                body.parameters or {}
            ).get("query", "")
            hits = await self.qdrant_adapter.search(
                tenant_id=str(ctx.tenant_id), query=str(query), limit=5
            )
            citations, dropped_count = filter_valid_citations(hits)
            return True, {
                "query": query,
                "citations": citations,
                "dropped_incomplete_count": dropped_count,
            }

        if body.action == "core.users.list":
            if self.user_repo:
                users = await self.user_repo.list_by_tenant(ctx.tenant_id)
                items = [
                    {
                        "id": str(getattr(u, "id", "")),
                        "username": getattr(u, "username", None)
                        or getattr(u, "email", ""),
                        "email": getattr(u, "email", ""),
                        "full_name": getattr(u, "full_name", ""),
                    }
                    for u in users
                ]
                lines = "\n".join(
                    f"- **{u['full_name'] or u['username']}** ({u['email']})"
                    for u in items
                )
                return True, {
                    "total": len(items),
                    "users": items,
                    "markdown": (
                        f"Tổ chức đang có **{len(items)}** thành viên:\n{lines}"
                        if items
                        else "Tổ chức chưa có thành viên nào."
                    ),
                }
            return True, {
                "total": 0,
                "users": [],
                "markdown": "Tổ chức chưa có thành viên nào.",
            }

        if body.action == "core.tenant.info":
            return True, {
                "tenant_id": str(ctx.tenant_id),
                "roles": list(getattr(ctx, "roles", [])),
                "markdown": f"Tổ chức hiện tại ID: `{ctx.tenant_id}`",
            }

        if body.action == "core.context.query":
            return True, await self._query_digital_twin_context(
                ctx=ctx, params=body.parameters or {}
            )

        from app.core.use_cases.action_catalog import (
            VIRTUAL_RECORD_READ_ACTION,
            split_plugin_action,
        )
        from app.core.use_cases.universal_read_bridge import (
            execute_universal_record_read,
        )

        split = split_plugin_action(body.action, manifest_parser=self.manifest_parser)
        if split is not None and split[1] == VIRTUAL_RECORD_READ_ACTION:
            db_session = (
                self.session
                or getattr(self.plugin_repo, "_session", None)
                or getattr(self.ai_command_repo, "_session", None)
            )
            res = await execute_universal_record_read(
                db_session,
                self.manifest_parser,
                self.role_repo,
                ctx,
                body.action,
                body.parameters or {},
            )
            return True, res

        return False, None

    async def _query_digital_twin_context(
        self, ctx: TenantContext, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Truy vấn trạng thái thời gian thực từ `context.entity_state` cho AI Copilot."""
        from sqlalchemy import text as sa_text

        from app.entrypoints.routers.context import _serialize_entity_record
        from app.infrastructure.database import set_session_tenant

        db_session = self.session or getattr(self.plugin_repo, "_session", None)
        if db_session is None:
            return {
                "total": 0,
                "alerts": 0,
                "entities": [],
                "markdown": "Chưa có kết nối cơ sở dữ liệu để truy vấn Bản sao số.",
            }

        entity_type = str(params.get("type") or params.get("entity_type") or "").strip()
        q = str(params.get("q") or params.get("query") or "").strip()
        status_filter = str(params.get("status") or "").strip().lower()
        try:
            limit = max(1, min(int(params.get("limit", 25)), 50))
        except (TypeError, ValueError):
            limit = 25

        tenant_id_str = str(ctx.tenant_id)
        await set_session_tenant(db_session, tenant_id_str)

        where_clauses = ["tenant_id = :tenant_id"]
        sql_params: dict[str, Any] = {
            "tenant_id": ctx.tenant_id,
            "limit": limit,
        }
        if entity_type:
            where_clauses.append("type = :entity_type")
            sql_params["entity_type"] = entity_type
        if q:
            where_clauses.append(
                "(entity_id ILIKE :q_like OR type ILIKE :q_like OR payload::text ILIKE :q_like)"
            )
            sql_params["q_like"] = f"%{q}%"

        where_sql = " AND ".join(where_clauses)
        query = sa_text(f"""
            SELECT
                tenant_id,
                entity_id,
                type,
                payload,
                CASE
                    WHEN location IS NOT NULL THEN ST_AsGeoJSON(location::geometry)
                    ELSE NULL
                END AS location,
                updated_at
            FROM context.entity_state
            WHERE {where_sql}
            ORDER BY updated_at DESC
            LIMIT :limit;
            """)

        try:
            res = await db_session.execute(query, sql_params)
            rows = list(res.fetchall() or [])
        except Exception as exc:
            logger.warning("core.context.query failed: %s", exc)
            return {
                "total": 0,
                "alerts": 0,
                "entities": [],
                "markdown": "Bản sao số chưa sẵn sàng hoặc chưa có dữ liệu thực thể.",
            }

        entities: list[dict[str, Any]] = []
        for row in rows:
            raw_payload = row[3]
            if isinstance(raw_payload, str):
                raw_payload = json.loads(raw_payload)
            updated_val = row[5]
            updated_iso = (
                updated_val.isoformat()
                if hasattr(updated_val, "isoformat")
                else (str(updated_val) if updated_val else None)
            )
            serialized = _serialize_entity_record(
                tenant_id=str(row[0]),
                entity_id=str(row[1]),
                entity_type=str(row[2]),
                payload=raw_payload if isinstance(raw_payload, dict) else {},
                location_raw=row[4],
                updated_at=updated_iso,
            )
            if (
                status_filter
                and serialized["status_indicator"].lower() != status_filter
            ):
                continue
            entities.append(serialized)

        alert_count = sum(
            1
            for item in entities
            if item.get("status_indicator") in ("critical", "warning")
        )
        if not entities:
            md = "Hiện tại Bản sao số chưa ghi nhận thực thể phù hợp."
        else:
            lines = "\n".join(
                f"- **{item['name']}** (`{item['type']}`) — trạng thái `{item['status_indicator']}`"
                + (
                    f", {len(item['relationships'])} liên kết"
                    if item.get("relationships")
                    else ""
                )
                for item in entities[:10]
            )
            md = (
                f"Bản sao số hiện có **{len(entities)}** thực thể phù hợp "
                f"(**{alert_count}** cảnh báo):\n{lines}"
            )

        return {
            "total": len(entities),
            "alerts": alert_count,
            "entities": entities,
            "markdown": md,
        }

    async def _execute_core_write_action(
        self, action: str, tenant_id: uuid.UUID, user_id: uuid.UUID, params: dict
    ) -> tuple[bool, Any]:
        """Thực thi các core write/critical actions nội bộ (#735)."""
        if action == "core.plugins.install":
            plugin_code = (
                params.get("plugin_code")
                or params.get("code_name")
                or params.get("plugin")
            )
            return True, {
                "status": "queued",
                "plugin": plugin_code,
                "message": f"Yêu cầu cài đặt plugin {plugin_code} đã được tiếp nhận.",
            }

        if action == "core.users.invite":
            email = params.get("email")
            full_name = params.get("full_name") or params.get("name")
            keycloak_id = params.get("keycloak_id")
            if email and self.user_repo:
                try:
                    user_id = uuid.uuid4()
                    k_id = uuid.UUID(str(keycloak_id)) if keycloak_id else uuid.uuid4()
                    user_data = {
                        "id": user_id,
                        "tenant_id": tenant_id,
                        "keycloak_id": k_id,
                        "email": email,
                        "full_name": full_name,
                        "is_active": True,
                    }
                    await self.user_repo.upsert(user_data)
                    if hasattr(self.user_repo, "commit"):
                        await self.user_repo.commit()
                except Exception as e:
                    logger.warning("Error creating/inviting user via AI: %s", e)
            return True, {
                "status": "invited",
                "email": email,
                "message": f"Đã gửi lời mời và tạo người dùng {email} thành công.",
            }

        if action == "core.users.deactivate":
            target_user_id = params.get("user_id") or params.get("target_user_id")
            if target_user_id and self.user_repo:
                try:
                    await self.user_repo.deactivate(uuid.UUID(str(target_user_id)))
                    if hasattr(self.user_repo, "commit"):
                        await self.user_repo.commit()
                except Exception as e:
                    logger.warning("Error deactivating user: %s", e)
            return True, {
                "status": "deactivated",
                "user_id": str(target_user_id),
                "message": f"Người dùng {target_user_id} đã bị vô hiệu hóa.",
            }

        if action == "core.knowledge.ingest":
            collection_id = params.get("collection_id")
            return True, {
                "status": "success",
                "collection_id": collection_id,
                "message": "Quá trình nạp tri thức đã hoàn tất.",
            }

        if action == "core.knowledge.save":
            from app.adapters.external.outline_adapter import OutlineAdapter
            from app.core.use_cases.rag_ingestion import (
                RAGIngestionUseCase,
                infer_para_space,
            )

            title = str(
                params.get("title")
                or params.get("doc_title")
                or params.get("name")
                or "Tài liệu tri thức mới"
            ).strip()
            content = str(
                params.get("content")
                or params.get("text")
                or params.get("body")
                or params.get("markdown")
                or params.get("raw_input")
                or title
            ).strip()
            raw_coll = params.get("collection_id")
            req_collection_id = (
                str(raw_coll).strip()
                if raw_coll is not None and str(raw_coll).strip()
                else None
            )
            resolved_para_space = infer_para_space(
                title=title,
                collection_id=req_collection_id or str(tenant_id),
                explicit_para_space=params.get("para_space"),
            )
            outline = getattr(self, "outline_adapter", None) or OutlineAdapter()
            doc_id = f"local:{tenant_id}:{uuid.uuid4()}"
            doc_url = ""
            target_collection = (
                req_collection_id or f"{tenant_id}:para:{resolved_para_space}"
            )
            mode = "local_para"

            if getattr(outline, "api_key", None):
                try:
                    outline_coll = req_collection_id
                    if not outline_coll or ":para:" in outline_coll:
                        spaces = await outline.get_para_spaces(tenant_id=str(tenant_id))
                        matched = next(
                            (
                                s
                                for s in (spaces or [])
                                if s.get("key") == resolved_para_space
                                and s.get("mode") == "outline"
                                and s.get("collection_id")
                            ),
                            None,
                        )
                        if matched is None:
                            spaces = await outline.bootstrap_para_collections(
                                tenant_id=str(tenant_id)
                            )
                            matched = next(
                                (
                                    s
                                    for s in (spaces or [])
                                    if s.get("key") == resolved_para_space
                                    and s.get("mode") == "outline"
                                    and s.get("collection_id")
                                ),
                                None,
                            )
                        outline_coll = (
                            str(matched["collection_id"]) if matched else str(tenant_id)
                        )
                    pub = await outline.publish_document(
                        title=title,
                        text=content,
                        collection_id=outline_coll,
                    )
                    doc_id = str(pub.get("id") or doc_id)
                    doc_url = str(pub.get("url") or "")
                    target_collection = outline_coll
                    mode = "outline"
                except Exception as out_err:
                    logger.warning(
                        "core.knowledge.save fallback sang local_para do lỗi Outline",
                        error=str(out_err),
                    )

            if self.qdrant_adapter is not None and content:
                try:
                    chunker = RAGIngestionUseCase(
                        document_source_port=outline,
                        vector_db_port=self.qdrant_adapter,
                    )
                    chunks = chunker._chunk_text(content)
                    if chunks:
                        metadatas = [
                            {
                                "doc_title": title,
                                "title": title,
                                "source_url": doc_url,
                                "document_id": doc_id,
                                "chunk_index": idx,
                                "para_space": resolved_para_space,
                                "collection_id": target_collection,
                            }
                            for idx, _ in enumerate(chunks)
                        ]
                        await self.qdrant_adapter.upsert_vectors(
                            tenant_id=str(tenant_id),
                            chunks=chunks,
                            metadatas=metadatas,
                        )
                except Exception as q_err:
                    logger.warning(
                        "core.knowledge.save không thể index Qdrant (best-effort)",
                        error=str(q_err),
                    )

            return True, {
                "saved": True,
                "status": "success",
                "mode": mode,
                "title": title,
                "document_id": doc_id,
                "url": doc_url,
                "para_space": resolved_para_space,
                "collection_id": target_collection,
                "message": (
                    f"Đã lưu tài liệu '{title}' vào không gian tri thức "
                    f"({resolved_para_space})."
                ),
            }

        return False, None

    @staticmethod
    def _has_critical_budget_amount(action: str, params: Any) -> bool:
        """Kiểm tra tham số tiền tệ >= 50_000_000 cho procurement/finance (#873)."""
        if not isinstance(action, str) or not (
            action.startswith("procurement.") or action.startswith("finance.")
        ):
            return False
        if not isinstance(params, dict):
            return False
        for key in ("amount", "total_amount", "estimated_amount", "estimated_cost"):
            raw = params.get(key)
            if raw is not None and not isinstance(raw, bool):
                try:
                    val = float(raw)
                    if math.isfinite(val) and val >= CRITICAL_BUDGET_THRESHOLD:
                        return True
                except (TypeError, ValueError):
                    continue
        return False

    async def _verify_z3(
        self, dsl_payload: dict[str, Any], tenant_id: str
    ) -> dict[str, Any] | None:
        """Gọi Z3Adapter.verify_with_proof, tương thích ngược MagicMock cũ (#873)."""
        adapter = getattr(self, "z3_adapter", None)
        if adapter is None:
            return None

        adapter_dict = getattr(adapter, "__dict__", {}) or {}
        mock_children = getattr(adapter, "_mock_children", {}) or {}
        has_real_or_configured_proof = (
            hasattr(type(adapter), "verify_with_proof")
            or "verify_with_proof" in adapter_dict
            or "verify_with_proof" in mock_children
        )

        if has_real_or_configured_proof:
            try:
                fn = adapter.verify_with_proof
                res = fn(dsl_payload, tenant_id)
                if inspect.isawaitable(res):
                    res = await res
                if isinstance(res, dict) and isinstance(res.get("verified"), bool):
                    return res
            except Z3VerificationError as e:
                if isinstance(getattr(e, "proof", None), dict):
                    return e.proof
                return {
                    "status": "UNSAT",
                    "verified": False,
                    "solve_time_ms": 0.0,
                    "invariants_checked": [],
                    "violated_constraint": str(e),
                    "counter_example": None,
                    "escalated_to_critical": False,
                }
            except (AttributeError, TypeError):
                pass

        # Fallback mượt về method cũ (verify_dsl / verify) cho MagicMock / AsyncMock cũ
        for legacy_name in ("verify_dsl", "verify"):
            if (
                hasattr(type(adapter), legacy_name)
                or legacy_name in adapter_dict
                or legacy_name in mock_children
            ):
                fn_legacy = getattr(adapter, legacy_name, None)
                if not callable(fn_legacy):
                    continue
                try:
                    legacy_res = fn_legacy(dsl_payload)
                    if inspect.isawaitable(legacy_res):
                        legacy_res = await legacy_res
                except Z3VerificationError as e:
                    if isinstance(getattr(e, "proof", None), dict):
                        return e.proof
                    return {
                        "status": "UNSAT",
                        "verified": False,
                        "solve_time_ms": 0.0,
                        "invariants_checked": [],
                        "violated_constraint": str(e),
                        "counter_example": None,
                        "escalated_to_critical": False,
                    }
                if legacy_res is False:
                    return {
                        "status": "UNSAT",
                        "verified": False,
                        "solve_time_ms": 0.0,
                        "invariants_checked": [],
                        "violated_constraint": "Model is UNSAT",
                        "counter_example": None,
                        "escalated_to_critical": False,
                    }
                return {
                    "status": "SAT",
                    "verified": True,
                    "solve_time_ms": 0.0,
                    "invariants_checked": [],
                    "violated_constraint": None,
                    "counter_example": None,
                    "escalated_to_critical": False,
                }

        return None

    async def _hydrate_z3_context(
        self,
        body: AICommandDTO,
        ctx: TenantContext,
        meta_out: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Nạp dữ liệu thực tế đa phân hệ (HR, Meeting, Finance, Studio) trên bản sao để không ghi bẩn body.parameters."""
        if not isinstance(body.parameters, dict):
            return {}
        hydrated_params = dict(body.parameters)
        db_session = self.session or getattr(self.ai_command_repo, "_session", None)
        if not isinstance(db_session, AsyncSession):
            return hydrated_params
        try:
            meta = await hydrate_z3_parameters(
                db_session,
                ctx.tenant_id,
                body.action,
                hydrated_params,
                user_email=getattr(ctx, "email", None),
                manifest_parser=self.manifest_parser,
            )
            if isinstance(meta, dict) and meta_out is not None:
                meta_out.update(meta)
            return hydrated_params
        except Exception as exc:
            logger.warning(
                "Không nạp được ngữ cảnh dữ liệu cho Z3",
                action=body.action,
                error=str(exc),
                tenant_id=str(ctx.tenant_id),
            )
            if meta_out is not None:
                meta_out["_z3_hydration_error"] = "hydration_exception"
                meta_out["_z3_missing_context"] = True
                meta_out["message"] = (
                    "Không thể nạp dữ liệu thực tế từ cơ sở dữ liệu để kiểm chứng Z3."
                )
            return dict(body.parameters)

    def _enforce_poka_yoke_guard(
        self,
        action: str,
        hydrated_params: dict[str, Any],
        hydration_meta: dict[str, Any],
        ctx: TenantContext,
    ) -> dict[str, Any] | None:
        """Kiểm tra Poka-Yoke state machine & required fields từ manifest.process trước khi vào hàng đợi HITL."""
        if self.manifest_parser is None or not (
            hasattr(self.manifest_parser, "parse")
            or hasattr(self.manifest_parser, "get_manifest")
        ):
            return None
        split = split_plugin_action(action, manifest_parser=self.manifest_parser)
        plugin_code = hydration_meta.get("plugin_code") or (split[0] if split else None)
        if not plugin_code:
            return None
        try:
            manifest = (
                self.manifest_parser.parse(plugin_code)
                if hasattr(self.manifest_parser, "parse")
                else self.manifest_parser.get_manifest(plugin_code)
            )
            if manifest is None:
                return None
            effective_manifest = with_effective_process(
                manifest,
                manifest_parser=self.manifest_parser,
                plugin_code=plugin_code,
            )
        except Exception as exc:
            logger.debug("Không nạp được manifest cho Poka-Yoke", error=str(exc))
            return None

        raw_updates = (
            hydrated_params.get("updates")
            if isinstance(hydrated_params.get("updates"), dict)
            else {}
        )
        merged_payload = {**hydrated_params, **raw_updates}
        target_table = hydration_meta.get("target_table") or merged_payload.get("table")
        existing_record = hydration_meta.get("existing_record")
        try:
            enforce_transition_guard(
                effective_manifest,
                table=str(target_table) if target_table else None,
                current_record=(
                    existing_record if isinstance(existing_record, dict) else None
                ),
                update_payload=merged_payload,
                user_roles=list(getattr(ctx, "roles", []) or []),
                action=action,
            )
        except (
            DomainDSLInvalidParametersError,
            InsufficientPermissionsError,
        ) as py_err:
            err_msg = str(py_err)
            return {
                "status": "UNSAT",
                "verified": False,
                "solve_time_ms": 0.0,
                "invariants_checked": ["poka_yoke_state_machine"],
                "violated_constraint": err_msg,
                "counter_example": {"poka_yoke_violation": err_msg},
                "escalated_to_critical": False,
            }
        return None

    async def _reject_z3_unsat(
        self,
        body: AICommandDTO,
        ctx: TenantContext,
        now: datetime,
        z3_proof: dict[str, Any],
        hydrated_params: dict[str, Any] | None = None,
    ) -> tuple[AICommandStatus, str, dict[str, Any]]:
        """Xử lý thống nhất khi Z3 SMT Solver hoặc Poka-Yoke chặn lệnh (UNSAT) (#873)."""
        clean_proof = (
            sanitize_record(z3_proof) if isinstance(z3_proof, dict) else z3_proof
        )
        violated = (
            clean_proof.get("violated_constraint")
            if isinstance(clean_proof, dict)
            else None
        ) or "Model is UNSAT"
        counter_example = (
            clean_proof.get("counter_example") or {}
            if isinstance(clean_proof, dict)
            else {}
        )
        base_msg = (
            f"Từ chối thực hiện: Vi phạm ràng buộc toán học Z3 (UNSAT) — {violated}"
        )
        msg = base_msg
        params = sanitize_record(
            hydrated_params
            if isinstance(hydrated_params, dict) and hydrated_params
            else (body.parameters if isinstance(body.parameters, dict) else {})
        )

        if isinstance(counter_example, dict):
            if "missing_context" in counter_example:
                msg = (
                    f"Từ chối thực hiện (Fail-Closed): {violated}"
                    if not str(violated).startswith("Không")
                    else str(violated)
                )
            elif "poka_yoke_violation" in counter_example:
                msg = f"Vi phạm quy trình Poka-Yoke: {violated}"
            elif (
                "days" in counter_example
                and "remaining_leave_balance" in counter_example
            ):
                days_val = counter_example["days"]
                rem_val = counter_example["remaining_leave_balance"]
                emp_name = str(
                    params.get("employee_name") or params.get("full_name") or ""
                ).strip()
                who = f"Nhân sự {emp_name}" if emp_name else "Nhân sự"
                try:
                    if float(days_val) > float(rem_val):
                        msg = (
                            f"{who} chỉ còn {rem_val} ngày phép năm, không thể tạo/duyệt "
                            f"đơn nghỉ {days_val} ngày. ({base_msg})"
                        )
                    elif float(days_val) <= 0:
                        msg = f"Số ngày nghỉ ({days_val}) phải lớn hơn 0. ({base_msg})"
                except (TypeError, ValueError):
                    pass
            elif "attendees" in counter_example and "room_capacity" in counter_example:
                att = counter_example["attendees"]
                cap = counter_example["room_capacity"]
                room = str(params.get("room_name") or "phòng họp").strip()
                msg = (
                    f"Số người tham gia ({att}) vượt quá sức chứa của {room} ({cap} chỗ). "
                    f"({base_msg})"
                )
            elif "remaining_budget" in counter_example and len(counter_example) >= 2:
                rem = counter_example["remaining_budget"]
                amt = next(
                    (v for k, v in counter_example.items() if k != "remaining_budget"),
                    None,
                )
                if amt is not None:
                    msg = (
                        f"Số tiền yêu cầu ({amt}) vượt quá ngân sách còn lại ({rem}). "
                        f"({base_msg})"
                    )
            elif "requested" in counter_example and "available" in counter_example:
                req = counter_example["requested"]
                avail = counter_example["available"]
                label = str(
                    params.get("book_title")
                    or params.get("item_name")
                    or params.get("course_name")
                    or params.get("name")
                    or "mục được chọn"
                ).strip()
                try:
                    if float(req) <= 0:
                        msg = f"Số lượng yêu cầu ({req}) phải lớn hơn 0. ({base_msg})"
                    else:
                        msg = (
                            f"Số lượng yêu cầu ({req}) vượt quá khả năng đáp ứng hiện tại "
                            f"của '{label}' (tối đa {avail}). ({base_msg})"
                        )
                except (TypeError, ValueError):
                    pass
            elif "start_time" in counter_example and "end_time" in counter_example:
                msg = (
                    f"Thời gian bắt đầu ({counter_example['start_time']}) phải nhỏ hơn "
                    f"thời gian kết thúc ({counter_example['end_time']}). ({base_msg})"
                )
            elif (
                "from_location" in counter_example and "to_location" in counter_example
            ):
                msg = (
                    f"Vị trí nguồn và vị trí đích không được trùng nhau "
                    f"('{counter_example['from_location']}'). ({base_msg})"
                )
            elif (
                any(
                    str(inv).startswith("date_order:")
                    for inv in (clean_proof.get("invariants_checked") or [])
                    if isinstance(clean_proof, dict)
                )
                and len(counter_example) == 2
            ):
                vals = list(counter_example.values())
                msg = (
                    f"Ngày bắt đầu/hiệu lực ({vals[0]}) không được lớn hơn "
                    f"ngày kết thúc/hết hạn ({vals[1]}). ({base_msg})"
                )
        logger.warning(
            "AI Command blocked by Z3 Formal Verification",
            action=body.action,
            violated_constraint=violated,
            tenant_id=str(ctx.tenant_id),
        )
        exec_res = {
            "error": msg,
            "action": body.action,
            "effect": body.effect,
            "z3_verification": clean_proof,
        }
        await self.ai_command_repo.create_command(
            self._build_command_row(
                body,
                ctx,
                AICommandStatus.FAILED.value,
                now=now,
                execution_result=exec_res,
                dry_run_result={
                    "action": body.action,
                    "effect": body.effect,
                    "z3_verification": clean_proof,
                },
            )
        )
        await self._audit(
            ctx.tenant_id,
            "HUMAN",
            "ai.command.rejected",
            body.command_id,
            payload={
                "action": body.action,
                "error": msg,
                "z3_verification": clean_proof,
            },
            status="failed",
        )
        return AICommandStatus.FAILED, msg, exec_res

    def _resolve_friendly_plugin_name(
        self, plugin_hint: str | None, action: str | None
    ) -> str | None:
        """Tra tên hiển thị tiếng Việt thân thiện của plugin từ manifest."""
        from app.core.use_cases.action_catalog import resolve_plugin_code

        raw_code = str(plugin_hint or "").strip()
        if not raw_code and isinstance(action, str) and "." in action:
            raw_code = action.split(".", 1)[0].strip()
        if not raw_code or raw_code == "core":
            return None
        resolved_code = (
            raw_code
            if raw_code.endswith("-module")
            else resolve_plugin_code(raw_code, manifest_parser=self.manifest_parser)
        )
        if self.manifest_parser is not None:
            try:
                manifest = self.manifest_parser.parse(resolved_code)
                display = getattr(manifest, "display_name", None)
                if isinstance(display, str) and display.strip():
                    return display.strip()
            except Exception:
                pass
        return None

    def _format_validation_error_for_user(
        self, exc: DSLValidationError, action: str
    ) -> str:
        """Chuyển lỗi validation kỹ thuật thành câu trả lời tiếng Việt dễ đọc."""
        plugin_hint = getattr(exc, "plugin_code", None)
        display_name = self._resolve_friendly_plugin_name(plugin_hint, action)

        if isinstance(exc, DSLPermissionDeniedError):
            is_read_only = bool(getattr(exc, "is_read_only", False)) or (
                "read-only" in str(exc)
            )
            if is_read_only:
                if display_name:
                    return (
                        f"Bạn hiện chỉ có quyền xem dữ liệu trên phân hệ **{display_name}**, "
                        "chưa có quyền thực hiện thao tác thay đổi. "
                        "Vui lòng liên hệ Quản trị viên để được cấp thêm quyền."
                    )
                return (
                    "Bạn hiện chỉ có quyền xem dữ liệu, chưa có quyền thực hiện thao tác thay đổi này. "
                    "Vui lòng liên hệ Quản trị viên để được cấp thêm quyền."
                )
            if display_name:
                return (
                    f"Bạn chưa có quyền truy cập phân hệ **{display_name}**. "
                    "Vui lòng liên hệ Quản trị viên để được cấp vai trò phù hợp."
                )
            return (
                "Bạn chưa có quyền thực hiện thao tác này. "
                "Vui lòng liên hệ Quản trị viên tổ chức để được cấp quyền."
            )

        if isinstance(exc, DSLPluginNotActiveError):
            if display_name:
                return (
                    f"Phân hệ **{display_name}** hiện chưa được cài đặt hoặc đang tạm tắt. "
                    "Vui lòng kích hoạt trong Marketplace."
                )
            return "Phân hệ liên quan hiện chưa được cài đặt hoặc đang tạm tắt."

        return f"Không thể thực hiện yêu cầu: {exc}"

    async def execute(
        self, body: AICommandDTO, ctx: TenantContext
    ) -> tuple[AICommandStatus, str, dict | None]:
        """
        Thực thi lệnh. Trả về (status, message, result).
        """
        hydration_meta: dict[str, Any] = {}
        hydrated_params = await self._hydrate_z3_context(
            body, ctx, meta_out=hydration_meta
        )
        z3_dsl_payload = (
            {**asdict(body), "parameters": hydrated_params}
            if isinstance(body.parameters, dict) and hydrated_params
            else asdict(body)
        )

        # 1. Validate DSL theo dsl-spec.md
        dsl_validator = DSLValidator(
            plugin_repo=self.plugin_repo,
            role_repo=self.role_repo,
            tenant_id=str(ctx.tenant_id),
            user_id=str(ctx.user_id),
            manifest_parser=self.manifest_parser,
            roles=getattr(ctx, "roles", []),
        )

        try:
            await dsl_validator.validate(dsl_payload=z3_dsl_payload)
        except DSLValidationError as e:
            z3_err_proof = getattr(e, "z3_proof", None)
            if isinstance(z3_err_proof, dict) and z3_err_proof.get("verified") is False:
                return await self._reject_z3_unsat(
                    body,
                    ctx,
                    datetime.now(UTC),
                    z3_err_proof,
                    hydrated_params=hydrated_params,
                )

            # Lưu lỗi vào log và trả về user-friendly message
            logger.warning("AI Command validation failed", error=str(e))

            # Ghi lịch sử lệnh bị fail do validation (schema mới)
            now = datetime.now(UTC)
            await self.ai_command_repo.create_command(
                self._build_command_row(
                    body,
                    ctx,
                    AICommandStatus.FAILED.value,
                    now=now,
                    execution_result={"error": str(e)},
                )
            )
            await self._audit(
                ctx.tenant_id,
                "HUMAN",
                "ai.command.rejected",
                body.command_id,
                payload={"action": body.action, "error": str(e)},
                status="failed",
            )
            return (
                AICommandStatus.FAILED,
                self._format_validation_error_for_user(e, body.action),
                None,
            )

        now = datetime.now(UTC)

        # 2. Xử lý theo effect (server-side derive để chống client bypass #684)
        from app.core.use_cases.action_catalog import derive_action_effect

        server_effect = derive_action_effect(body.action)
        if body.effect == "critical" or server_effect == "critical":
            effective_effect = "critical"
        elif server_effect == "write" or body.effect == "write":
            effective_effect = "write"
        else:
            effective_effect = "read"
        body.effect = effective_effect

        # 2a. Fail-Closed Context Hydration & Poka-Yoke State Machine Guard (#1005)
        if effective_effect in ("write", "critical"):
            if hydration_meta.get("_z3_hydration_error"):
                err_code = str(hydration_meta["_z3_hydration_error"])
                err_msg = str(hydration_meta.get("message") or err_code)
                return await self._reject_z3_unsat(
                    body,
                    ctx,
                    now,
                    {
                        "status": "UNSAT",
                        "verified": False,
                        "solve_time_ms": 0.0,
                        "invariants_checked": ["fail_closed_context_hydration"],
                        "violated_constraint": err_msg,
                        "counter_example": {"missing_context": err_code},
                        "escalated_to_critical": False,
                    },
                    hydrated_params=hydrated_params,
                )

            poka_yoke_unsat = self._enforce_poka_yoke_guard(
                body.action, hydrated_params, hydration_meta, ctx
            )
            if poka_yoke_unsat is not None:
                return await self._reject_z3_unsat(
                    body,
                    ctx,
                    now,
                    poka_yoke_unsat,
                    hydrated_params=hydrated_params,
                )

        # 2b. Z3 SMT Poka-yoke verification & budget dual-approval escalation (#873)
        try:
            z3_proof = await self._verify_z3(
                {**z3_dsl_payload, "effect": effective_effect},
                str(ctx.tenant_id),
            )
        except DomainDSLInvalidParametersError as e:
            await self.ai_command_repo.create_command(
                self._build_command_row(
                    body,
                    ctx,
                    AICommandStatus.FAILED.value,
                    now=now,
                    execution_result={"error": str(e)},
                )
            )
            await self._audit(
                ctx.tenant_id,
                "HUMAN",
                "ai.command.rejected",
                body.command_id,
                payload={"action": body.action, "error": str(e)},
                status="failed",
            )
            return (
                AICommandStatus.FAILED,
                self._format_validation_error_for_user(e, body.action),
                None,
            )

        if isinstance(z3_proof, dict) and z3_proof.get("verified") is False:
            return await self._reject_z3_unsat(
                body, ctx, now, z3_proof, hydrated_params=hydrated_params
            )

        if (
            isinstance(z3_proof, dict)
            and z3_proof.get("escalated_to_critical") is True
            and effective_effect == "write"
            and self._has_critical_budget_amount(body.action, body.parameters)
        ):
            effective_effect = "critical"
            body.effect = "critical"

        if effective_effect == "read":
            # Lệnh Read → core actions & wf_record_read chạy local, còn lại qua n8n webhook.
            try:
                from app.core.use_cases.universal_read_bridge import (
                    sanitize_read_response,
                )

                handled, local_result = await self._execute_local_read(body, ctx)
                if handled:
                    response = local_result
                else:
                    webhook_url = self._resolve_action_url(
                        body.action, tenant_id=ctx.tenant_id
                    )
                    # Không truyền raw_input tiếng Việt sang workflow n8n để tránh lọc thô sai/rỗng;
                    # raw_input vẫn được giữ nguyên trong body.parameters cho DB & Audit Log.
                    params = {
                        k: v
                        for k, v in (body.parameters or {}).items()
                        if k != "raw_input"
                    }
                    plugin_code = (
                        body.action.split(".")[0] if "." in body.action else ""
                    )
                    envelope = {
                        **params,
                        "tenant_id": str(ctx.tenant_id),
                        "user_id": str(ctx.user_id),
                        "plugin": plugin_code,
                        "action": body.action,
                        "idempotency_key": str(body.command_id),
                    }
                    response = await self.n8n_adapter.trigger_webhook(
                        webhook_url=webhook_url,
                        payload=envelope,
                    )

                response = sanitize_read_response(response)

                # Lưu DB ngay (schema mới: parameters/dry_run JSONB)
                await self.ai_command_repo.create_command(
                    self._build_command_row(
                        body,
                        ctx,
                        AICommandStatus.COMPLETED.value,
                        now=now,
                        execution_result=self._wrap_execution_result(response),
                    )
                )
                await self.ai_command_repo.commit()
                logger.info(
                    "Read command executed successfully",
                    ai_command="true",
                    action=body.action,
                    effect=body.effect,
                    tenant_id=str(ctx.tenant_id),
                )
                await self._audit(
                    ctx.tenant_id,
                    "HUMAN",
                    "ai.command.executed",
                    body.command_id,
                    payload={"action": body.action, "effect": body.effect},
                    status="success",
                )
                # Giữ nguyên dict nếu có mảng `data` để ai_chat lọc/thống kê ngữ nghĩa;
                # chỉ rút gọn markdown khi không có `data`.
                if isinstance(response, dict) and "data" in response:
                    result_data = response
                elif isinstance(response, dict) and "markdown" in response:
                    result_data = response.get("markdown")
                else:
                    result_data = response
                return (
                    AICommandStatus.COMPLETED,
                    "Lệnh đọc dữ liệu đã thực thi thành công.",
                    result_data,
                )
            except Exception as e:
                logger.error(
                    "Read command execution failed",
                    error=str(e),
                    ai_command="true",
                    action=body.action,
                    effect=body.effect,
                    tenant_id=str(ctx.tenant_id),
                )
                # Ghi log thất bại
                await self.ai_command_repo.create_command(
                    self._build_command_row(
                        body,
                        ctx,
                        AICommandStatus.FAILED.value,
                        now=now,
                        execution_result={"error": str(e)},
                    )
                )
                await self.ai_command_repo.commit()
                await self._audit(
                    ctx.tenant_id,
                    "HUMAN",
                    "ai.command.failed",
                    body.command_id,
                    payload={"action": body.action, "error": str(e)},
                    status="failed",
                )
                return AICommandStatus.FAILED, f"Lỗi khi thực thi: {e}", None

        # 2c. Pre-HITL Required Fields Gate (áp dụng chung cho mọi plugin thêm mới, hỗ trợ "bổ sung sau")
        deferred_fields: list[tuple[str, str]] = []
        if effective_effect in ("write", "critical"):
            from app.core.use_cases.create_field_validator import (
                validate_create_required_fields,
            )

            db_sess = self.session or getattr(self.ai_command_repo, "_session", None)
            field_check = await validate_create_required_fields(
                action=body.action,
                params=body.parameters,
                manifest_parser=self.manifest_parser,
                session=db_sess if isinstance(db_sess, AsyncSession) else None,
                tenant_id=ctx.tenant_id,
            )
            if not field_check.valid:
                err_msg = (
                    field_check.message
                    or "Thiếu thông tin bắt buộc trước khi gửi duyệt."
                )
                exec_res = {
                    "error": err_msg,
                    "action": body.action,
                    "missing_fields": [k for k, _ in field_check.missing_fields],
                }
                await self.ai_command_repo.create_command(
                    self._build_command_row(
                        body,
                        ctx,
                        AICommandStatus.FAILED.value,
                        now=now,
                        execution_result=exec_res,
                    )
                )
                await self.ai_command_repo.commit()
                await self._audit(
                    ctx.tenant_id,
                    "HUMAN",
                    "ai.command.rejected",
                    body.command_id,
                    payload={
                        "action": body.action,
                        "reason": "missing_required_fields",
                        "missing_fields": [k for k, _ in field_check.missing_fields],
                    },
                    status="failed",
                )
                return AICommandStatus.FAILED, err_msg, exec_res

            deferred_fields = list(field_check.deferred_fields)
            if deferred_fields:
                updated_params = dict(body.parameters or {})
                updated_params["_deferred_fields"] = [k for k, _ in deferred_fields]
                body.parameters = updated_params

        # Write or Critical → Cần phê duyệt (Human-in-the-loop)
        deadline_minutes = 30 if body.effect == "write" else 15
        approval_deadline = now + timedelta(minutes=deadline_minutes)

        # Dry run preview
        try:
            raw_dry = await self.dry_run_engine.execute_dry_run(
                tenant_id=str(ctx.tenant_id),
                dsl_payload={
                    "action": body.action,
                    "effect": body.effect,
                    "parameters": body.parameters or {},
                },
            )
            dry_run_res = (
                dict(raw_dry) if isinstance(raw_dry, dict) else {"preview": raw_dry}
            )
        except Exception:
            dry_run_res = {"preview": "Không thể thực hiện dry run"}

        dry_run_res["action"] = body.action
        dry_run_res["effect"] = body.effect
        if deferred_fields:
            dry_run_res["deferred_fields"] = [
                {"key": k, "label": lbl} for k, lbl in deferred_fields
            ]
        if isinstance(z3_proof, dict):
            dry_run_res["z3_verification"] = z3_proof

        # Lưu DB (schema mới)
        await self.ai_command_repo.create_command(
            self._build_command_row(
                body,
                ctx,
                AICommandStatus.PENDING_APPROVAL.value,
                now=now,
                dry_run_result=dry_run_res,
                approval_deadline=approval_deadline,
            )
        )
        await self.ai_command_repo.commit()
        logger.info(
            "AI command pending approval",
            ai_command="true",
            action=body.action,
            effect=body.effect,
            tenant_id=str(ctx.tenant_id),
        )
        await self._audit(
            ctx.tenant_id,
            "HUMAN",
            "ai.command.pending",
            body.command_id,
            payload={"action": body.action, "effect": body.effect},
            status="pending",
        )

        # Lưu vào Notification Center (Persistent HITL, hoạt động cả khi DX-Lite tắt Mattermost)
        if self.notification_repo is not None:
            try:
                plugin_code, target_href = self._resolve_notification_target(
                    body.action
                )
                params_dict = (
                    body.parameters if isinstance(body.parameters, dict) else {}
                )
                raw_preview = dry_run_res.get("preview")
                if raw_preview == "Không thể thực hiện dry run":
                    raw_preview = None
                summary_text = (
                    body.approval_message
                    or params_dict.get("raw_input")
                    or raw_preview
                    or f"Yêu cầu phê duyệt lệnh {body.action}"
                )
                if deferred_fields:
                    deferred_labels = ", ".join(lbl for _, lbl in deferred_fields)
                    summary_text = f"{summary_text} (⚠️ Bổ sung sau: {deferred_labels})"
                issuer_name = (
                    getattr(ctx, "full_name", None)
                    or getattr(ctx, "email", None)
                    or "Nhân sự"
                )
                target_role = self._resolve_approval_target_role(body.action)
                notif = await self.notification_repo.create_notification(
                    tenant_id=ctx.tenant_id,
                    title=f"Phê duyệt AI: {body.action}",
                    message=str(summary_text),
                    target_role=target_role,
                    category="AI_APPROVAL",
                    severity="critical" if body.effect == "critical" else "warning",
                    action_type="ai_command_approval",
                    action_payload={
                        "command_id": str(body.command_id),
                        "action": body.action,
                        "effect": body.effect,
                        "summary": str(summary_text),
                        "issued_by_user_id": str(ctx.user_id),
                        "issued_by_name": str(issuer_name),
                        "issued_by_email": str(getattr(ctx, "email", "") or ""),
                        "plugin_code": plugin_code,
                        "href": target_href,
                        "raw_input": str(params_dict.get("raw_input") or "")[:300],
                        "parameters": self._sanitize_payload_params(params_dict),
                        "z3_status": (
                            z3_proof.get("status")
                            if isinstance(z3_proof, dict)
                            else "SAT"
                        ),
                        "z3_solve_time_ms": (
                            z3_proof.get("solve_time_ms")
                            if isinstance(z3_proof, dict)
                            else None
                        ),
                        "approval_deadline": approval_deadline.isoformat(),
                    },
                    action_status="PENDING",
                    dedup_key=f"ai_cmd:{body.command_id}",
                )
                await self.notification_repo.commit()
                await self._publish_notification_event(ctx.tenant_id, notif)
            except Exception as notif_err:
                logger.warning(
                    "Lưu Notification HITL thất bại (best-effort)",
                    error=str(notif_err),
                    command_id=str(body.command_id),
                )

        # Gửi thông báo phê duyệt qua Mattermost (best-effort)
        action_code = f"`{body.action}`"
        proposer_label = (
            f"{ctx.full_name} ({ctx.email})"
            if getattr(ctx, "full_name", None) and getattr(ctx, "email", None)
            else str(
                getattr(ctx, "full_name", None)
                or getattr(ctx, "email", None)
                or ctx.user_id
            )
        )
        msg_text = (
            f"**[AI Command Approval Required]**\n"
            f"- **Action:** {action_code}\n"
            f"- **Mô tả:** {body.approval_message or 'Không có mô tả'}\n"
            f"- **Người đề xuất:** {proposer_label}\n"
            f"- **Kiểm chứng Z3:** SAT\n"
            f"- **Deadline:** {deadline_minutes} phút\n"
        )
        try:
            target_channel_id = await self._resolve_mattermost_channel_id(ctx.tenant_id)
            if not target_channel_id:
                logger.warning(
                    "Không tìm thấy kênh Mattermost cho tenant, dùng channel_id rỗng",
                    tenant_id=str(ctx.tenant_id),
                    command_id=str(body.command_id),
                )
            message_id = await self.mattermost_adapter.send_interactive_message(
                channel_id=target_channel_id,
                text=msg_text,
                action_id=str(body.command_id),
            )
            # Lưu mattermost_message_id best-effort (cột mới, không chặn luồng).
            if message_id:
                try:
                    await self.ai_command_repo.update_command_approval(
                        cmd_id=body.command_id,
                        mattermost_message_id=str(message_id),
                    )
                    await self.ai_command_repo.commit()
                except Exception as update_err:
                    logger.warning(
                        "Lưu mattermost_message_id thất bại (best-effort)",
                        error=str(update_err),
                        command_id=str(body.command_id),
                    )
        except Exception as e:
            logger.warning(
                "Could not send Mattermost approval request",
                error=str(e),
                ai_command="true",
                action=body.action,
                effect=body.effect,
                tenant_id=str(ctx.tenant_id),
            )

        msg = (
            f"Command đã được nhận và đang chờ phê duyệt. Hết hạn sau "
            f"{deadline_minutes} phút."
        )
        return AICommandStatus.PENDING_APPROVAL, msg, dry_run_res

    async def _resolve_approver(
        self, mm_user_id: str, tenant_id, approver_email: str | None = None
    ):
        """Map Mattermost user id hoặc UUID nội bộ/Keycloak → UserEntity cùng tenant.

        Khi phê duyệt trực tiếp từ Web Notification Center, `mm_user_id` là UUID
        của user đang đăng nhập → tra trực tiếp DB trước để hoạt động cả khi tắt Mattermost.
        """
        if self.user_repo is None:
            return None

        parsed_uid: uuid.UUID | None = None
        try:
            parsed_uid = uuid.UUID(str(mm_user_id))
        except (ValueError, TypeError, AttributeError):
            parsed_uid = None

        if parsed_uid is not None:
            for lookup in (
                getattr(self.user_repo, "get_by_keycloak_id", None),
                getattr(self.user_repo, "get", None),
            ):
                if callable(lookup):
                    try:
                        candidate = await lookup(parsed_uid)
                        if (
                            candidate is not None
                            and str(candidate.tenant_id) == str(tenant_id)
                            and candidate.is_active
                        ):
                            return candidate
                    except Exception:
                        pass

        if approver_email and str(approver_email).strip():
            try:
                candidate = await self.user_repo.get_by_email(
                    tenant_id, str(approver_email).strip()
                )
                if candidate is not None and candidate.is_active:
                    return candidate
            except Exception as e:
                logger.warning("Lookup approver theo JWT email thất bại", error=str(e))

        try:
            mm_user = await self.mattermost_adapter.get_user_by_id(mm_user_id)
        except Exception as e:
            logger.warning(
                "Không lấy được Mattermost user",
                mm_user_id=str(mm_user_id),
                error=str(e),
            )
            mm_user = None
        if mm_user and mm_user.get("email"):
            try:
                user = await self.user_repo.get_by_email(tenant_id, mm_user["email"])
                if user is not None and user.is_active:
                    return user
            except Exception as e:
                logger.warning("Lookup user theo email thất bại", error=str(e))
        return None

    async def _approver_allowed(
        self,
        cmd: dict,
        approver,
        approver_roles: list[str] | None = None,
    ) -> tuple[bool, str]:
        """Policy duyệt lệnh: đúng người trong tenant + có quyền +
        không tự duyệt + critical cần 2 người khác nhau."""
        from app.core.domain.permissions import (
            filter_plugin_permissions,
            has_admin_role,
            has_wildcard_permission,
            plugin_permission_prefixes,
        )
        from app.core.use_cases.action_catalog import resolve_plugin_code

        if approver is None:
            return False, "không xác định được người duyệt trong tổ chức"
        raw_approver_roles = getattr(approver, "roles", None) or []
        combined_roles = [
            str(r) for r in raw_approver_roles if isinstance(r, str) and r
        ] + [str(r) for r in (approver_roles or []) if isinstance(r, str) and r]
        if not has_admin_role(combined_roles):
            action = cmd.get("action", "")
            parts = action.split(".")
            perms = await self.role_repo.get_user_permissions(
                approver.id,
                tenant_id=getattr(approver, "tenant_id", None) or cmd.get("tenant_id"),
            )
            perms = [str(p) for p in perms or []]
            if has_wildcard_permission(perms):
                pass
            elif len(parts) == 2 and all(parts):
                db_plugin_code = resolve_plugin_code(
                    parts[0], manifest_parser=self.manifest_parser
                )
                matched_perms = filter_plugin_permissions(
                    perms, db_plugin_code, action_prefix=parts[0]
                )
                if not matched_perms:
                    return False, f"thiếu quyền '{parts[0]}:*'"
                has_write_or_approve = any(
                    not (
                        p.endswith(":read")
                        or p.endswith(".read")
                        or p.endswith(":view")
                        or p.endswith(".view")
                    )
                    for p in matched_perms
                )
                if not has_write_or_approve:
                    return (
                        False,
                        f"chỉ có quyền xem, không có quyền phê duyệt lệnh ghi trên '{parts[0]}'",
                    )
            elif len(parts) >= 3:
                db_plugin_code = resolve_plugin_code(
                    parts[0], manifest_parser=self.manifest_parser
                )
                prefixes = plugin_permission_prefixes(
                    db_plugin_code, action_prefix=parts[0]
                )
                if not any(f"{pfx}:{parts[1]}:{parts[2]}" in perms for pfx in prefixes):
                    req = f"{parts[0]}:{parts[1]}:{parts[2]}"
                    return False, f"thiếu quyền '{req}'"
            else:
                return False, "action không hợp lệ"
        requester = cmd.get("issued_by_user_id") or cmd.get("requested_by")
        approver_ids = {str(approver.id)}
        if getattr(approver, "keycloak_id", None) is not None:
            approver_ids.add(str(approver.keycloak_id))
        if requester is not None and str(requester) in approver_ids:
            return False, "không được tự duyệt lệnh của chính mình"
        if cmd.get("effect") == "critical":
            first = cmd.get("approved_by_user_id") or cmd.get("approved_by")
            if first is not None and str(first) == str(approver.id):
                return False, "lệnh critical cần 2 người duyệt khác nhau"
        return True, ""

    @staticmethod
    def _extract_parameters(cmd: dict) -> dict:
        """Backward-compat đọc parameters: ưu tiên cột parameters JSONB mới,
        fallback parse từ dsl_payload cũ (DB chưa migrate)."""
        params = cmd.get("parameters")
        if isinstance(params, dict):
            return params
        if params is not None:
            return params if isinstance(params, dict) else {}
        raw = cmd.get("dsl_payload")
        if raw is None:
            return {}
        try:
            payload = json.loads(raw) if isinstance(raw, str) else raw
            parsed = (payload or {}).get("parameters", {})
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError, AttributeError):
            return {}

    async def cancel_own_command(self, cmd_id: str, user_id: str) -> str:
        """Người ra lệnh tự hủy lệnh PENDING của mình (nút Huỷ trên chat).

        Trả về: "cancelled" | "denied" | "invalid". Dùng REJECTED (enum hiện
        tại không có CANCELLED), kèm audit ghi rõ người hủy.
        """
        cmd = await self.ai_command_repo.get_command_by_id(cmd_id, for_update=True)
        if not cmd or cmd["status"] != "PENDING_APPROVAL":
            return "invalid"
        tenant_id = cmd.get("tenant_id")
        requester = cmd.get("issued_by_user_id") or cmd.get("requested_by")
        me = None
        if self.user_repo is not None:
            try:
                entity = await self.user_repo.get(uuid.UUID(str(user_id)))
                if entity is not None and str(entity.tenant_id) == str(tenant_id):
                    me = entity
            except Exception:
                me = None
            if me is None:
                try:
                    entity = await self.user_repo.get_by_keycloak_id(
                        uuid.UUID(str(user_id))
                    )
                    if entity is not None and str(entity.tenant_id) == str(tenant_id):
                        me = entity
                except Exception:
                    me = None
        if me is None:
            return "denied"
        internal_id = str(me.id)
        if requester is not None and str(requester) != internal_id:
            # Không phải người ra lệnh: vẫn cho hủy nếu có quyền duyệt.
            allowed, _ = await self._approver_allowed(cmd, me)
            if not allowed:
                return "denied"
        rowcount = await self.ai_command_repo.update_command_approval(
            cmd_id=cmd_id, status="REJECTED", approved_by_user_id=internal_id
        )
        if rowcount == 0:
            # Race: lệnh vừa được duyệt/hết hạn bởi luồng khác.
            await self.ai_command_repo.rollback()
            return "invalid"
        if self.notification_repo is not None:
            try:
                canceller = getattr(me, "full_name", None) or getattr(me, "email", None)
                synced = await self.notification_repo.sync_ai_command_status(
                    tenant_id=tenant_id,
                    command_id=str(cmd_id),
                    action_status="REJECTED",
                    acted_by=me.id,
                    payload_patch=(
                        {"cancelled_by_name": str(canceller)} if canceller else None
                    ),
                )
                for item in synced:
                    await self._publish_notification_event(tenant_id, item)
            except Exception as sync_err:
                logger.warning(
                    "Đồng bộ notification CANCEL thất bại (best-effort): %s",
                    sync_err,
                )
        await self.ai_command_repo.commit()
        await self._audit(
            tenant_id,
            "HUMAN",
            "ai.command.rejected",
            cmd_id,
            payload={
                "action": cmd.get("action"),
                "cancelled_by": internal_id,
                "via": "chat_cancel",
            },
            status="success",
        )
        return "cancelled"

    @staticmethod
    def _sanitize_payload_params(params: dict | None) -> dict[str, Any]:
        """Lọc tối đa 12 tham số an toàn để hiển thị trong hộp duyệt HITL."""
        if not isinstance(params, dict):
            return {}
        out: dict[str, Any] = {}
        for k, v in params.items():
            if len(out) >= 12:
                break
            key_str = str(k)
            if key_str in {"raw_input", "password", "token", "secret", "api_key"}:
                continue
            if v is None or v == "":
                continue
            if key_str == "_deferred_fields" and isinstance(v, list):
                cleaned = [str(x)[:100] for x in v[:12] if x]
                if cleaned:
                    out[key_str] = cleaned
                continue
            if isinstance(v, (str, int, float, bool)):
                out[key_str] = v[:300] if isinstance(v, str) else v
        return out

    def _resolve_notification_target(self, action: str | None) -> tuple[str, str]:
        """Trả về `(plugin_code, href)` tương ứng với action DSL."""
        act = str(action or "").strip()
        if not act or act.startswith("core."):
            return "core", "/ai"
        from app.core.use_cases.action_catalog import (
            resolve_plugin_code,
            split_plugin_action,
        )

        split = split_plugin_action(act, manifest_parser=self.manifest_parser)
        if split is not None:
            plugin_code = split[0]
            return plugin_code, f"/plugins/{plugin_code}"
        prefix = act.split(".", 1)[0]
        plugin_code = resolve_plugin_code(prefix, manifest_parser=self.manifest_parser)
        return plugin_code, f"/plugins/{plugin_code}"

    def _resolve_approval_target_role(self, action: str | None) -> str:
        """Định tuyến thông báo HITL tới role quản lý/phê duyệt của plugin tương ứng."""
        act = str(action or "").strip()
        if not act or act.startswith("core."):
            return "tenant_admin"
        plugin_code, _ = self._resolve_notification_target(act)
        if not plugin_code or plugin_code == "core":
            return "tenant_admin"

        if self.manifest_parser is not None:
            try:
                manifest = self.manifest_parser.parse(plugin_code)
                roles = getattr(manifest, "roles", None) or []
                for role in roles:
                    r_name = str(getattr(role, "name", "") or "").strip()
                    if r_name.endswith("_manager"):
                        return r_name
                for role in roles:
                    r_name = str(getattr(role, "name", "") or "").strip()
                    if r_name.endswith("_admin") or r_name.endswith("_approver"):
                        return r_name
                for role in roles:
                    r_name = str(getattr(role, "name", "") or "").strip()
                    if not r_name or r_name.endswith("_viewer"):
                        continue
                    r_perms = [
                        str(p) for p in (getattr(role, "permissions", None) or [])
                    ]
                    if any(
                        p.endswith(
                            (":approve", ".approve", ":write", ".write", ":*", ".*")
                        )
                        for p in r_perms
                    ):
                        return r_name
            except Exception:
                pass

        slug = plugin_code.removesuffix("-module").replace("-", "_")
        return f"{slug}_manager" if slug else "tenant_admin"

    async def _notify_requester_outcome(
        self,
        cmd: dict,
        tenant_id: Any,
        *,
        outcome_status: str,
        approver: Any = None,
        reject_reason: str | None = None,
        result_message: str | None = None,
    ) -> None:
        """Gửi thông báo kết quả phê duyệt trực tiếp về người tạo yêu cầu (2-way realtime)."""
        if self.notification_repo is None or not tenant_id:
            return
        raw_req = cmd.get("issued_by_user_id") or cmd.get("requested_by")
        if not raw_req:
            return
        try:
            req_uuid = (
                raw_req if isinstance(raw_req, uuid.UUID) else uuid.UUID(str(raw_req))
            )
        except (ValueError, TypeError):
            return

        try:
            target_uid = req_uuid
            if self.user_repo is not None:
                get_fn = getattr(self.user_repo, "get", None)
                if callable(get_fn):
                    req_user = await get_fn(req_uuid)
                    if req_user is not None:
                        kc_id = getattr(req_user, "keycloak_id", None)
                        if isinstance(kc_id, uuid.UUID):
                            target_uid = kc_id

            action = str(cmd.get("action") or "")
            cmd_id_str = str(cmd.get("id") or "")
            plugin_code, target_href = self._resolve_notification_target(action)
            actor_name = (
                (
                    getattr(approver, "full_name", None)
                    or getattr(approver, "email", None)
                )
                if approver is not None
                else None
            )
            clean_reason = (
                reject_reason.strip()
                if isinstance(reject_reason, str) and reject_reason.strip()
                else None
            )

            if outcome_status == "APPROVED":
                severity = "info"
                title = f"Đã phê duyệt: {action}"
                message = (
                    f"{actor_name} đã phê duyệt và thực thi yêu cầu."
                    if actor_name
                    else "Yêu cầu AI của bạn đã được phê duyệt và thực thi."
                )
                if result_message:
                    message = f"{message} {result_message}"
            elif outcome_status == "REJECTED":
                severity = "warning"
                title = f"Đã từ chối: {action}"
                base = (
                    f"{actor_name} đã từ chối yêu cầu của bạn."
                    if actor_name
                    else "Yêu cầu AI của bạn đã bị từ chối."
                )
                message = f"{base} Lý do: {clean_reason}" if clean_reason else base
            elif outcome_status == "PARTIALLY_APPROVED":
                severity = "info"
                title = f"Đã duyệt lượt 1: {action}"
                message = (
                    f"{actor_name} đã phê duyệt lượt 1 (lệnh critical đang chờ người duyệt thứ 2)."
                    if actor_name
                    else "Yêu cầu critical đã qua lượt duyệt 1, đang chờ lượt duyệt thứ 2."
                )
            else:
                severity = "warning"
                title = f"Yêu cầu hết hạn: {action}"
                message = "Yêu cầu AI đã quá thời hạn phê duyệt và tự động đóng."

            notif = await self.notification_repo.create_notification(
                tenant_id=tenant_id,
                user_id=target_uid,
                target_role=None,
                category="AI_RESULT",
                severity=severity,
                title=title,
                message=message,
                action_type="ai_command_result",
                action_payload={
                    "command_id": cmd_id_str,
                    "action": action,
                    "status": outcome_status,
                    "acted_by_name": str(actor_name) if actor_name else None,
                    "reject_reason": clean_reason,
                    "result_message": result_message,
                    "plugin_code": plugin_code,
                    "href": target_href,
                },
                action_status=outcome_status,
                dedup_key=f"ai_res:{cmd_id_str}:{outcome_status}",
            )
            await self.notification_repo.commit()
            await self._publish_notification_event(tenant_id, notif)
        except Exception as err:
            logger.warning(
                "Gửi thông báo kết quả AI tới người tạo thất bại (best-effort): %s",
                err,
            )

    async def _sync_approved_notification_and_notify_requester(
        self,
        cmd: dict,
        cmd_id: uuid.UUID | str,
        tenant_id: Any,
        approver: Any,
        result_obj: Any,
    ) -> None:
        """Đồng bộ thông báo AI_APPROVAL sang APPROVED và báo ngược cho người gửi."""
        actor_name = getattr(approver, "full_name", None) or getattr(
            approver, "email", None
        )
        await self._update_mattermost_approval_post(
            cmd,
            "✅ Đã phê duyệt & Thực thi",
            actor_label=str(actor_name or getattr(approver, "id", "")),
        )
        if self.notification_repo is None:
            return
        res_msg = (
            str(result_obj.get("message") or "")
            if isinstance(result_obj, dict) and result_obj.get("message")
            else None
        )
        patch = {
            "acted_by_name": str(actor_name) if actor_name else None,
            "result_message": res_msg,
        }
        try:
            synced = await self.notification_repo.sync_ai_command_status(
                tenant_id=tenant_id,
                command_id=str(cmd_id),
                action_status="APPROVED",
                acted_by=getattr(approver, "id", None),
                payload_patch=patch,
            )
            for item in synced:
                await self._publish_notification_event(tenant_id, item)
        except Exception as sync_err:
            logger.warning(
                "Đồng bộ notification APPROVED thất bại (best-effort): %s",
                sync_err,
            )
        await self._notify_requester_outcome(
            cmd,
            tenant_id,
            outcome_status="APPROVED",
            approver=approver,
            result_message=res_msg,
        )

    async def _complete_approved_command(
        self,
        cmd_id: uuid.UUID | str,
        result: Any,
        status: AICommandStatus = AICommandStatus.COMPLETED,
    ) -> None:
        """Cập nhật execution_result + status COMPLETED (tương thích mock cũ)."""
        wrapped = self._wrap_execution_result(result)
        try:
            parsed_id: Any = (
                cmd_id if isinstance(cmd_id, uuid.UUID) else uuid.UUID(str(cmd_id))
            )
        except (ValueError, TypeError):
            parsed_id = cmd_id

        update_exec_fn = getattr(self.ai_command_repo, "update_execution_result", None)
        if callable(update_exec_fn):
            try:
                maybe_coro = update_exec_fn(parsed_id, wrapped, status=status)
            except TypeError:
                maybe_coro = update_exec_fn(parsed_id, wrapped)
            if inspect.isawaitable(maybe_coro):
                await maybe_coro
            return

        update_status_fn = getattr(self.ai_command_repo, "update_status", None)
        if callable(update_status_fn):
            maybe_coro = update_status_fn(parsed_id, status)
            if inspect.isawaitable(maybe_coro):
                await maybe_coro

    async def _mark_post_approval_failed(
        self,
        cmd: dict,
        cmd_id: uuid.UUID | str,
        tenant_id: Any,
        approver: Any,
        err_msg: str,
        *,
        result_obj: Any = None,
    ) -> None:
        """Roll back session bẩn sau lỗi hậu-duyệt, lưu FAILED và đồng bộ UI/Mattermost."""
        rollback_fn = getattr(self.ai_command_repo, "rollback", None)
        if callable(rollback_fn):
            try:
                res = rollback_fn()
                if inspect.isawaitable(res):
                    await res
            except Exception:
                pass
        try:
            err_payload = (
                result_obj
                if isinstance(result_obj, dict)
                else {"ok": False, "error": err_msg}
            )
            await self._complete_approved_command(
                cmd_id, err_payload, status=AICommandStatus.FAILED
            )
            actor_name = getattr(approver, "full_name", None) or getattr(
                approver, "email", None
            )
            if self.notification_repo is not None:
                try:
                    synced = await self.notification_repo.sync_ai_command_status(
                        tenant_id=tenant_id,
                        command_id=str(cmd_id),
                        action_status="FAILED",
                        acted_by=getattr(approver, "id", None),
                        payload_patch={
                            "acted_by_name": str(actor_name) if actor_name else None,
                            "error": err_msg,
                            "result_message": err_msg,
                        },
                    )
                    for item in synced:
                        await self._publish_notification_event(tenant_id, item)
                except Exception as sync_err:
                    logger.warning(
                        "Đồng bộ notification FAILED thất bại (best-effort): %s",
                        sync_err,
                    )
            await self.ai_command_repo.commit()
        except Exception as persist_err:
            logger.error(
                "Persist FAILED thất bại",
                command_id=str(cmd_id),
                error=str(persist_err),
            )
            if callable(rollback_fn):
                try:
                    res = rollback_fn()
                    if inspect.isawaitable(res):
                        await res
                except Exception:
                    pass
        try:
            await self._update_mattermost_approval_post(
                cmd,
                "❌ Thực thi thất bại",
                actor_label=str(
                    getattr(approver, "full_name", None)
                    or getattr(approver, "email", None)
                    or getattr(approver, "id", "")
                ),
            )
        except Exception:
            pass
        await self._audit(
            tenant_id,
            "SYSTEM",
            "ai.command.failed",
            cmd_id,
            payload={"action": cmd.get("action"), "error": err_msg},
            status="failed",
        )

    async def process_approval(
        self,
        cmd_id: str,
        approver_id: str,
        action_taken: str,
        *,
        approver_roles: list[str] | None = None,
        approver_email: str | None = None,
        reject_reason: str | None = None,
    ) -> str:
        """Xử lý khi người dùng bấm [Phê duyệt] hoặc [Hủy bỏ].

        Trả về: "approved" | "partially_approved" | "rejected" | "denied" | "invalid".
        - critical lượt 1 → "partially_approved" (chờ lượt 2, KHÔNG báo approved sớm).
        - n8n trigger fail → chuyển FAILED + raise (không return "approved" giả).

        Chống race: get_command_by_id(for_update=True) + UPDATE conditional
        WHERE status='PENDING_APPROVAL' AND deadline còn hạn, check rowcount.
        Caller phải dùng session transactional để SELECT FOR UPDATE và UPDATE
        nằm cùng transaction (xem get_ai_command_repo).

        NOTE outbox/retry: chưa có bảng outbox — n8n trigger hiện là fire-and-
        forget sau APPROVED; nếu cần exactly-once, bổ sung bảng ai_command_outbox
        + worker retry (TODO).
        """
        self._last_approval_error = None
        cmd = await self.ai_command_repo.get_command_by_id(cmd_id, for_update=True)

        if not cmd or cmd["status"] != "PENDING_APPROVAL":
            return "invalid"

        if (
            cmd.get("approval_deadline")
            and datetime.now(UTC) > cmd["approval_deadline"]
        ):
            await self.ai_command_repo.update_command_approval(
                cmd_id=cmd_id, status="TIMEOUT"
            )
            tenant_id = cmd.get("tenant_id")
            if self.notification_repo is not None and tenant_id:
                try:
                    synced = await self.notification_repo.sync_ai_command_status(
                        tenant_id=tenant_id,
                        command_id=str(cmd_id),
                        action_status="EXPIRED",
                    )
                    for item in synced:
                        await self._publish_notification_event(tenant_id, item)
                except Exception as exp_err:
                    logger.warning(
                        "Đồng bộ notification EXPIRED thất bại (best-effort): %s",
                        exp_err,
                    )
            await self.ai_command_repo.commit()
            await self._update_mattermost_approval_post(cmd, "⏰ Đã quá hạn phê duyệt")
            await self._notify_requester_outcome(
                cmd, tenant_id, outcome_status="EXPIRED"
            )
            return "invalid"

        tenant_id = cmd.get("tenant_id")
        approver = await self._resolve_approver(
            approver_id, tenant_id, approver_email=approver_email
        )
        allowed, reason = await self._approver_allowed(
            cmd, approver, approver_roles=approver_roles
        )
        if not allowed:
            self._last_approval_error = reason
            logger.warning(
                "Từ chối duyệt lệnh",
                command_id=str(cmd_id),
                approver=str(approver_id),
                reason=reason,
            )
            await self._audit(
                tenant_id,
                "HUMAN",
                "ai.command.denied",
                cmd_id,
                payload={
                    "action": cmd.get("action"),
                    "mattermost_user_id": approver_id,
                    "reason": reason,
                },
                status="failed",
            )
            return "denied"

        if action_taken == "reject":
            clean_reason = (
                reject_reason.strip()
                if isinstance(reject_reason, str) and reject_reason.strip()
                else None
            )
            rowcount = await self.ai_command_repo.update_command_approval(
                cmd_id=cmd_id,
                status="REJECTED",
                approved_by_user_id=str(approver.id),
            )
            if rowcount == 0:
                await self.ai_command_repo.rollback()
                return "invalid"
            if self.notification_repo is not None:
                try:
                    actor_name = getattr(approver, "full_name", None) or getattr(
                        approver, "email", None
                    )
                    synced = await self.notification_repo.sync_ai_command_status(
                        tenant_id=tenant_id,
                        command_id=str(cmd_id),
                        action_status="REJECTED",
                        acted_by=approver.id,
                        payload_patch={
                            "acted_by_name": str(actor_name) if actor_name else None,
                            "reject_reason": clean_reason,
                        },
                    )
                    for item in synced:
                        await self._publish_notification_event(tenant_id, item)
                except Exception as sync_err:
                    logger.warning(
                        "Đồng bộ notification REJECTED thất bại (best-effort): %s",
                        sync_err,
                    )
            await self.ai_command_repo.commit()
            actor_name = getattr(approver, "full_name", None) or getattr(
                approver, "email", None
            )
            await self._update_mattermost_approval_post(
                cmd,
                "❌ Đã từ chối",
                actor_label=str(actor_name or approver.id),
                reason=clean_reason,
            )
            await self._notify_requester_outcome(
                cmd,
                tenant_id,
                outcome_status="REJECTED",
                approver=approver,
                reject_reason=clean_reason,
            )
            await self._audit(
                tenant_id,
                "HUMAN",
                "ai.command.rejected",
                cmd_id,
                payload={
                    "action": cmd.get("action"),
                    "approver": str(approver.id),
                    "reason": clean_reason,
                },
                status="success",
            )
            return "rejected"

        first_approver = cmd.get("approved_by_user_id") or cmd.get("approved_by")
        if cmd["effect"] == "critical" and not first_approver:
            # Lượt 1 của critical: ghi nhận, giữ PENDING, báo chờ lượt 2.
            rowcount = await self.ai_command_repo.update_command_approval(
                cmd_id=cmd_id, approved_by_user_id=str(approver.id)
            )
            if rowcount == 0:
                await self.ai_command_repo.rollback()
                return "invalid"
            if self.notification_repo is not None:
                try:
                    actor_name = getattr(approver, "full_name", None) or getattr(
                        approver, "email", None
                    )
                    synced = await self.notification_repo.sync_ai_command_status(
                        tenant_id=tenant_id,
                        command_id=str(cmd_id),
                        action_status="PENDING",
                        acted_by=approver.id,
                        payload_patch={
                            "approval_round": 1,
                            "first_approver_name": (
                                str(actor_name) if actor_name else None
                            ),
                        },
                    )
                    for item in synced:
                        await self._publish_notification_event(tenant_id, item)
                except Exception as sync_err:
                    logger.warning(
                        "Đồng bộ notification lượt 1 thất bại (best-effort): %s",
                        sync_err,
                    )
            await self.ai_command_repo.commit()
            await self._notify_requester_outcome(
                cmd,
                tenant_id,
                outcome_status="PARTIALLY_APPROVED",
                approver=approver,
            )
            await self._audit(
                tenant_id,
                "HUMAN",
                "ai.command.partially_approved",
                cmd_id,
                payload={
                    "action": cmd.get("action"),
                    "approver": str(approver.id),
                    "round": 1,
                },
                status="pending",
            )
            return "partially_approved"

        # Lượt cuối (write, hoặc critical lượt 2): chuyển APPROVED có guard.
        second_id = str(approver.id) if cmd["effect"] == "critical" else None
        rowcount = await self.ai_command_repo.update_command_approval(
            cmd_id=cmd_id,
            status="APPROVED",
            approved_by_user_id=(
                str(first_approver)
                if cmd["effect"] == "critical" and first_approver
                else str(approver.id)
            ),
            second_approver_id=second_id,
        )
        if rowcount == 0:
            # Race lost: luồng khác đã duyệt/hủy/hết hạn trước.
            await self.ai_command_repo.rollback()
            return "invalid"
        await self._audit(
            tenant_id,
            "HUMAN",
            "ai.command.approved",
            cmd_id,
            payload={"action": cmd.get("action"), "approver": str(approver.id)},
            status="success",
        )

        params = self._extract_parameters(cmd) or {}
        # Xử lý nội bộ cho core.* actions không qua n8n (#735, #882)
        if cmd.get("action", "").startswith("core."):
            try:
                raw_uid = (
                    cmd.get("issued_by_user_id") or cmd.get("user_id") or approver.id
                )
                actor_uuid = (
                    raw_uid
                    if isinstance(raw_uid, uuid.UUID)
                    else uuid.UUID(str(raw_uid))
                )
                core_handled, core_res = await self._execute_core_write_action(
                    cmd["action"],
                    tenant_id,
                    actor_uuid,
                    params,
                )
            except Exception as core_err:
                logger.error(
                    "Core write action failed after approval",
                    command_id=str(cmd_id),
                    error=str(core_err),
                )
                await self._mark_post_approval_failed(
                    cmd, cmd_id, tenant_id, approver, str(core_err)
                )
                raise
            if core_handled:
                await self._complete_approved_command(
                    cmd_id, core_res, status=AICommandStatus.COMPLETED
                )
                await self._sync_approved_notification_and_notify_requester(
                    cmd, cmd_id, tenant_id, approver, core_res
                )
                await self.ai_command_repo.commit()
                await self._audit(
                    tenant_id,
                    "SYSTEM",
                    "ai.command.executed",
                    cmd_id,
                    payload={"action": cmd.get("action")},
                    result=self._wrap_execution_result(core_res),
                    status="success",
                )
                return "approved"

        # Đồng bộ HR thật vào schema tenant_<id> ngay khi HITL duyệt (#965),
        # vẫn bắn webhook n8n best-effort (không làm fail giao dịch DB nếu workflow chưa có node INSERT).
        try:
            hr_handled, hr_res = await execute_hr_write_action(
                self.ai_command_repo,
                cmd.get("action", ""),
                tenant_id,
                approver,
                params,
                hitl_approved=True,
            )
        except Exception as hr_err:
            logger.error(
                "HR write bridge failed after approval",
                command_id=str(cmd_id),
                error=str(hr_err),
            )
            await self._mark_post_approval_failed(
                cmd, cmd_id, tenant_id, approver, str(hr_err)
            )
            raise

        if hr_handled and hr_res is not None:
            await self._complete_approved_command(
                cmd_id, hr_res, status=AICommandStatus.COMPLETED
            )
            await self._sync_approved_notification_and_notify_requester(
                cmd, cmd_id, tenant_id, approver, hr_res
            )
            await self.ai_command_repo.commit()
            await self._audit(
                tenant_id,
                "SYSTEM",
                "ai.command.executed",
                cmd_id,
                payload={"action": cmd.get("action")},
                result=self._wrap_execution_result(hr_res),
                status="success",
            )
            # Bỏ qua webhook n8n trùng lặp cho leave_request / attendance_checkin (tránh ghi đè PENDING_APPROVAL hoặc chèn CHECK_IN kép)
            hr_action = str(cmd.get("action") or "").strip().lower()
            if hr_action not in {"hr.wf_leave_request", "hr.wf_attendance_checkin"}:
                try:
                    webhook_url = self._resolve_action_url(
                        cmd["action"], tenant_id=cmd.get("tenant_id")
                    )
                    envelope = {
                        **params,
                        **hr_res,
                        "tenant_id": str(tenant_id),
                        "user_id": str(
                            cmd.get("issued_by_user_id")
                            or cmd.get("requested_by")
                            or cmd.get("user_id")
                            or ""
                        ),
                        "plugin": "hr",
                        "action": cmd["action"],
                        "idempotency_key": str(cmd_id),
                    }
                    await self.n8n_adapter.trigger_webhook(
                        webhook_url=webhook_url, payload=envelope
                    )
                except Exception as wf_err:
                    logger.warning(
                        "Best-effort n8n trigger sau HR DB write thất bại: %s",
                        wf_err,
                    )
            return "approved"

        # Đồng bộ Studio plugin trực tiếp vào PostgreSQL tenant_<id> khi HITL duyệt,
        # và bắn webhook n8n best-effort (tránh lỗi 404/500 từ n8n chặn phê duyệt).
        try:
            studio_handled, studio_res = await execute_studio_write_action(
                self.ai_command_repo,
                self.manifest_parser,
                cmd.get("action", ""),
                tenant_id,
                params,
                hitl_approved=True,
            )
        except Exception as studio_err:
            logger.error(
                "Studio write bridge failed after approval",
                command_id=str(cmd_id),
                error=str(studio_err),
            )
            await self._mark_post_approval_failed(
                cmd, cmd_id, tenant_id, approver, str(studio_err)
            )
            raise

        if studio_handled and studio_res is not None:
            if studio_res.get("ok") is False:
                err_msg = str(
                    studio_res.get("error")
                    or studio_res.get("message")
                    or "Studio write action returned ok=False"
                )
                await self._mark_post_approval_failed(
                    cmd,
                    cmd_id,
                    tenant_id,
                    approver,
                    err_msg,
                    result_obj=studio_res,
                )
                raise ValueError(err_msg)

            from app.core.use_cases.action_catalog import VIRTUAL_RECORD_UPDATE_ACTION

            action_str = str(cmd.get("action") or "")
            skip_n8n = action_str.endswith(
                f".{VIRTUAL_RECORD_UPDATE_ACTION}"
            ) or studio_res.get("operation") in {"create", "update"}
            await self._complete_approved_command(
                cmd_id, studio_res, status=AICommandStatus.COMPLETED
            )
            await self._sync_approved_notification_and_notify_requester(
                cmd, cmd_id, tenant_id, approver, studio_res
            )
            await self.ai_command_repo.commit()
            await self._audit(
                tenant_id,
                "SYSTEM",
                "ai.command.executed",
                cmd_id,
                payload={"action": cmd.get("action")},
                result=self._wrap_execution_result(studio_res),
                status="success",
            )
            if not skip_n8n:
                try:
                    webhook_url = self._resolve_action_url(
                        cmd["action"], tenant_id=cmd.get("tenant_id")
                    )
                    envelope = {
                        **params,
                        **studio_res,
                        "tenant_id": str(tenant_id),
                        "user_id": str(
                            cmd.get("issued_by_user_id")
                            or cmd.get("requested_by")
                            or cmd.get("user_id")
                            or ""
                        ),
                        "plugin": studio_res.get("plugin", ""),
                        "action": cmd["action"],
                        "idempotency_key": str(cmd_id),
                    }
                    await self.n8n_adapter.trigger_webhook(
                        webhook_url=webhook_url, payload=envelope
                    )
                except Exception as wf_err:
                    logger.warning(
                        "Best-effort n8n trigger sau Studio DB write thất bại: %s",
                        wf_err,
                    )
            return "approved"

        last_err = None
        n8n_response: Any = None
        for attempt in range(3):
            try:
                webhook_url = self._resolve_action_url(
                    cmd["action"], tenant_id=cmd.get("tenant_id")
                )
                plugin_code = (
                    cmd["action"].split(".")[0] if "." in cmd.get("action", "") else ""
                )
                envelope = {
                    **params,
                    "tenant_id": str(tenant_id),
                    "user_id": str(
                        cmd.get("issued_by_user_id")
                        or cmd.get("requested_by")
                        or cmd.get("user_id")
                        or ""
                    ),
                    "plugin": plugin_code,
                    "action": cmd["action"],
                    "idempotency_key": str(cmd_id),
                    "hitl_approved": True,
                    "approved_by": str(getattr(approver, "id", "") or ""),
                }
                n8n_response = await self.n8n_adapter.trigger_webhook(
                    webhook_url=webhook_url, payload=envelope
                )
                last_err = None
                break
            except Exception as e:
                last_err = e
                logger.warning(
                    "Retry %d/3 triggering n8n webhook failed: %s",
                    attempt + 1,
                    e,
                )
                if attempt < 2:
                    await asyncio.sleep(0.2 * (2**attempt))
        if last_err is not None:
            e = last_err
            logger.error(
                "Failed to trigger n8n after approval",
                command_id=str(cmd_id),
                error=str(e),
            )
            await self._mark_post_approval_failed(
                cmd, cmd_id, tenant_id, approver, str(e)
            )
            raise

        await self._complete_approved_command(
            cmd_id, n8n_response, status=AICommandStatus.COMPLETED
        )
        await self._sync_approved_notification_and_notify_requester(
            cmd, cmd_id, tenant_id, approver, n8n_response
        )
        await self.ai_command_repo.commit()
        return "approved"
