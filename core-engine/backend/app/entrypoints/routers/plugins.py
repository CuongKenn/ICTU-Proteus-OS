# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Entrypoint Router — Plugin Management
# Tham chiếu: docs/api-swagger.yaml /plugins/*

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from sqlalchemy.exc import IntegrityError

from app.adapters.external.local_manifest_parser import (
    LocalManifestParser,
    ManifestParserError,
)
from app.adapters.external.n8n_adapter import N8nAdapter, N8nAdapterError
from app.adapters.repositories.base import AbstractPluginRepository
from app.adapters.repositories.role_repo import RoleRepository
from app.core.domain.entities import CredentialInput, PluginStatus, TenantContext
from app.core.domain.permissions import can_access_plugin, has_admin_role
from app.core.domain.ports import AbstractLLMPort
from app.core.use_cases.plugin_credentials import ConfigurePluginCredentialsUseCase
from app.core.use_cases.plugin_install import PluginInstallUseCase
from app.core.use_cases.plugin_list import PluginListUseCase
from app.core.use_cases.plugin_toggle import PluginToggleError, PluginToggleUseCase
from app.core.use_cases.plugin_uninstall import (
    PluginUninstallError,
    PluginUninstallUseCase,
)
from app.core.use_cases.plugin_upgrade import PluginUpgradeError, PluginUpgradeUseCase
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_llm_port,
    get_plugin_action_use_case,
    get_plugin_credentials_use_case,
    get_plugin_list_use_case,
    get_plugin_records_use_case,
    get_plugin_repo,
    get_plugin_repo_write,
    get_plugin_toggle_use_case,
    get_plugin_uninstall_use_case,
    get_plugin_upgrade_use_case,
    get_role_repo,
    require_permission,
    require_plugin_studio_permission,
    require_studio_delete_permission,
)
from app.entrypoints.schemas.plugin import (
    CredentialFieldSchemaOut,
    InstallPluginRequest,
    InstallStatusResponse,
    InstallStepLog,
    PluginActionListResponse,
    PluginActionRequest,
    PluginActionResponse,
    PluginCredentialPayload,
    PluginDetailResponse,
    PluginListResponse,
    PluginResponse,
    PluginStudioPublishRequest,
    PluginStudioPublishResponse,
    PluginSynthesizeRequest,
    PluginUninstallRequest,
    RecordListResponse,
)
from app.infrastructure.rate_limiter import limiter

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/plugins")


def _entity_to_response(p) -> PluginResponse:
    """Helper: chuyển PluginEntity → PluginResponse (type-safe)."""
    return PluginResponse(
        id=p.id,
        code_name=p.code_name,
        display_name=p.display_name,
        description=p.description,
        version=p.version,
        author=p.author,
        icon_url=p.icon_url,
        homepage_url=p.homepage_url,
        category=p.category,
        tags=p.tags or [],
        is_official=p.is_official,
        download_count=p.download_count,
        published_at=p.published_at,
        status=p.status,
        installed_version=getattr(p, "installed_version", None),
        tables_count=p.tables_count,
        workflows_count=p.workflows_count,
        roles=p.roles or [],
        external_url=p.external_url,
        credentials_schema=[
            CredentialFieldSchemaOut(**c.model_dump())
            for c in (p.credentials_schema or [])
        ],
    )


def _entity_to_detail_response(p) -> PluginDetailResponse:
    """Helper: chuyển PluginEntity → PluginDetailResponse."""
    return PluginDetailResponse(
        id=p.id,
        code_name=p.code_name,
        display_name=p.display_name,
        description=p.description,
        version=p.version,
        author=p.author,
        icon_url=p.icon_url,
        homepage_url=p.homepage_url,
        category=p.category,
        tags=p.tags or [],
        is_official=p.is_official,
        download_count=p.download_count,
        published_at=p.published_at,
        status=p.status,
        installed_version=getattr(p, "installed_version", None),
        tables_count=p.tables_count,
        workflows_count=p.workflows_count,
        roles=p.roles or [],
        external_url=p.external_url,
        credentials_schema=[
            CredentialFieldSchemaOut(**c.model_dump())
            for c in (p.credentials_schema or [])
        ],
        screenshots=p.screenshots or [],
        long_description=p.long_description,
        license=p.license,
    )


# ─────────────────────────────────────────────────────────────
# LIST ENDPOINTS
# ─────────────────────────────────────────────────────────────


@router.get("", response_model=PluginListResponse, summary="Liệt kê Plugin Marketplace")
async def list_marketplace_plugins(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    category: str | None = Query(default=None, description="Filter theo category"),
    ctx: TenantContext = Depends(get_current_tenant_context),
    use_case: PluginListUseCase = Depends(get_plugin_list_use_case),
) -> PluginListResponse:
    """Lấy danh sách Plugin trên Marketplace (chưa cài hoặc đã cài)."""
    plugins, total = await use_case.list_marketplace(
        limit=limit, offset=offset, category=category
    )
    return PluginListResponse(
        items=[_entity_to_response(p) for p in plugins],
        total=total,
    )


@router.get(
    "/installed", response_model=PluginListResponse, summary="Liệt kê Plugin đã cài"
)
async def list_installed_plugins(
    include_inactive: bool = Query(
        default=False,
        description="Bao gồm cả plugin tạm dừng/đang cài/lỗi (không gồm DELETED)",
    ),
    ctx: TenantContext = Depends(get_current_tenant_context),
    use_case: PluginListUseCase = Depends(get_plugin_list_use_case),
) -> PluginListResponse:
    """Lấy danh sách Plugin đã cài của Tenant hiện tại."""
    plugins, total = await use_case.list_installed(
        tenant_id=ctx.tenant_id, include_inactive=include_inactive
    )
    return PluginListResponse(
        items=[_entity_to_response(p) for p in plugins],
        total=total,
    )


@router.get(
    "/{plugin_id}",
    response_model=PluginDetailResponse,
    summary="Xem chi tiết Plugin",
)
async def get_plugin_detail(
    plugin_id: uuid.UUID,
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: AbstractPluginRepository = Depends(get_plugin_repo),
) -> PluginDetailResponse:
    """Xem đầy đủ thông tin của một Plugin (screenshots, long_description, credentials_schema)."""
    plugin = await repo.get_by_id(plugin_id)
    if not plugin:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Plugin không tồn tại.",
        )
    return _entity_to_detail_response(plugin)


# ─────────────────────────────────────────────────────────────
# INSTALL ENDPOINTS
# ─────────────────────────────────────────────────────────────


async def _run_install_plugin_background(
    ctx: TenantContext,
    plugin_code_name: str,
    credentials: list[CredentialInput],
    app_state,
    install_task_id: uuid.UUID | None = None,
    plugin_id: uuid.UUID | None = None,
):
    from app.infrastructure.database import current_tenant_id as tenant_id_ctx

    # Set tenant_id contextvar để after_begin event listener cài RLS đúng
    tenant_id_ctx.set(str(ctx.tenant_id))
    logger.info(
        "[BG_TASK] _run_install_plugin_background STARTED: %s", plugin_code_name
    )

    from app.adapters.external.keycloak_adapter import KeycloakAdapter
    from app.adapters.external.local_manifest_parser import LocalManifestParser
    from app.adapters.external.mattermost_adapter import MattermostAdapter
    from app.adapters.external.metabase_adapter import MetabaseAdapter
    from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
    from app.adapters.repositories.tenant_repo import SQLAlchemyTenantRepository
    from app.infrastructure.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            repo = SQLAlchemyPluginRepository(session=session)
            tenant_repo = SQLAlchemyTenantRepository(session=session)
            use_case = PluginInstallUseCase(
                plugin_repo=repo,
                manifest_parser=LocalManifestParser(),
                n8n_adapter=N8nAdapter(client=app_state.http_client),
                metabase_adapter=MetabaseAdapter(client=app_state.http_client),
                keycloak_adapter=KeycloakAdapter(client=app_state.http_client),
                mattermost_adapter=MattermostAdapter(client=app_state.http_client),
                session=session,
                event_bus=getattr(app_state, "redis_event_bus", None),
                tenant_repo=tenant_repo,
            )
            await use_case.execute(
                context=ctx,
                plugin_code_name=plugin_code_name,
                credentials=credentials,
                install_task_id=install_task_id,
            )
        logger.info("[BG_TASK] COMPLETED: %s", plugin_code_name)
    except BaseException as e:
        logger.exception(
            "[BG_TASK] FAILED: %s — %s: %s",
            plugin_code_name,
            type(e).__name__,
            e,
        )
        await _mark_install_failed_if_stuck(ctx, plugin_id, install_task_id, e)


async def _mark_install_failed_if_stuck(
    ctx: TenantContext,
    plugin_id: uuid.UUID | None,
    install_task_id: uuid.UUID | None,
    error: BaseException,
) -> None:
    """Đảm bảo lỗi nền không để plugin kẹt INSTALLING (#682).

    Chỉ chuyển sang FAILED_DIRTY khi bản ghi vẫn INSTALLING và thuộc đúng
    task_id của request này (không đè lên cài đặt/trạng thái của request khác).
    """
    if plugin_id is None or install_task_id is None:
        return
    from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
    from app.infrastructure.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            repo = SQLAlchemyPluginRepository(session=session)
            found = await repo.get_installation_status_by_task_id(
                ctx.tenant_id, install_task_id
            )
            if found and found[0] == PluginStatus.INSTALLING:
                await repo.update_status(
                    ctx.tenant_id,
                    plugin_id,
                    PluginStatus.FAILED_DIRTY,
                    error_log=f"{type(error).__name__}: {error}"[:2000],
                )
                await session.commit()
    except Exception:  # noqa: BLE001 - không để lỗi dọn dẹp che lỗi gốc
        logger.exception("[BG_TASK] Không thể đặt FAILED_DIRTY cho %s", plugin_id)


async def _ensure_plugin_scope_access(
    ctx: TenantContext, role_repo: RoleRepository | None, plugin: Any
) -> None:
    """Chặn user không phải admin cài/quản lý plugin không liên quan tới vai trò của mình."""
    if has_admin_role(ctx.roles):
        return
    user_perms = (
        await role_repo.get_user_permissions(ctx.user_id, tenant_id=ctx.tenant_id)
        if role_repo is not None
        else []
    )
    plugin_roles = list(getattr(plugin, "roles", None) or [])
    if not plugin_roles and getattr(plugin, "code_name", None):
        try:
            manifest = LocalManifestParser().parse(plugin.code_name)
            plugin_roles = [r.name for r in (getattr(manifest, "roles", None) or [])]
        except Exception:
            plugin_roles = []
    if not can_access_plugin(ctx.roles, user_perms, plugin.code_name, plugin_roles):
        label = getattr(plugin, "display_name", None) or plugin.code_name
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Bạn chưa có vai trò phù hợp để cài đặt hoặc quản lý phân hệ '{label}'. "
                "Vui lòng liên hệ Quản trị viên tổ chức."
            ),
        )


@router.post(
    "/{plugin_id}/install",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Cài đặt Plugin",
)
async def install_plugin(
    request: Request,
    plugin_id: uuid.UUID,
    body: InstallPluginRequest = Body(default_factory=InstallPluginRequest),
    ctx: TenantContext = Depends(require_permission("plugins.install")),
    repo: AbstractPluginRepository = Depends(get_plugin_repo_write),
    role_repo: RoleRepository | None = Depends(get_role_repo),
) -> dict[str, Any]:
    """
    Khởi động quá trình cài đặt Plugin (async).
    Body JSON có thể chứa `credentials` nếu plugin yêu cầu.
    Credentials được forward sang n8n — không lưu vào DB Proteus.
    Trả về HTTP 202 Accepted — việc cài đặt chạy ngầm.
    """
    plugin = await repo.get_by_id(plugin_id)
    if not plugin:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Plugin không tồn tại.",
        )
    await _ensure_plugin_scope_access(ctx, role_repo, plugin)

    logger.info(
        "Plugin install requested",
        extra={
            "plugin_id": str(plugin_id),
            "plugin_code": plugin.code_name,
            "tenant_id": str(ctx.tenant_id),
            "user_id": str(ctx.user_id),
            "has_credentials": bool(body.credentials),
        },
    )

    # Convert schema → domain entity
    credential_inputs = [
        CredentialInput(
            key=c.key,
            value=c.value,
            credential_type_name=c.credential_type_name,
        )
        for c in (body.credentials or [])
    ]

    # Chặn double-install TRƯỚC khi upsert: nếu không, worker sẽ thấy INSTALLING
    # do chính request này tạo và tự từ chối → plugin kẹt INSTALLING (#682).
    current_status = await repo.get_installation_status(ctx.tenant_id, plugin_id)
    if current_status in (
        PluginStatus.ACTIVE,
        PluginStatus.INSTALLING,
        PluginStatus.UNINSTALLING,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Plugin đang ở trạng thái {current_status.value}, "
                "không thể cài đặt lại."
            ),
        )

    task_id = uuid.uuid4()

    # Persist task_id với trạng thái INSTALLING — commit ngay trong handler
    # để background task thấy ngay (tránh race condition)
    await repo.upsert_installation(
        ctx.tenant_id,
        plugin_id,
        PluginStatus.INSTALLING,
        install_task_id=task_id,
    )
    # get_plugin_repo_write dùng get_db_transactional — tự commit khi handler return.
    # Nhưng dùng asyncio.create_task() cần data đã committed trước khi task bắt đầu.
    # Nên force commit ngay ở đây thay vì chờ dependency cleanup.
    await repo._session.commit()

    # Dùng asyncio.create_task() thay vì BackgroundTasks để tránh bug:
    # FastAPI BackgroundTasks không chạy khi generator dependency (get_db_transactional)
    # cleanup raise exception sau yield.
    asyncio.get_event_loop().create_task(
        _run_install_plugin_background(
            ctx=ctx,
            plugin_code_name=plugin.code_name,
            credentials=credential_inputs,
            app_state=request.app.state,
            install_task_id=task_id,
            plugin_id=plugin_id,
        )
    )

    return {
        "message": "Plugin installation queued.",
        "plugin_id": str(plugin_id),
        "task_id": str(task_id),
        "status": "INSTALLING",
    }


@router.get(
    "/install/{task_id}/status",
    response_model=InstallStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Lấy trạng thái cài đặt Plugin",
)
async def get_install_status(
    task_id: str,
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: AbstractPluginRepository = Depends(get_plugin_repo),
) -> InstallStatusResponse:
    """
    Trả về trạng thái cài đặt thực tế từ DB (install_steps_log).
    Frontend dùng endpoint này để polling tiến trình cài đặt.
    """
    try:
        install_task_uuid = uuid.UUID(task_id)
    except ValueError as e:
        raise HTTPException(
            status_code=400, detail="Invalid task_id (must be a valid UUID)"
        ) from e

    result = await repo.get_installation_status_by_task_id(
        ctx.tenant_id, install_task_uuid
    )
    if result is None:
        raise HTTPException(
            status_code=404, detail="Plugin installation task not found for this tenant"
        )
    status_val, plugin_uuid = result

    # Lấy steps_log thực tế từ DB
    steps: list[InstallStepLog] = []
    if hasattr(repo, "get_install_steps_log"):
        raw_steps = await repo.get_install_steps_log(  # type: ignore
            ctx.tenant_id, plugin_uuid
        )
        steps = [
            InstallStepLog(
                step=s.get("step", ""),
                status=s.get("status", "PENDING"),
                at=s.get("at"),
                message=s.get("message"),
            )
            for s in raw_steps
        ]

    return InstallStatusResponse(
        overall_status=status_val.value,
        steps=steps,
        plugin_id=str(plugin_uuid),
    )


# ─────────────────────────────────────────────────────────────
# LIFECYCLE ENDPOINTS
# ─────────────────────────────────────────────────────────────


async def _run_uninstall_plugin_background(
    ctx: TenantContext,
    plugin_id: uuid.UUID,
    confirm_name: str,
    app_state,
):
    from app.infrastructure.database import current_tenant_id as tenant_id_ctx

    tenant_id_ctx.set(str(ctx.tenant_id))
    logger.info("[BG_TASK] _run_uninstall_plugin_background STARTED: %s", plugin_id)

    from app.adapters.external.keycloak_adapter import KeycloakAdapter
    from app.adapters.external.local_manifest_parser import LocalManifestParser
    from app.adapters.external.mattermost_adapter import MattermostAdapter
    from app.adapters.external.metabase_adapter import MetabaseAdapter
    from app.adapters.external.n8n_adapter import N8nAdapter
    from app.adapters.external.redis_event_bus import RedisEventBusPublisher
    from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
    from app.adapters.repositories.tenant_repo import SQLAlchemyTenantRepository
    from app.core.use_cases.plugin_uninstall import PluginUninstallUseCase
    from app.infrastructure.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            repo = SQLAlchemyPluginRepository(session=session)
            tenant_repo = SQLAlchemyTenantRepository(session=session)
            use_case = PluginUninstallUseCase(
                plugin_repo=repo,
                tenant_repo=tenant_repo,
                manifest_parser=LocalManifestParser(),
                n8n_adapter=N8nAdapter(client=app_state.http_client),
                metabase_adapter=MetabaseAdapter(client=app_state.http_client),
                keycloak_adapter=KeycloakAdapter(client=app_state.http_client),
                mattermost_adapter=MattermostAdapter(client=app_state.http_client),
                event_bus=app_state.redis_event_bus,
                session=session,
            )

            await use_case.uninstall_plugin(
                context=ctx,
                plugin_id=plugin_id,
                confirm_name=confirm_name,
            )

            logger.info("[BG_TASK] SUCCESS: %s", plugin_id)

    except BaseException as e:
        logger.exception("[BG_TASK] FAILED: %s", plugin_id)
        await _mark_uninstall_failed_if_stuck(ctx, plugin_id, e)


async def _mark_uninstall_failed_if_stuck(
    ctx: TenantContext,
    plugin_id: uuid.UUID | None,
    error: BaseException,
) -> None:
    """Đảm bảo lỗi nền không để plugin kẹt UNINSTALLING."""
    if plugin_id is None:
        return
    from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
    from app.infrastructure.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            repo = SQLAlchemyPluginRepository(session=session)
            curr = await repo.get_installation_status(ctx.tenant_id, plugin_id)
            if curr == PluginStatus.UNINSTALLING:
                await repo.update_status(
                    ctx.tenant_id,
                    plugin_id,
                    PluginStatus.FAILED_DIRTY,
                    error_log=f"Uninstall failed: {type(error).__name__}: {error}"[
                        :2000
                    ],
                )
                await session.commit()
    except Exception:
        logger.exception(
            "[BG_TASK] Không thể đặt FAILED_DIRTY cho uninstall %s", plugin_id
        )


@router.delete(
    "/{plugin_id}/uninstall",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Gỡ cài đặt Plugin",
)
async def uninstall_plugin(
    request: Request,
    plugin_id: uuid.UUID,
    body: PluginUninstallRequest,
    ctx: TenantContext = Depends(require_permission("plugins.uninstall")),
    repo: AbstractPluginRepository = Depends(get_plugin_repo_write),
    role_repo: RoleRepository | None = Depends(get_role_repo),
) -> dict[str, str]:
    """
    Gỡ cài đặt Plugin. Xóa các Workflow, Dashboard, DB Table liên quan.
    Yêu cầu xác nhận tên Plugin bằng `confirm_name`.
    """
    plugin = await repo.get_by_id(plugin_id)
    if not plugin:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Plugin không tồn tại.",
        )
    await _ensure_plugin_scope_access(ctx, role_repo, plugin)

    if body.confirm_name != plugin.code_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tên xác nhận không khớp với mã plugin (code_name).",
        )

    curr_status = await repo.get_installation_status(ctx.tenant_id, plugin_id)
    if curr_status is None or curr_status not in [
        PluginStatus.ACTIVE,
        PluginStatus.DISABLED,
        PluginStatus.FAILED_DIRTY,
    ]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Plugin chưa được cài đặt hoặc đang ở trạng thái không thể gỡ cài đặt.",
        )

    task_id = uuid.uuid4()

    await repo.upsert_installation(
        ctx.tenant_id,
        plugin_id,
        PluginStatus.UNINSTALLING,
        install_task_id=task_id,
    )
    await repo.update_install_steps_log(
        ctx.tenant_id,
        plugin_id,
        steps_log=[],
    )
    await repo._session.commit()

    import asyncio

    asyncio.get_event_loop().create_task(
        _run_uninstall_plugin_background(
            ctx=ctx,
            plugin_id=plugin_id,
            confirm_name=body.confirm_name,
            app_state=request.app.state,
        )
    )

    return {
        "message": "Plugin uninstallation queued.",
        "plugin_id": str(plugin_id),
        "task_id": str(task_id),
        "status": "UNINSTALLING",
    }


@router.post(
    "/{plugin_id}/disable",
    status_code=status.HTTP_200_OK,
    summary="Vô hiệu hóa Plugin",
)
async def disable_plugin(
    plugin_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("plugins.disable")),
    use_case: PluginToggleUseCase = Depends(get_plugin_toggle_use_case),
    role_repo: RoleRepository | None = Depends(get_role_repo),
) -> dict[str, str]:
    if not has_admin_role(ctx.roles):
        plugin = await use_case.plugin_repo.get_by_id(plugin_id)
        if plugin:
            await _ensure_plugin_scope_access(ctx, role_repo, plugin)
    try:
        await use_case.disable_plugin(context=ctx, plugin_id=plugin_id)
    except PluginToggleError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    return {"message": "Plugin đã được vô hiệu hóa."}


@router.post(
    "/{plugin_id}/enable",
    status_code=status.HTTP_200_OK,
    summary="Bật lại Plugin",
)
async def enable_plugin(
    plugin_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("plugins.enable")),
    use_case: PluginToggleUseCase = Depends(get_plugin_toggle_use_case),
    role_repo: RoleRepository | None = Depends(get_role_repo),
) -> dict[str, str]:
    if not has_admin_role(ctx.roles):
        plugin = await use_case.plugin_repo.get_by_id(plugin_id)
        if plugin:
            await _ensure_plugin_scope_access(ctx, role_repo, plugin)
    try:
        await use_case.enable_plugin(context=ctx, plugin_id=plugin_id)
    except PluginToggleError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    return {"message": "Plugin đã được bật lại."}


async def _run_upgrade_plugin_background(
    ctx,
    plugin_code_name: str,
    task_id,
    app_state,
    was_disabled: bool = False,
    plugin_id: uuid.UUID | None = None,
):
    """Chạy pipeline upgrade trong background (mirror install)."""
    from app.infrastructure.database import current_tenant_id as tenant_id_ctx

    tenant_id_ctx.set(str(ctx.tenant_id))
    logger.info(
        "[BG_TASK] _run_upgrade_plugin_background STARTED: %s", plugin_code_name
    )

    from app.adapters.external.keycloak_adapter import KeycloakAdapter
    from app.adapters.external.local_manifest_parser import LocalManifestParser
    from app.adapters.external.mattermost_adapter import MattermostAdapter
    from app.adapters.external.metabase_adapter import MetabaseAdapter
    from app.adapters.external.n8n_adapter import N8nAdapter
    from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
    from app.adapters.repositories.tenant_repo import SQLAlchemyTenantRepository
    from app.core.use_cases.plugin_upgrade import PluginUpgradeUseCase
    from app.infrastructure.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            repo = SQLAlchemyPluginRepository(session=session)
            tenant_repo = SQLAlchemyTenantRepository(session=session)
            use_case = PluginUpgradeUseCase(
                plugin_repo=repo,
                manifest_parser=LocalManifestParser(),
                n8n_adapter=N8nAdapter(client=app_state.http_client),
                metabase_adapter=MetabaseAdapter(client=app_state.http_client),
                keycloak_adapter=KeycloakAdapter(client=app_state.http_client),
                mattermost_adapter=MattermostAdapter(client=app_state.http_client),
                session=session,
                event_bus=app_state.redis_event_bus,
                tenant_repo=tenant_repo,
            )
            await use_case.run_upgrade(
                context=ctx,
                plugin_code_name=plugin_code_name,
                task_id=task_id,
                was_disabled=was_disabled,
            )
        logger.info("[BG_TASK] UPGRADE COMPLETED: %s", plugin_code_name)
    except BaseException as e:
        logger.exception("[BG_TASK] UPGRADE FAILED: %s", plugin_code_name)
        await _mark_upgrade_failed_if_stuck(ctx, plugin_id, task_id, e)


async def _mark_upgrade_failed_if_stuck(
    ctx: TenantContext,
    plugin_id: uuid.UUID | None,
    task_id: uuid.UUID | None,
    error: BaseException,
) -> None:
    """Đảm bảo lỗi nền không để plugin kẹt UPGRADING."""
    if plugin_id is None:
        return
    from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
    from app.infrastructure.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            repo = SQLAlchemyPluginRepository(session=session)
            curr = await repo.get_installation_status(ctx.tenant_id, plugin_id)
            if curr == PluginStatus.UPGRADING:
                await repo.update_status(
                    ctx.tenant_id,
                    plugin_id,
                    PluginStatus.FAILED_DIRTY,
                    error_log=f"Upgrade failed: {type(error).__name__}: {error}"[:2000],
                )
                await session.commit()
    except Exception:
        logger.exception(
            "[BG_TASK] Không thể đặt FAILED_DIRTY cho upgrade %s", plugin_id
        )


@router.post(
    "/{plugin_id}/upgrade",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Nâng cấp Plugin (async)",
)
async def upgrade_plugin(
    request: Request,
    plugin_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("plugins.upgrade")),
    use_case: PluginUpgradeUseCase = Depends(get_plugin_upgrade_use_case),
    role_repo: RoleRepository | None = Depends(get_role_repo),
) -> dict[str, Any]:
    """
    Validate + đánh dấu UPGRADING rồi chạy pipeline nền (202 Accepted).
    Poll tiến trình qua GET /plugins/upgrade/{task_id}/status.
    """
    from app.core.domain.entities import PluginStatus as _PluginStatus

    if not has_admin_role(ctx.roles):
        target_plugin = await use_case.plugin_repo.get_by_id(plugin_id)
        if target_plugin:
            await _ensure_plugin_scope_access(ctx, role_repo, target_plugin)

    try:
        plugin, from_version, to_version = await use_case.prepare_upgrade(
            context=ctx, plugin_id=plugin_id
        )
    except PluginUpgradeError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    current_inst_status = await use_case.plugin_repo.get_installation_status(
        ctx.tenant_id, plugin_id
    )
    was_disabled = current_inst_status == _PluginStatus.DISABLED

    task_id = uuid.uuid4()
    await use_case.plugin_repo.upsert_installation(
        tenant_id=ctx.tenant_id,
        plugin_id=plugin_id,
        status=_PluginStatus.UPGRADING,
        installed_version=from_version,
    )
    await use_case.plugin_repo.set_upgrade_task_id(ctx.tenant_id, plugin_id, task_id)
    await use_case.plugin_repo.update_install_steps_log(
        ctx.tenant_id,
        plugin_id,
        [
            {
                "step": "queued",
                "status": "DONE",
                "at": datetime.now(UTC).isoformat(),
                "message": f"Upgrade {from_version} → {to_version}",
            }
        ],
    )
    # Commit ngay trên đúng transactional session của use_case để background task thấy state mới.
    if hasattr(use_case.plugin_repo, "_session"):
        await use_case.plugin_repo._session.commit()

    asyncio.get_event_loop().create_task(
        _run_upgrade_plugin_background(
            ctx=ctx,
            plugin_code_name=plugin.code_name,
            task_id=task_id,
            app_state=request.app.state,
            was_disabled=was_disabled,
            plugin_id=plugin_id,
        )
    )

    return {
        "message": "Plugin upgrade queued.",
        "plugin_id": str(plugin_id),
        "task_id": str(task_id),
        "status": "UPGRADING",
        "from_version": from_version,
        "to_version": to_version,
    }


@router.get(
    "/upgrade/{task_id}/status",
    response_model=InstallStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Lấy trạng thái nâng cấp Plugin",
)
async def get_upgrade_status(
    task_id: str,
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: AbstractPluginRepository = Depends(get_plugin_repo),
) -> InstallStatusResponse:
    """
    Trả về trạng thái upgrade thực tế từ DB. Frontend poll endpoint này
    (giống install status) cho tới khi UPGRADING → ACTIVE/FAILED_DIRTY.
    """
    try:
        task_uuid = uuid.UUID(task_id)
    except ValueError as e:
        raise HTTPException(
            status_code=400, detail="Invalid task_id (must be a valid UUID)"
        ) from e

    result = await repo.get_upgrade_status_by_task_id(ctx.tenant_id, task_uuid)
    if result is None:
        raise HTTPException(
            status_code=404, detail="Plugin upgrade task not found for this tenant"
        )
    status_val, plugin_uuid = result

    steps: list[InstallStepLog] = []
    if hasattr(repo, "get_install_steps_log"):
        raw_steps = await repo.get_install_steps_log(  # type: ignore
            ctx.tenant_id, plugin_uuid
        )
        steps = [
            InstallStepLog(
                step=s.get("step", ""),
                status=s.get("status", "PENDING"),
                at=s.get("at"),
                message=s.get("message"),
            )
            for s in (raw_steps or [])
        ]

    return InstallStatusResponse(
        overall_status=status_val.value,
        steps=steps,
        plugin_id=str(plugin_uuid),
    )


# ─────────────────────────────────────────────────────────────
# GENERIC ACTION DISPATCHER (UI → n8n, giữ isolation plugin)
# ─────────────────────────────────────────────────────────────


@router.get(
    "/{code}/actions",
    response_model=PluginActionListResponse,
    summary="Liệt kê webhook actions của Plugin",
)
async def list_plugin_actions(
    code: str,
    ctx: TenantContext = Depends(get_current_tenant_context),
    use_case=Depends(get_plugin_action_use_case),
) -> PluginActionListResponse:
    """
    Trả về các workflow `trigger='webhook'` trong manifest để Micro-UI
    render nút động — plugin có N workflow cũng không cần thêm endpoint.
    Cron/manual không xuất hiện ở đây (chạy theo lịch hoặc bởi admin/AI).
    """
    try:
        actions = await use_case.list_actions(ctx=ctx, plugin_code=code)
        return PluginActionListResponse(plugin=code, actions=actions)
    except ManifestParserError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e


@router.post(
    "/{code}/actions/{action}",
    response_model=PluginActionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Dispatch 1 plugin action tới n8n webhook",
)
async def dispatch_plugin_action(
    code: str,
    action: str,
    body: PluginActionRequest = Body(default_factory=PluginActionRequest),
    ctx: TenantContext = Depends(get_current_tenant_context),
    use_case=Depends(get_plugin_action_use_case),
) -> PluginActionResponse:
    """
    Dispatcher generic: UI chỉ biết tên logic `{action}` (workflows[].id
    trong manifest), backend tự resolve webhook URL và forward sang n8n.
    Body gửi sang n8n là phẳng: {**payload, tenant_id, user_id, plugin,
    action, idempotency_key} để khớp expression workflow ($json.body.*).

    - 404: plugin/action không tồn tại.
    - 400: action là cron/manual, payload quá lớn hoặc sai định dạng.
    - 403: thiếu quyền nhóm `{prefix}:*`.
    - 502: n8n down/timeout/lỗi 5xx (UI nên hiển thị "đang xử lý" + retry
      với cùng idempotency_key thay vì báo lỗi cứng).
    """
    try:
        result = await use_case.execute(
            ctx=ctx,
            plugin_code=code,
            action=action,
            payload=body.payload,
            idempotency_key=body.idempotency_key,
        )
    except N8nAdapterError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Workflow engine tạm thời không khả dụng: {e}",
        ) from e
    return PluginActionResponse(**result)


# ─────────────────────────────────────────────────────────────
# GENERIC RECORDS CRUD (đọc/ghi bảng plugin, allowlist từ manifest)
# ─────────────────────────────────────────────────────────────


@router.get(
    "/{code}/records/{table}",
    response_model=RecordListResponse,
    summary="Liệt kê bản ghi của 1 bảng plugin",
)
async def list_plugin_records(
    code: str,
    table: str,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: TenantContext = Depends(get_current_tenant_context),
    use_case=Depends(get_plugin_records_use_case),
) -> RecordListResponse:
    """
    Đọc thật từ Postgres (RLS + lọc tenant_id). Tên bảng phải nằm trong
    `database.tables` của manifest — plugin có thêm bảng mới cũng không
    cần thêm endpoint.
    """
    result = await use_case.list_records(
        ctx=ctx, plugin_code=code, table=table, limit=limit, offset=offset
    )
    return RecordListResponse(**result)


@router.post(
    "/{code}/records/{table}",
    response_model=dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Tạo 1 bản ghi trong bảng plugin",
)
async def create_plugin_record(
    code: str,
    table: str,
    body: dict[str, Any] = Body(default_factory=dict),
    ctx: TenantContext = Depends(get_current_tenant_context),
    use_case=Depends(get_plugin_records_use_case),
) -> dict[str, Any]:
    """Chỉ ghi các cột tồn tại thật (information_schema); ép kiểu date/uuid."""
    try:
        return await use_case.create_record(
            ctx=ctx, plugin_code=code, table=table, data=body
        )
    except ManifestParserError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    except IntegrityError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dữ liệu bị trùng hoặc vi phạm ràng buộc (VD: trùng mã).",
        ) from e


@router.patch(
    "/{code}/records/{table}/{record_id}",
    response_model=dict[str, Any],
    summary="Cập nhật 1 bản ghi trong bảng plugin",
)
async def update_plugin_record(
    code: str,
    table: str,
    record_id: str,
    body: dict[str, Any] = Body(default_factory=dict),
    ctx: TenantContext = Depends(get_current_tenant_context),
    use_case=Depends(get_plugin_records_use_case),
) -> dict[str, Any]:
    """Không cho đổi `id`/`tenant_id` qua API."""
    try:
        return await use_case.update_record(
            ctx=ctx, plugin_code=code, table=table, record_id=record_id, data=body
        )
    except ManifestParserError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    except IntegrityError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dữ liệu bị trùng hoặc vi phạm ràng buộc (VD: trùng mã).",
        ) from e


@router.delete(
    "/{code}/records/{table}/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa 1 bản ghi trong bảng plugin",
)
async def delete_plugin_record(
    code: str,
    table: str,
    record_id: str,
    ctx: TenantContext = Depends(get_current_tenant_context),
    use_case=Depends(get_plugin_records_use_case),
) -> None:
    try:
        await use_case.delete_record(
            ctx=ctx, plugin_code=code, table=table, record_id=record_id
        )
    except IntegrityError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Không thể xóa vì dữ liệu đang được tham chiếu bởi bản ghi khác.",
        ) from e
    return None


@router.get(
    "/{code}/process",
    status_code=status.HTTP_200_OK,
    summary="Lấy đặc tả state machine Poka-Yoke & SLA của Plugin cho UI",
)
async def get_plugin_process_spec(
    code: str,
    ctx: TenantContext = Depends(get_current_tenant_context),
) -> dict[str, Any]:
    """Trả khối `process` và `sla` từ manifest (hoặc tự suy diễn từ `ui_schema.json`) để Frontend render form Poka-Yoke động."""
    from app.core.use_cases.poka_yoke import resolve_effective_process_and_sla

    _ = ctx
    parser = LocalManifestParser()
    try:
        manifest = parser.parse(code)
    except ManifestParserError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    effective_process, effective_sla = resolve_effective_process_and_sla(
        manifest,
        manifest_parser=parser,
        plugin_code=code,
    )
    return {
        "plugin": manifest.name or code,
        "version": manifest.version,
        "process": (
            effective_process.model_dump(by_alias=True) if effective_process else None
        ),
        "sla": effective_sla.model_dump() if effective_sla else None,
    }


@router.get(
    "/{code}/records/{table}/{record_id}/guard-preview",
    status_code=status.HTTP_200_OK,
    summary="Kiểm tra trước điều kiện Poka-Yoke khi chuẩn bị chuyển trạng thái bản ghi",
)
async def preview_plugin_record_guard(
    code: str,
    table: str,
    record_id: str,
    target_state: str = Query(..., min_length=1),
    ctx: TenantContext = Depends(get_current_tenant_context),
    use_case=Depends(get_plugin_records_use_case),
) -> dict[str, Any]:
    """Giúp UI cảnh báo ngay các trường còn thiếu và bản ghi con chưa hoàn tất."""
    try:
        return await use_case.preview_transition_guard(
            ctx=ctx,
            plugin_code=code,
            table=table,
            record_id=record_id,
            target_state=target_state,
        )
    except ManifestParserError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e


# ─────────────────────────────────────────────────────────────
# HOT-RELOAD & SYNTHESIZE
# ─────────────────────────────────────────────────────────────


@router.get(
    "/{code}/ui-schema",
    status_code=status.HTTP_200_OK,
    summary="Lấy đặc tả UI Động (KPI, Tab, Cột, Form) cho Dynamic MFE Renderer",
)
async def get_plugin_ui_schema(
    code: str,
    ctx: TenantContext = Depends(get_current_tenant_context),
) -> dict[str, Any]:
    """Trả `ui_schema.json` nếu plugin do AI Studio sinh, hoặc suy diễn từ manifest + DB schema."""
    from sqlalchemy import text as sa_text

    from app.ai.studio_blueprint import infer_ui_schema_from_plugin
    from app.infrastructure.database import AsyncSessionLocal

    parser = LocalManifestParser()
    try:
        manifest = parser.parse(code)
    except ManifestParserError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e

    plugin_dir = parser.resolve_plugin_dir(code)
    columns_by_table: dict[str, list[tuple[str, str]]] = {}
    if manifest.database and manifest.database.tables:
        schema_name = f"tenant_{ctx.tenant_id}".replace("-", "_")
        try:
            async with AsyncSessionLocal() as session:
                res = await session.execute(
                    sa_text(
                        "SELECT table_name, column_name, data_type "
                        "FROM information_schema.columns "
                        "WHERE table_schema = :s AND table_name = ANY(:tables) "
                        "ORDER BY ordinal_position"
                    ),
                    {"s": schema_name, "tables": list(manifest.database.tables)},
                )
                for tbl, col_name, dtype in res.all():
                    columns_by_table.setdefault(tbl, []).append((col_name, dtype))
        except Exception as exc:
            logger.debug("Không đọc được metadata bảng cho ui-schema %s: %s", code, exc)

    return infer_ui_schema_from_plugin(
        code_name=code,
        manifest=manifest,
        plugin_dir=plugin_dir,
        columns_by_table=columns_by_table,
    )


@router.post(
    "/reload",
    status_code=status.HTTP_200_OK,
    summary="Hot-Reload Plugins",
)
async def reload_plugins(
    request: Request,
    ctx: TenantContext = Depends(require_permission("plugins.install")),
) -> dict[str, str]:
    """
    Quét lại thư mục plugins, validate manifest, đồng bộ vào database và nạp động
    (hot-reload) các Python extensions mà không cần khởi động lại server.
    """
    from app.adapters.external.local_manifest_parser import LocalManifestParser
    from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
    from app.core.use_cases.manifest_validator import ManifestValidator
    from app.infrastructure.database import AsyncSessionLocal

    loader = getattr(request.app.state, "plugin_loader", None)
    if not loader:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Plugin loader không được cấu hình.",
        )

    try:
        loader.load_all_plugins()
    except Exception as e:
        logger.warning("Plugin loader hot reload failed: %s", e)

    parser = LocalManifestParser()
    validator = ManifestValidator()
    plugin_entries = parser.iter_plugin_dirs()
    synced_count = 0

    if plugin_entries:
        async with AsyncSessionLocal() as session:
            repo = SQLAlchemyPluginRepository(session=session)
            for plugin_path, _is_runtime in plugin_entries:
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

                    await repo.upsert_from_manifest(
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
                    synced_count += 1
                except Exception as e:
                    logger.warning(
                        "Không thể reload plugin %s: %s", plugin_path.name, e
                    )
            await session.commit()

    return {"message": f"Đã hot-reload và đồng bộ {synced_count} plugin extensions."}


@router.post(
    "/synthesize",
    status_code=status.HTTP_200_OK,
    summary="Tự động sinh Plugin bằng AI",
)
@limiter.limit("3/hour")
async def synthesize_plugin(
    request: Request,
    body: PluginSynthesizeRequest,
    ctx: TenantContext = Depends(require_plugin_studio_permission()),
    llm: AbstractLLMPort | None = Depends(get_llm_port),
) -> dict[str, str]:
    """
    Sử dụng LLM (LangChain) để tự động sinh mã nguồn cho một Plugin mới
    dựa trên prompt của người dùng, sau đó tự động load vào hệ thống.
    """
    from app.ai.plugin_synthesizer import PluginSynthesizer

    synthesizer = PluginSynthesizer(llm=llm)
    try:
        plugin_name = await synthesizer.synthesize(body.prompt)
        blueprint = getattr(synthesizer, "last_result", None)
        manifest_yaml = (
            str(blueprint.get("manifest_yaml") or "")
            if isinstance(blueprint, dict)
            else ""
        )
        seed_sql = (
            str(blueprint.get("seed_sql") or "") if isinstance(blueprint, dict) else ""
        )
        # BẢO MẬT (Issue #689, #880): Không tự động nạp hoặc thực thi code do LLM sinh ra vào runtime!
        # Plugin sinh ra chỉ lưu dưới dạng blueprint khai báo chờ admin review và ký số trước khi nạp.
        return {
            "message": f"Đã sinh cấu trúc Plugin {plugin_name} thành công. Cần kiểm duyệt (review) và ký số trước khi nạp vào hệ thống.",
            "plugin_code_name": plugin_name,
            "status": "pending_review",
            "manifest_yaml": manifest_yaml,
            "seed_sql": seed_sql,
        }
    except ValueError as e:
        err_msg = str(e)
        status_code = (
            status.HTTP_409_CONFLICT
            if "đã tồn tại" in err_msg.lower() or "already exists" in err_msg.lower()
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=err_msg) from e
    except (PermissionError, OSError) as e:
        logger.warning("Không thể ghi file plugin do hệ thống tập tin read-only: %s", e)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Thư mục plugins đang ở chế độ Read-Only hoặc không có quyền ghi. Không thể sinh plugin trực tiếp tại runtime.",
        ) from e
    except HTTPException:
        raise
    except Exception:
        logger.exception("Plugin synthesize failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error khi sinh Plugin.",
        ) from None


@router.post(
    "/studio/synthesize",
    status_code=status.HTTP_200_OK,
    summary="AI Plugin Studio — Sinh Blueprint & UI Schema (an toàn khi /plugins:ro)",
)
@limiter.limit("20/hour")
async def studio_synthesize_plugin(
    request: Request,
    body: PluginSynthesizeRequest,
    ctx: TenantContext = Depends(require_plugin_studio_permission()),
    llm: AbstractLLMPort | None = Depends(get_llm_port),
) -> dict[str, Any]:
    """
    Sinh trọn bộ Blueprint khai báo (manifest.yaml, seed_data.sql, ui_schema)
    để người dùng thiết kế UI trực quan và Admin phê duyệt trước khi xuất bản.
    """
    from app.ai.plugin_synthesizer import PluginSynthesizer

    _ = ctx
    synthesizer = PluginSynthesizer(llm=llm)
    try:
        blueprint = await synthesizer.synthesize_blueprint(body.prompt)
        plugin_name = str(blueprint.get("code_name") or "custom-module")
        return {
            "message": str(
                blueprint.get("message")
                or f"Đã sinh cấu trúc Plugin {plugin_name} thành công. Cần kiểm duyệt (#689) trước khi xuất bản."
            ),
            "plugin_code_name": plugin_name,
            "code_name": plugin_name,
            "display_name": str(blueprint.get("display_name") or plugin_name),
            "description": str(blueprint.get("description") or ""),
            "category": str(blueprint.get("category") or "Operations"),
            "status": "pending_review",
            "source_mode": str(blueprint.get("source_mode") or "backend_ai"),
            "manifest_yaml": str(blueprint.get("manifest_yaml") or ""),
            "seed_sql": str(blueprint.get("seed_sql") or ""),
            "ui_schema": blueprint.get("ui_schema") or {},
            "seed_rows": blueprint.get("seed_rows") or {},
            "workflows_preview": blueprint.get("workflows_preview") or [],
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except HTTPException:
        raise
    except Exception:
        logger.exception("Studio plugin synthesize failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error khi sinh Blueprint Plugin.",
        ) from None


@router.post(
    "/studio/publish",
    status_code=status.HTTP_201_CREATED,
    response_model=PluginStudioPublishResponse,
    summary="Phê duyệt & Xuất bản Plugin từ AI Plugin Studio lên Marketplace (Admin HITL #689)",
)
async def publish_studio_plugin_endpoint(
    body: PluginStudioPublishRequest,
    ctx: TenantContext = Depends(require_plugin_studio_permission()),
) -> PluginStudioPublishResponse:
    """Kiểm định ManifestValidator + C4 SQL Sandbox, lưu vào RUNTIME_PLUGINS_DIR & upsert DB."""
    from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
    from app.ai.studio_blueprint import publish_studio_plugin
    from app.core.domain.exceptions import DSLInvalidParametersError
    from app.core.use_cases.plugin_install import PluginInstallError
    from app.infrastructure.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            repo = SQLAlchemyPluginRepository(session=session)
            result = await publish_studio_plugin(
                code_name=body.code_name.strip(),
                display_name=body.display_name.strip(),
                description=body.description.strip(),
                manifest_yaml=body.manifest_yaml,
                seed_sql=body.seed_sql,
                ui_schema=body.ui_schema,
                reviewed=body.reviewed,
                plugin_repo=repo,
                session=session,
            )
            await session.commit()
        logger.info(
            "Studio plugin published: code=%s tenant_id=%s user_id=%s",
            body.code_name.strip(),
            ctx.tenant_id,
            ctx.user_id,
        )
        return PluginStudioPublishResponse(**result)
    except (ValueError, PluginInstallError, DSLInvalidParametersError) as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception:
        logger.exception("Studio plugin publish failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể xuất bản plugin lên Marketplace.",
        ) from None


@router.get(
    "/studio/{code_name}/draft",
    status_code=status.HTTP_200_OK,
    summary="Tải cấu trúc Studio Plugin hiện có để chỉnh sửa lại",
)
async def get_studio_plugin_draft_endpoint(
    code_name: str,
    ctx: TenantContext = Depends(require_plugin_studio_permission()),
) -> dict[str, Any]:
    """Đọc manifest, seed_sql và ui_schema của Studio runtime plugin để sửa trên UI Designer."""
    from app.ai.studio_blueprint import load_studio_plugin_draft

    _ = ctx
    try:
        return load_studio_plugin_draft(code_name)
    except FileNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    except (ValueError, ManifestParserError) as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception:
        logger.exception("Failed to load Studio draft for %s", code_name)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể tải cấu hình Studio của phân hệ.",
        ) from None


@router.delete(
    "/studio/{code_name}",
    status_code=status.HTTP_200_OK,
    summary="Xóa Studio Plugin chưa cài đặt khỏi Marketplace",
)
async def delete_studio_plugin_endpoint(
    code_name: str,
    ctx: TenantContext = Depends(require_studio_delete_permission()),
) -> dict[str, Any]:
    """Xóa sạch plugin tùy chỉnh do AI Studio tạo khỏi RUNTIME_PLUGINS_DIR và Marketplace."""
    from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
    from app.ai.studio_blueprint import StudioPluginInUseError, delete_studio_plugin
    from app.infrastructure.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            repo = SQLAlchemyPluginRepository(session=session)
            result = await delete_studio_plugin(code_name=code_name, plugin_repo=repo)
            await session.commit()
        logger.info(
            "Studio plugin deleted: code=%s tenant_id=%s user_id=%s",
            code_name,
            ctx.tenant_id,
            ctx.user_id,
        )
        return result
    except StudioPluginInUseError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        ) from e
    except FileNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception:
        logger.exception("Studio plugin delete failed for %s", code_name)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể xóa phân hệ khỏi Marketplace.",
        ) from None


# ─────────────────────────────────────────────────────────────
# CREDENTIALS (standalone configure — sau khi install)
# ─────────────────────────────────────────────────────────────


@router.post(
    "/{plugin_id}/credentials",
    status_code=status.HTTP_201_CREATED,
    summary="Cấu hình n8n Credentials (standalone)",
)
async def configure_plugin_credentials(
    plugin_id: uuid.UUID,
    payload: PluginCredentialPayload,
    ctx: TenantContext = Depends(require_permission("plugins.install")),
    use_case: ConfigurePluginCredentialsUseCase = Depends(
        get_plugin_credentials_use_case
    ),
) -> dict[str, Any]:
    """
    Cấu hình n8n Credentials cho Plugin sau khi đã cài.
    Credential name sẽ được gán prefix tự động để đảm bảo cách ly dữ liệu.
    Raw credential data không bao giờ được lưu vào DB Proteus.
    """
    try:
        result = await use_case.execute(
            plugin_id=str(plugin_id),
            payload=payload,
            ctx=ctx,
        )
        return result
    except N8nAdapterError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception as e:
        logger.error("Lỗi không xác định khi tạo credential: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e
