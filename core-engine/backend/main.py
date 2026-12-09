# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Proteus OS — FastAPI Application Entry Point
# Kiến trúc: Hexagonal Architecture (Ports and Adapters)
# Tham chiếu: docs/architecture.md, docs/api-swagger.yaml

import asyncio
import logging
from contextlib import asynccontextmanager

import httpx
import redis.asyncio as aioredis
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from qdrant_client import AsyncQdrantClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text as sa_text
from starlette.middleware.base import BaseHTTPMiddleware

from app import __version__
from app.adapters.external.keycloak_adapter import KeycloakAdapter
from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.adapters.external.mattermost_adapter import MattermostAdapter
from app.adapters.external.metabase_adapter import MetabaseAdapter
from app.adapters.external.n8n_adapter import N8nAdapter
from app.adapters.external.outline_adapter import OutlineAdapter
from app.adapters.external.qdrant_adapter import QdrantAdapter
from app.adapters.external.redis_event_bus import RedisEventBusPublisher
from app.adapters.repositories.ai_command_repo import SQLAlchemyAICommandRepository
from app.adapters.repositories.audit_log_repo import SQLAlchemyAuditLogRepository
from app.adapters.repositories.hr_leave_repo import SQLAlchemyHRLeaveRepository
from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
from app.core.domain import exceptions as domain_exc
from app.core.use_cases.ai_timeout_worker import AITimeoutWorker
from app.core.use_cases.data_export import run_nightly_data_export
from app.core.use_cases.event_subscriber_worker import EventSubscriberWorker
from app.core.use_cases.plugin_cleanup_agent import PluginCleanupAgent
from app.core.use_cases.proactive_monitor import ProactiveMonitorAgent
from app.core.use_cases.rag_ingestion import RAGIngestionUseCase
from app.entrypoints.routers import (
    ai,
    audit_logs,
    auth,
    context,
    embed,
    export,
    health,
    keycloak_webhook,
    mattermost_webhook,
    notifications,
    onboarding,
    plugins,
    privacy,
    public_intake,
    roles,
    sla,
    tenants,
    users,
    web_push,
)
from app.infrastructure.config import settings
from app.infrastructure.database import (
    AsyncSessionLocal,
    current_tenant_id,
    set_session_tenant,
)
from app.infrastructure.logging_config import setup_logging
from app.infrastructure.rate_limiter import limiter

# ─── Setup logging TRƯỚC KHI làm bất cứ gì ───────────────────
setup_logging(level=settings.LOG_LEVEL)
logger = logging.getLogger(__name__)


def filter_dx_lite_plugins(
    plugin_names: list[str],
    dx_lite_mode: bool,
    allowlist_csv: str,
) -> list[str]:
    """Lọc danh sách plugin khi bật DX-Lite mode (bỏ qua thư mục bắt đầu bằng `_`)."""
    cleaned = [name for name in plugin_names if name and not name.startswith("_")]
    if not dx_lite_mode:
        return cleaned
    allowed = {p.strip() for p in (allowlist_csv or "").split(",") if p.strip()}
    if not allowed:
        return []
    return [name for name in cleaned if name in allowed]


# ─── Lifespan (thay thế deprecated @app.on_event) ─────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "Proteus OS Backend starting",
        extra={"environment": settings.ENVIRONMENT, "version": __version__},
    )
    # Khởi tạo các global clients
    app.state.http_client = httpx.AsyncClient(timeout=10.0)
    app.state.llm_http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(120.0, connect=10.0),
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
    )
    app.state.qdrant_client = AsyncQdrantClient(url=settings.QDRANT_URL)
    app.state.redis_event_bus = RedisEventBusPublisher()
    app.state.redis_client = aioredis.from_url(
        settings.REDIS_URL, decode_responses=True
    )

    # Khởi tạo scheduler
    scheduler = AsyncIOScheduler()
    app.state.scheduler = scheduler

    async def run_plugin_cleanup() -> None:
        """Plugin cleanup job với error handling và alerting."""
        try:
            async with AsyncSessionLocal() as session:
                await set_session_tenant(session, "__system__")
                plugin_repo = SQLAlchemyPluginRepository(session=session)
                agent = PluginCleanupAgent(
                    plugin_repo=plugin_repo,
                    manifest_parser=LocalManifestParser(),
                    n8n_adapter=N8nAdapter(client=app.state.http_client),
                    metabase_adapter=MetabaseAdapter(client=app.state.http_client),
                    keycloak_adapter=KeycloakAdapter(client=app.state.http_client),
                    mattermost_adapter=MattermostAdapter(client=app.state.http_client),
                    session=session,
                    event_bus=app.state.redis_event_bus,
                )
                await agent.run()
                logger.info("Plugin cleanup job completed successfully.")
        except Exception as e:
            logger.error(
                "Plugin cleanup job FAILED",
                extra={"error": str(e)},
                exc_info=True,
            )
            try:
                mm = MattermostAdapter(client=app.state.http_client)
                ch_id = settings.MATTERMOST_SYSTEM_CHANNEL_ID or "system-alerts"
                await mm.send_message(ch_id, f"🚨 Plugin Cleanup Job thất bại: `{e}`")
            except Exception:
                pass

    async def run_ai_timeout_worker() -> None:
        """AI timeout worker với error handling."""
        try:
            async with AsyncSessionLocal() as session:
                await set_session_tenant(session, "__system__")
                ai_command_repo = SQLAlchemyAICommandRepository(session=session)
                audit_log_repo = SQLAlchemyAuditLogRepository(session=session)
                mattermost_adapter = MattermostAdapter(client=app.state.http_client)
                worker = AITimeoutWorker(
                    ai_command_repo=ai_command_repo,
                    audit_log_repo=audit_log_repo,
                    mattermost_adapter=mattermost_adapter,
                )
                await worker.execute()
                logger.info("AI timeout worker completed successfully.")
        except Exception as e:
            logger.error(
                "AI timeout worker FAILED",
                extra={"error": str(e)},
                exc_info=True,
            )
            try:
                mm = MattermostAdapter(client=app.state.http_client)
                ch_id = settings.MATTERMOST_SYSTEM_CHANNEL_ID or "system-alerts"
                await mm.send_message(ch_id, f"🚨 AI timeout worker thất bại: `{e}`")
            except Exception:
                pass

    async def sync_marketplace_plugins() -> None:
        """Scan local plugins directory, validate manifest and upsert into DB."""
        try:
            from app.core.use_cases.manifest_validator import ManifestValidator

            parser = LocalManifestParser()
            validator = ManifestValidator()
            plugin_entries = parser.iter_plugin_dirs()
            if not plugin_entries:
                logger.warning(
                    "No plugin manifests found in %s or %s.",
                    parser.plugins_dir,
                    parser.runtime_plugins_dir,
                )
                return

            async with AsyncSessionLocal() as session:
                plugin_repo = SQLAlchemyPluginRepository(session=session)
                official_names = [
                    p.name for p, is_runtime in plugin_entries if not is_runtime
                ]
                allowed_official = set(
                    filter_dx_lite_plugins(
                        official_names,
                        settings.DX_LITE_MODE,
                        settings.DX_LITE_PLUGINS,
                    )
                )
                for plugin_path, is_runtime in plugin_entries:
                    if not is_runtime and plugin_path.name not in allowed_official:
                        continue
                    manifest_file = plugin_path / "manifest.yaml"
                    try:
                        with open(manifest_file, encoding="utf-8") as mf:
                            validator.validate_yaml_string(mf.read())
                        manifest = parser.parse(plugin_path.name)
                        raw_creds = []
                        for c in manifest.credentials_schema:
                            if hasattr(c, "model_dump"):
                                raw_creds.append(c.model_dump())
                            elif hasattr(c, "dict"):
                                raw_creds.append(c.dict())
                            elif isinstance(c, dict):
                                raw_creds.append(c)

                        await plugin_repo.upsert_from_manifest(
                            code_name=plugin_path.name,
                            display_name=manifest.display_name,
                            description=manifest.description,
                            version=manifest.version,
                            author=manifest.author,
                            license=manifest.license,
                            icon_url=manifest.icon_url,
                            manifest_url=f"file:///{plugin_path.name}/manifest.yaml",
                            is_official=manifest.is_official,
                            category=manifest.category,
                            tags=manifest.tags,
                            screenshots=manifest.screenshots,
                            long_description=manifest.long_description,
                            credentials_schema=raw_creds,
                            homepage_url=manifest.homepage_url,
                        )
                    except Exception as e:
                        logger.warning(
                            "Failed to sync plugin %s: %s", plugin_path.name, e
                        )

                await session.commit()
                logger.info("Marketplace plugins synced successfully.")
        except Exception as e:
            logger.error("Failed to sync marketplace plugins: %s", e, exc_info=True)

    # Sync Marketplace Plugins on Startup
    await sync_marketplace_plugins()

    async def run_proactive_monitor_scan() -> None:
        """Proactive Monitor: Quét và cảnh báo 30 phút/lần (bao gồm SLA Watchdog 9/9 plugin)."""
        try:
            async with AsyncSessionLocal() as session:
                await set_session_tenant(session, "__system__")
                from app.adapters.repositories.notification_repo import (
                    SQLAlchemyNotificationRepository,
                )
                from app.core.use_cases.sla_watchdog import SLAWatchdogUseCase

                plugin_repo = SQLAlchemyPluginRepository(session=session)
                ai_command_repo = SQLAlchemyAICommandRepository(session=session)
                hr_leave_repo = SQLAlchemyHRLeaveRepository(session=session)
                mattermost_adapter = MattermostAdapter(client=app.state.http_client)
                sla_watchdog = SLAWatchdogUseCase(
                    session=session,
                    plugin_repo=plugin_repo,
                    manifest_parser=LocalManifestParser(),
                    notification_repo=SQLAlchemyNotificationRepository(session=session),
                    mattermost_adapter=mattermost_adapter,
                    redis_client=getattr(app.state, "redis_client", None),
                )
                agent = ProactiveMonitorAgent(
                    plugin_repo=plugin_repo,
                    ai_command_repo=ai_command_repo,
                    hr_leave_repo=hr_leave_repo,
                    mattermost_adapter=mattermost_adapter,
                    sla_watchdog=sla_watchdog,
                )
                await agent.scan_and_alert_every_30m()
                await session.commit()
        except Exception as e:
            logger.error(
                "Proactive Monitor (Scan) FAILED",
                extra={"error": str(e)},
                exc_info=True,
            )

    async def run_proactive_monitor_morning() -> None:
        """Proactive Monitor: Báo cáo sáng 7:00 AM."""
        try:
            async with AsyncSessionLocal() as session:
                await set_session_tenant(session, "__system__")
                plugin_repo = SQLAlchemyPluginRepository(session=session)
                ai_command_repo = SQLAlchemyAICommandRepository(session=session)
                hr_leave_repo = SQLAlchemyHRLeaveRepository(session=session)
                mattermost_adapter = MattermostAdapter(client=app.state.http_client)
                agent = ProactiveMonitorAgent(
                    plugin_repo=plugin_repo,
                    ai_command_repo=ai_command_repo,
                    hr_leave_repo=hr_leave_repo,
                    mattermost_adapter=mattermost_adapter,
                )
                await agent.morning_report()
        except Exception as e:
            logger.error(
                "Proactive Monitor (Morning) FAILED",
                extra={"error": str(e)},
                exc_info=True,
            )

    async def run_rag_ingestion() -> None:
        """RAG: đồng bộ tài liệu Outline → Qdrant cho mọi tenant.

        Chạy nightly (2:00 AM). Bỏ qua an toàn nếu chưa cấu hình Outline
        để không spam lỗi khi triển khai không dùng Wiki.
        """
        if not settings.OUTLINE_API_KEY:
            logger.warning("Bỏ qua RAG ingestion: chưa cấu hình OUTLINE_API_KEY.")
            return
        qdrant_adapter = QdrantAdapter()
        try:
            async with AsyncSessionLocal() as session:
                rows = (
                    await session.execute(
                        sa_text("SELECT id FROM tenants WHERE deleted_at IS NULL")
                    )
                ).all()
            source = OutlineAdapter()
            use_case = RAGIngestionUseCase(
                document_source_port=source, vector_db_port=qdrant_adapter
            )
            for (tenant_id,) in rows:
                result = await use_case.execute(str(tenant_id))
                logger.info("RAG ingestion tenant %s: %s", tenant_id, result)
        except Exception as e:
            logger.error(
                "RAG ingestion FAILED",
                extra={"error": str(e)},
                exc_info=True,
            )
        finally:
            try:
                await qdrant_adapter.aclose()
            except Exception:
                pass

    async def run_knowledge_sync() -> None:
        """Đồng bộ tri thức từ nguồn ngoài (connector) vào Outline.

        Chạy nightly (3:00 AM), chỉ khi cấu hình KNOWLEDGE_SYNC_CONNECTOR.
        """
        connector_name = (settings.KNOWLEDGE_SYNC_CONNECTOR or "").strip()
        if not connector_name:
            return
        from app.adapters.external.knowledge_connectors import get_connector
        from app.core.use_cases.knowledge_sync import KnowledgeSyncUseCase

        connector_cls = get_connector(connector_name)
        if connector_cls is None:
            logger.warning("Knowledge connector '%s' không tồn tại.", connector_name)
            return
        try:
            connector = connector_cls()
            source = OutlineAdapter(client=app.state.http_client)
            use_case = KnowledgeSyncUseCase(connector=connector, document_source=source)
            result = await use_case.execute(
                config=(
                    {"url": settings.KNOWLEDGE_SYNC_URL}
                    if settings.KNOWLEDGE_SYNC_URL
                    else {}
                ),
                collection_id=settings.KNOWLEDGE_SYNC_COLLECTION_ID or None,
            )
            logger.info("Knowledge sync result: %s", result)
        except Exception as e:
            logger.error(
                "Knowledge sync FAILED", extra={"error": str(e)}, exc_info=True
            )

    # Chạy cleanup mỗi 10 phút
    scheduler.add_job(run_plugin_cleanup, "interval", minutes=10, id="plugin_cleanup")

    # Chạy timeout worker mỗi 5 phút
    scheduler.add_job(
        run_ai_timeout_worker, "interval", minutes=5, id="ai_timeout_worker"
    )
    # Chạy proactive monitor scan mỗi 30 phút
    scheduler.add_job(
        run_proactive_monitor_scan, "interval", minutes=30, id="proactive_monitor_scan"
    )
    # Chạy proactive monitor morning report lúc 7:00 AM
    scheduler.add_job(
        run_proactive_monitor_morning,
        "cron",
        hour=7,
        minute=0,
        id="proactive_monitor_morning",
    )
    # RAG ingestion: đồng bộ Outline -> Qdrant cho mọi tenant lúc 2:00 AM
    scheduler.add_job(
        run_rag_ingestion,
        "cron",
        hour=2,
        minute=0,
        id="rag_ingestion",
    )

    async def run_nightly_export() -> None:
        """Data Sovereignty: kết xuất snapshot JSON/CSV hằng đêm cho mọi tenant."""
        mm = MattermostAdapter(client=app.state.http_client)
        await run_nightly_data_export(
            session_factory=AsyncSessionLocal,
            mattermost_adapter=mm,
            export_dir=settings.EXPORT_DIR,
            formats=settings.export_formats_list,
            retention_days=settings.EXPORT_RETENTION_DAYS,
        )

    # Knowledge sync: nguồn ngoài -> Outline lúc 3:00 AM (nếu cấu hình)
    scheduler.add_job(
        run_knowledge_sync,
        "cron",
        hour=3,
        minute=0,
        id="knowledge_sync",
    )
    # Data Sovereignty: kết xuất snapshot định kỳ hằng đêm theo cấu hình
    scheduler.add_job(
        run_nightly_export,
        "cron",
        hour=settings.EXPORT_CRON_HOUR,
        minute=settings.EXPORT_CRON_MINUTE,
        id="nightly_data_export",
    )

    async def run_context_auto_sync_drain() -> None:
        """Tự động xả bảng context_outbox lên entity_state khi không chạy worker rời."""
        if not settings.CONTEXT_AUTO_SYNC_ENABLED or settings.LAYER3_ENABLED:
            return
        try:
            from app.workers.context_sync_worker import ContextSyncWorker

            worker = ContextSyncWorker(
                session_factory=AsyncSessionLocal,
                redis_client=getattr(app.state, "redis_client", None),
                http_client=getattr(app.state, "http_client", None),
                orion_optional=True,
            )
            await worker.process_batch()
        except Exception as exc:
            logger.warning("Context auto-sync drain skipped: %s", exc)

    async def run_startup_digital_twin_reconcile() -> None:
        """Đối soát trigger Outbox + backfill thực thể thật lúc backend khởi động."""
        if not settings.CONTEXT_AUTO_SYNC_ENABLED:
            return
        try:
            from app.core.use_cases.context_auto_sync import (
                reconcile_all_tenants_digital_twin,
            )

            stats = await reconcile_all_tenants_digital_twin(
                AsyncSessionLocal, LocalManifestParser()
            )
            await run_context_auto_sync_drain()
            logger.info("Digital Twin startup reconcile completed: %s", stats)
        except Exception as exc:
            logger.warning("Digital Twin startup reconcile skipped: %s", exc)

    async def run_startup_sla_scan() -> None:
        """Quét SLA Watchdog cho toàn bộ tenant ngay lúc backend khởi động."""
        try:
            async with AsyncSessionLocal() as session:
                await set_session_tenant(session, "__system__")
                from app.adapters.repositories.notification_repo import (
                    SQLAlchemyNotificationRepository,
                )
                from app.core.use_cases.sla_watchdog import SLAWatchdogUseCase

                sla_watchdog = SLAWatchdogUseCase(
                    session=session,
                    plugin_repo=SQLAlchemyPluginRepository(session=session),
                    manifest_parser=LocalManifestParser(),
                    notification_repo=SQLAlchemyNotificationRepository(session=session),
                    mattermost_adapter=MattermostAdapter(client=app.state.http_client),
                    redis_client=getattr(app.state, "redis_client", None),
                )
                stats = await sla_watchdog.scan_all_tenants()
                await session.commit()
                logger.info("SLA Watchdog startup scan completed: %s", stats)
        except Exception as exc:
            logger.warning("SLA Watchdog startup scan skipped: %s", exc)

    startup_sla_task = asyncio.create_task(run_startup_sla_scan())

    startup_twin_task: asyncio.Task | None = None
    if settings.CONTEXT_AUTO_SYNC_ENABLED:
        startup_twin_task = asyncio.create_task(run_startup_digital_twin_reconcile())
        scheduler.add_job(
            run_context_auto_sync_drain,
            "interval",
            seconds=max(2, settings.CONTEXT_AUTO_SYNC_INTERVAL_SECONDS),
            id="context_auto_sync",
            max_instances=1,
            coalesce=True,
        )

    if settings.MATTERMOST_MENTION_SYNC_ENABLED:
        from app.workers.mattermost_mention_worker import MattermostMentionWorker

        mention_worker = MattermostMentionWorker(
            session_factory=AsyncSessionLocal,
            redis_client=getattr(app.state, "redis_client", None),
        )

        async def run_mattermost_mention_sync() -> None:
            """Đồng bộ @username/@all/@channel từ Mattermost sang Thông báo."""
            try:
                await mention_worker.poll_once()
            except Exception as exc:
                logger.warning("Mattermost mention sync skipped: %s", exc)

        scheduler.add_job(
            run_mattermost_mention_sync,
            "interval",
            seconds=max(3, settings.MATTERMOST_MENTION_POLL_INTERVAL_SECONDS),
            id="mattermost_mention_sync",
            max_instances=1,
            coalesce=True,
        )

    scheduler.start()
    # Khởi động Event Subscriber Worker (Redis Pub/Sub)
    manifest_parser = LocalManifestParser()
    n8n_adapter = N8nAdapter(client=app.state.http_client)
    event_worker = EventSubscriberWorker(
        manifest_parser=manifest_parser, n8n_adapter=n8n_adapter
    )

    event_bus_task = asyncio.create_task(
        app.state.redis_event_bus.subscribe_and_listen(event_worker.handle_event)
    )

    web_push_task: asyncio.Task | None = None
    if settings.web_push_configured:
        from app.workers.web_push_worker import WebPushDispatcherWorker

        web_push_worker = WebPushDispatcherWorker(
            session_factory=AsyncSessionLocal,
            http_client=app.state.http_client,
        )
        web_push_task = asyncio.create_task(
            web_push_worker.run_forever(getattr(app.state, "redis_client", None))
        )

    logger.info(
        "Đã khởi động APScheduler, Plugin Cleanup Agent, AI Timeout Worker "
        "và Proactive Monitor Agent."
    )
    logger.info("Đã khởi động Event Subscriber Worker lắng nghe cross-plugin events.")

    # Load Python extensions for plugins
    from app.core.dynamic_loader import DynamicPluginLoader

    loader = DynamicPluginLoader(app)
    app.state.plugin_loader = loader
    loader.load_all_plugins()

    yield

    # Đóng kết nối
    scheduler.shutdown()
    if not startup_sla_task.done():
        startup_sla_task.cancel()
        try:
            await startup_sla_task
        except asyncio.CancelledError:
            pass
    if startup_twin_task is not None and not startup_twin_task.done():
        startup_twin_task.cancel()
        try:
            await startup_twin_task
        except asyncio.CancelledError:
            pass
    event_bus_task.cancel()
    try:
        await event_bus_task
    except asyncio.CancelledError:
        pass
    if web_push_task is not None and not web_push_task.done():
        web_push_task.cancel()
        try:
            await web_push_task
        except asyncio.CancelledError:
            pass

    await app.state.http_client.aclose()
    await app.state.llm_http_client.aclose()
    await app.state.qdrant_client.close()
    await app.state.redis_event_bus.aclose()
    await app.state.redis_client.aclose()
    logger.info("Proteus OS Backend shutting down")


# ─── FastAPI Application ──────────────────────────────────────
app = FastAPI(
    title="Proteus OS — Core Engine API",
    description=(
        "API trung tâm của nền tảng Proteus OS. "
        "Tham chiếu đầy đủ: docs/api-swagger.yaml"
    ),
    version=__version__,
    lifespan=lifespan,
    docs_url="/docs" if settings.ENVIRONMENT == "development" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT == "development" else None,
    openapi_url="/openapi.json" if settings.ENVIRONMENT != "production" else None,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ─── CORS ─────────────────────────────────────────────────────
# Chỉ cho phép Next.js BFF gọi vào, không cho phép browser gọi trực tiếp
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Tenant-ID"],
)


# ─── Tenant Context Middleware ────────────────────────────────
class TenantIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # C6: KHÔNG trust X-Tenant-ID chưa auth (client có thể spoof để qua
        # mặt RLS). Luôn default '' ở tầng middleware; tenant thật chỉ được
        # set SAU khi JWT verify trong get_current_tenant_context.
        token = current_tenant_id.set("")
        try:
            response = await call_next(request)
            return response
        finally:
            current_tenant_id.reset(token)


app.add_middleware(TenantIDMiddleware)


# ─── Exception Handlers ───────────────────────────────────────
@app.exception_handler(domain_exc.ProteusBaseException)
async def proteus_exception_handler(
    request: Request, exc: domain_exc.ProteusBaseException
):
    logger.warning(
        "Domain exception raised", extra={"error": str(exc), "path": request.url.path}
    )

    status_code = status.HTTP_400_BAD_REQUEST

    if isinstance(exc, domain_exc.TenantNotFoundError | domain_exc.PluginNotFoundError):
        status_code = status.HTTP_404_NOT_FOUND
    elif isinstance(
        exc,
        domain_exc.InsufficientPermissionsError | domain_exc.DSLPermissionDeniedError,
    ):
        status_code = status.HTTP_403_FORBIDDEN
    elif isinstance(
        exc, domain_exc.PluginAlreadyInstalledError | domain_exc.PathConflictError
    ):
        status_code = status.HTTP_409_CONFLICT

    return JSONResponse(
        status_code=status_code,
        content={"detail": exc.message},
    )


# ─── Routers ──────────────────────────────────────────────────
app.include_router(health.router, tags=["System"])
app.include_router(auth.router, prefix="/api/v1", tags=["Authentication"])
app.include_router(onboarding.router, prefix="/api/v1", tags=["Onboarding"])
app.include_router(plugins.router, prefix="/api/v1", tags=["Plugins"])
app.include_router(roles.router, prefix="/api/v1", tags=["Roles"])
app.include_router(ai.router, prefix="/api/v1", tags=["AI Orchestrator"])
app.include_router(tenants.router, prefix="/api/v1", tags=["Tenants"])
app.include_router(users.router, prefix="/api/v1", tags=["Users"])
app.include_router(mattermost_webhook.router, prefix="/api/v1")
app.include_router(keycloak_webhook.router, prefix="/api/v1")
app.include_router(embed.router, prefix="/api/v1", tags=["Embed"])
app.include_router(export.router, prefix="/api/v1", tags=["Data Sovereignty"])
app.include_router(context.router, prefix="/api/v1", tags=["Context & Realtime"])
app.include_router(public_intake.router, prefix="/api/v1", tags=["Public Intake"])
app.include_router(privacy.router, prefix="/api/v1", tags=["Privacy & Compliance"])
app.include_router(audit_logs.router, prefix="/api/v1", tags=["Audit & Compliance"])
app.include_router(notifications.router, prefix="/api/v1", tags=["Notifications"])
app.include_router(web_push.router, prefix="/api/v1", tags=["Notifications"])
app.include_router(sla.router, prefix="/api/v1", tags=["SLA Watchdog"])
