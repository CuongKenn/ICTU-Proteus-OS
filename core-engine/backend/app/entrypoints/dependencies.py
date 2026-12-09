# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Entrypoint — FastAPI Dependency Injection
# Cung cấp các Depends() để inject vào Router handlers.
# Đây là nơi duy nhất ánh xạ HTTP Request → Domain TenantContext.

from __future__ import annotations

import logging
import uuid

import httpx
from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.external.keycloak_adapter import KeycloakAdapter, KeycloakAdapterError
from app.adapters.external.mattermost_adapter import MattermostAdapter
from app.adapters.external.metabase_adapter import MetabaseAdapter
from app.adapters.external.n8n_adapter import N8nAdapter
from app.adapters.external.outline_adapter import OutlineAdapter
from app.adapters.external.qdrant_adapter import QdrantAdapter
from app.adapters.external.redis_event_bus import RedisEventBusPublisher
from app.adapters.repositories.ai_command_repo import SQLAlchemyAICommandRepository
from app.adapters.repositories.audit_log_repo import SQLAlchemyAuditLogRepository
from app.adapters.repositories.base import (
    AbstractAICommandRepository,
    AbstractAuditLogRepository,
    AbstractDSLDryRunRepository,
    AbstractPluginRepository,
    AbstractTenantRepository,
    AbstractUserRepository,
)
from app.adapters.repositories.conversation_repo import ConversationRepository
from app.adapters.repositories.dsl_dry_run_repo import SQLAlchemyDSLDryRunRepository
from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
from app.adapters.repositories.role_repo import RoleRepository
from app.adapters.repositories.tenant_repo import SQLAlchemyTenantRepository
from app.adapters.repositories.user_repo import SQLAlchemyUserRepository
from app.ai.llm_provider import LocalLLMProvider
from app.core.domain.entities import TenantContext
from app.core.domain.exceptions import InsufficientPermissionsError
from app.core.domain.permissions import (
    has_admin_role,
    has_superadmin_role,
    has_wildcard_permission,
)
from app.core.domain.ports import AbstractLLMPort
from app.core.use_cases.ai_chat import AIChatUseCase
from app.core.use_cases.ai_command import AICommandUseCase
from app.core.use_cases.conversation import ConversationUseCase
from app.core.use_cases.keycloak_webhook import KeycloakWebhookUseCase
from app.core.use_cases.plugin_action import PluginActionUseCase
from app.core.use_cases.plugin_credentials import ConfigurePluginCredentialsUseCase
from app.core.use_cases.plugin_install import PluginInstallUseCase
from app.core.use_cases.plugin_list import PluginListUseCase
from app.core.use_cases.plugin_records import PluginRecordsUseCase
from app.core.use_cases.plugin_toggle import PluginToggleUseCase
from app.core.use_cases.plugin_uninstall import PluginUninstallUseCase
from app.core.use_cases.plugin_upgrade import PluginUpgradeUseCase
from app.core.use_cases.rag_ingestion import RAGIngestionUseCase
from app.core.use_cases.tenant_onboarding import TenantOnboardingUseCase
from app.core.use_cases.user_provisioning import UserProvisioningUseCase
from app.infrastructure.config import settings
from app.infrastructure.database import get_db_readonly, get_db_transactional

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=True)


async def get_plugin_repo(
    db: AsyncSession = Depends(get_db_readonly),
) -> AbstractPluginRepository:
    """Inject Plugin Repository (read-only, no auto-commit)."""
    return SQLAlchemyPluginRepository(session=db)


async def get_plugin_repo_write(
    db: AsyncSession = Depends(get_db_transactional),
) -> AbstractPluginRepository:
    """Inject Plugin Repository (transactional — auto-commit on success).
    Dùng cho các write endpoints: install, uninstall, configure, v.v.
    """
    return SQLAlchemyPluginRepository(session=db)


async def get_user_repo(
    db: AsyncSession = Depends(get_db_readonly),
) -> AbstractUserRepository:
    """Inject User Repository."""
    return SQLAlchemyUserRepository(session=db)


async def get_tenant_repo(
    db: AsyncSession = Depends(get_db_readonly),
) -> AbstractTenantRepository:
    """Inject Tenant Repository."""
    return SQLAlchemyTenantRepository(session=db)


async def get_keycloak_adapter(request: Request) -> KeycloakAdapter:
    """Inject KeycloakAdapter."""
    return KeycloakAdapter(client=request.app.state.http_client)


async def get_mattermost_adapter(request: Request) -> MattermostAdapter:
    """Inject MattermostAdapter."""
    return MattermostAdapter(client=getattr(request.app.state, "http_client", None))


async def get_outline_adapter(request: Request) -> OutlineAdapter:
    """Inject OutlineAdapter."""
    return OutlineAdapter(client=getattr(request.app.state, "http_client", None))


async def get_qdrant_adapter(request: Request) -> QdrantAdapter:
    """Inject QdrantAdapter (cached on app.state as singleton)."""
    state_client = getattr(request.app.state, "qdrant_client", None)
    cached = getattr(request.app.state, "qdrant_adapter", None)
    if cached is None or (
        state_client is not None and getattr(cached, "client", None) is not state_client
    ):
        request.app.state.qdrant_adapter = QdrantAdapter(qdrant_client=state_client)
    return request.app.state.qdrant_adapter


async def get_n8n_adapter(request: Request) -> N8nAdapter:
    """Inject N8nAdapter."""
    return N8nAdapter(client=request.app.state.http_client)


async def get_metabase_adapter(request: Request) -> MetabaseAdapter:
    """Inject MetabaseAdapter."""
    return MetabaseAdapter(client=request.app.state.http_client)


async def get_redis_event_bus(request: Request) -> RedisEventBusPublisher:
    """Inject RedisEventBusPublisher."""
    return request.app.state.redis_event_bus


async def get_plugin_list_use_case(
    repo: AbstractPluginRepository = Depends(get_plugin_repo),
) -> PluginListUseCase:
    """Inject Plugin List Use Case."""
    return PluginListUseCase(plugin_repo=repo)


async def get_rag_ingestion_use_case(
    request: Request,
    qdrant_adapter: QdrantAdapter = Depends(get_qdrant_adapter),
) -> RAGIngestionUseCase:
    """Inject RAG Ingestion Use Case."""
    outline_adapter = OutlineAdapter(client=request.app.state.http_client)
    return RAGIngestionUseCase(outline_adapter, qdrant_adapter)


async def get_plugin_credentials_use_case(
    n8n_adapter: N8nAdapter = Depends(get_n8n_adapter),
    db: AsyncSession = Depends(get_db_transactional),
) -> ConfigurePluginCredentialsUseCase:
    """Inject Plugin Credentials Use Case."""
    return ConfigurePluginCredentialsUseCase(
        n8n_adapter=n8n_adapter,
        plugin_repo=SQLAlchemyPluginRepository(session=db),
        session=db,
    )


async def get_plugin_install_use_case(
    request: Request,
    n8n_adapter: N8nAdapter = Depends(get_n8n_adapter),
    metabase_adapter: MetabaseAdapter = Depends(get_metabase_adapter),
    keycloak_adapter: KeycloakAdapter = Depends(get_keycloak_adapter),
    mattermost_adapter: MattermostAdapter = Depends(get_mattermost_adapter),
    db: AsyncSession = Depends(get_db_transactional),
) -> PluginInstallUseCase:
    """Inject Plugin Install Use Case (cùng transactional session #726)."""
    from app.adapters.external.local_manifest_parser import LocalManifestParser

    return PluginInstallUseCase(
        plugin_repo=SQLAlchemyPluginRepository(session=db),
        manifest_parser=LocalManifestParser(),
        n8n_adapter=n8n_adapter,
        metabase_adapter=metabase_adapter,
        keycloak_adapter=keycloak_adapter,
        mattermost_adapter=mattermost_adapter,
        session=db,
        event_bus=request.app.state.redis_event_bus,
        tenant_repo=SQLAlchemyTenantRepository(session=db),
    )


async def get_plugin_uninstall_use_case(
    n8n_adapter: N8nAdapter = Depends(get_n8n_adapter),
    metabase_adapter: MetabaseAdapter = Depends(get_metabase_adapter),
    keycloak_adapter: KeycloakAdapter = Depends(get_keycloak_adapter),
    mattermost_adapter: MattermostAdapter = Depends(get_mattermost_adapter),
    db: AsyncSession = Depends(get_db_transactional),
    event_bus: RedisEventBusPublisher = Depends(get_redis_event_bus),
) -> PluginUninstallUseCase:
    """Inject Plugin Uninstall Use Case (cùng transactional session #726)."""
    from app.adapters.external.local_manifest_parser import LocalManifestParser

    return PluginUninstallUseCase(
        plugin_repo=SQLAlchemyPluginRepository(session=db),
        manifest_parser=LocalManifestParser(),
        n8n_adapter=n8n_adapter,
        metabase_adapter=metabase_adapter,
        keycloak_adapter=keycloak_adapter,
        mattermost_adapter=mattermost_adapter,
        session=db,
        event_bus=event_bus,
        tenant_repo=SQLAlchemyTenantRepository(session=db),
    )


async def get_plugin_toggle_use_case(
    request: Request = None,
    n8n_adapter: N8nAdapter = Depends(get_n8n_adapter),
    db: AsyncSession = Depends(get_db_transactional),
) -> PluginToggleUseCase:
    """Inject Plugin Toggle Use Case (cùng transactional session #726)."""
    event_bus = None
    if (
        request is not None
        and hasattr(request, "app")
        and hasattr(request.app, "state")
    ):
        event_bus = getattr(request.app.state, "redis_event_bus", None)
    return PluginToggleUseCase(
        plugin_repo=SQLAlchemyPluginRepository(session=db),
        n8n_adapter=n8n_adapter,
        session=db,
        event_bus=event_bus,
    )


async def get_plugin_upgrade_use_case(
    request: Request,
    n8n_adapter: N8nAdapter = Depends(get_n8n_adapter),
    metabase_adapter: MetabaseAdapter = Depends(get_metabase_adapter),
    keycloak_adapter: KeycloakAdapter = Depends(get_keycloak_adapter),
    mattermost_adapter: MattermostAdapter = Depends(get_mattermost_adapter),
    db: AsyncSession = Depends(get_db_transactional),
) -> PluginUpgradeUseCase:
    """Inject Plugin Upgrade Use Case (cùng transactional session #726)."""
    from app.adapters.external.local_manifest_parser import LocalManifestParser

    return PluginUpgradeUseCase(
        plugin_repo=SQLAlchemyPluginRepository(session=db),
        manifest_parser=LocalManifestParser(),
        n8n_adapter=n8n_adapter,
        metabase_adapter=metabase_adapter,
        keycloak_adapter=keycloak_adapter,
        mattermost_adapter=mattermost_adapter,
        session=db,
        event_bus=request.app.state.redis_event_bus,
        tenant_repo=SQLAlchemyTenantRepository(session=db),
    )


def _is_pending_invited_user(db_user: object) -> bool:
    """True chỉ khi user là lời mời đang chờ kích hoạt lần đăng nhập đầu
    (is_active=False, last_login_at=None, chưa bị soft-delete).
    Fail-closed nếu đối tượng không có thuộc tính last_login_at=None.
    """
    if db_user is None or getattr(db_user, "is_active", True):
        return False
    if getattr(db_user, "deleted_at", None) is not None:
        return False
    return hasattr(db_user, "last_login_at") and db_user.last_login_at is None


async def get_current_tenant_context(
    credentials: HTTPAuthorizationCredentials = Security(bearer_scheme),
    keycloak_adapter: KeycloakAdapter = Depends(get_keycloak_adapter),
    db: AsyncSession = Depends(get_db_readonly),
) -> TenantContext:
    """
    Extract và validate JWT Token.
    Trả về TenantContext để truyền vào Use Cases.

    Notes:
        - Token được Next.js BFF inject vào
          header "Authorization: Bearer <token>"
        - Browser KHÔNG bao giờ gọi trực tiếp endpoint này
          với token tự mang theo
        - Nếu token thiếu tenant_id (Keycloak chưa set attribute),
          fallback lookup DB theo keycloak sub để tránh 404
    """
    # Bước 1: Verify JWT signature
    # (chỉ catch JWTError, không catch HTTPException)
    try:
        payload = await keycloak_adapter.verify_and_decode_token(
            credentials.credentials
        )
    except JWTError as exc:
        logger.warning("Invalid JWT token received", extra={"error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token không hợp lệ hoặc đã hết hạn.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except (KeycloakAdapterError, httpx.HTTPError) as exc:
        logger.error("Authentication service error", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Dịch vụ xác thực tạm thời không khả dụng.",
        ) from exc

    user_id_raw = payload.get("sub")
    if not user_id_raw:
        logger.error(f"Token thiếu claim sub. Payload: {payload}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token thiếu claim sub (user_id).",
        )

    # Bước 2: Extract tenant_id từ token claim
    tenant_id_raw = payload.get("tenant_id")

    # Fallback: nếu token không có tenant_id, tra cứu DB theo keycloak_id
    # Điều này xảy ra khi Keycloak Protocol Mapper chưa được cấu hình hoặc
    # user đã được tạo trước khi mapper được thêm vào
    if not tenant_id_raw or tenant_id_raw == "default":
        try:
            keycloak_uuid = uuid.UUID(str(user_id_raw))
            from app.infrastructure.database import set_session_tenant

            await set_session_tenant(db, "__system__")
            user_repo = SQLAlchemyUserRepository(session=db)
            db_user = await user_repo.get_by_keycloak_id(keycloak_uuid)
            if not db_user or (
                not db_user.is_active and not _is_pending_invited_user(db_user)
            ):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Tài khoản đã bị vô hiệu hóa hoặc không tồn tại.",
                )
            if db_user and db_user.tenant_id:
                tenant_id_raw = str(db_user.tenant_id)
                await set_session_tenant(db, tenant_id_raw)
                logger.info(
                    "tenant_id không có trong token — resolved từ DB",
                    extra={"keycloak_id": user_id_raw, "tenant_id": tenant_id_raw},
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Không xác định được tenant của người dùng.",
                )
        except (ValueError, Exception) as exc:
            logger.error("Lỗi khi tra cứu tenant_id từ DB", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token thiếu claim tenant_id và không thể xác định tenant.",
            ) from exc

    # Bước 3: Parse UUID — bắt ValueError nếu format không hợp lệ
    try:
        tenant_id = uuid.UUID(str(tenant_id_raw))
        user_id = uuid.UUID(str(user_id_raw))
    except ValueError as exc:
        logger.error(
            "UUID Parse Error. tenant_id_raw='%s', user_id_raw='%s'",
            tenant_id_raw,
            user_id_raw,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                f"Token chứa tenant_id hoặc user_id không hợp lệ: "
                f"tenant_id='{tenant_id_raw}', user_id='{user_id_raw}'"
            ),
        ) from exc

    # IMPORTANT: Set contextvar và DB session cho RLS (#728) trước khi query user_repo
    from app.infrastructure.database import set_session_tenant

    await set_session_tenant(db, tenant_id)

    # Kiểm tra trạng thái is_active của user trong DB (#743)
    db_user = None
    try:
        user_repo = SQLAlchemyUserRepository(session=db)
        db_user = await user_repo.get_by_keycloak_id(user_id)
        if db_user is None:
            db_user = await user_repo.get(user_id)
        if (
            db_user is not None
            and not db_user.is_active
            and not _is_pending_invited_user(db_user)
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Tài khoản đã bị vô hiệu hóa.",
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Không thể kiểm tra is_active từ DB: %s", exc)

    realm_access = payload.get("realm_access", {})
    jwt_roles = realm_access.get("roles", [])
    roles: list[str] = [
        r
        for r in (jwt_roles if isinstance(jwt_roles, list) else [])
        if isinstance(r, str) and r
    ]
    raw_db_roles = getattr(db_user, "roles", None) if db_user is not None else None
    if isinstance(raw_db_roles, (list, tuple, set)):
        roles.extend(r for r in raw_db_roles if isinstance(r, str) and r)
    roles = list(dict.fromkeys(roles))
    name_claim = payload.get("name")
    pref_username = payload.get("preferred_username")
    full_name = name_claim or pref_username or "Unknown"

    return TenantContext(
        tenant_id=tenant_id,
        user_id=user_id,
        roles=roles,
        email=payload.get("email", ""),
        full_name=full_name,
    )


async def get_tenant_onboarding_use_case(
    keycloak_adapter: KeycloakAdapter = Depends(get_keycloak_adapter),
    mattermost_adapter: MattermostAdapter = Depends(get_mattermost_adapter),
    db: AsyncSession = Depends(get_db_transactional),
) -> TenantOnboardingUseCase:
    """
    Inject Tenant Onboarding Use Case với Transactional Session
    để persist thay đổi vào DB.
    """
    return TenantOnboardingUseCase(
        tenant_repo=SQLAlchemyTenantRepository(session=db),
        keycloak_adapter=keycloak_adapter,
        mattermost_adapter=mattermost_adapter,
        session=db,
    )


async def get_user_provisioning_use_case(
    db: AsyncSession = Depends(get_db_transactional),
) -> UserProvisioningUseCase:
    """Inject User Provisioning Use Case với Transactional Session."""
    return UserProvisioningUseCase(user_repo=SQLAlchemyUserRepository(session=db))


async def get_conversation_repo(
    db: AsyncSession = Depends(get_db_transactional),
) -> ConversationRepository:
    """Inject Conversation Repository (transactional — ghi memory)."""
    return ConversationRepository(session=db)


async def get_conversation_use_case(
    repo: ConversationRepository = Depends(get_conversation_repo),
) -> ConversationUseCase:
    """Inject Conversation Use Case."""
    return ConversationUseCase(conversation_repo=repo)


async def get_keycloak_webhook_use_case(
    db: AsyncSession = Depends(get_db_transactional),
    mattermost_adapter: MattermostAdapter = Depends(get_mattermost_adapter),
) -> KeycloakWebhookUseCase:
    """Inject KeycloakWebhookUseCase với transactional session và __system__ (#884)."""
    from app.infrastructure.database import set_session_tenant

    await set_session_tenant(db, "__system__")
    return KeycloakWebhookUseCase(
        user_repo=SQLAlchemyUserRepository(session=db),
        mattermost_adapter=mattermost_adapter,
        session=db,
    )


async def get_role_repo(
    db: AsyncSession = Depends(get_db_readonly),
) -> RoleRepository:
    """Inject Role Repository."""
    return RoleRepository(session=db)


async def get_plugin_action_use_case(
    repo: AbstractPluginRepository = Depends(get_plugin_repo),
    n8n_adapter: N8nAdapter = Depends(get_n8n_adapter),
    role_repo: RoleRepository = Depends(get_role_repo),
) -> PluginActionUseCase:
    """Inject Plugin Action Dispatcher Use Case (generic UI → n8n)."""
    from app.adapters.external.local_manifest_parser import LocalManifestParser

    return PluginActionUseCase(
        plugin_repo=repo,
        manifest_parser=LocalManifestParser(),
        n8n_adapter=n8n_adapter,
        role_repo=role_repo,
    )


async def get_plugin_records_use_case(
    role_repo: RoleRepository = Depends(get_role_repo),
    db: AsyncSession = Depends(get_db_transactional),
) -> PluginRecordsUseCase:
    """Inject Plugin Records CRUD Use Case (cùng transactional session #726)."""
    from app.adapters.external.local_manifest_parser import LocalManifestParser

    return PluginRecordsUseCase(
        plugin_repo=SQLAlchemyPluginRepository(session=db),
        manifest_parser=LocalManifestParser(),
        role_repo=role_repo,
        session=db,
    )


async def get_ai_command_repo(
    db: AsyncSession = Depends(get_db_transactional),
) -> AbstractAICommandRepository:
    """Inject AI Command Repository (transactional).

    Write path (create/approve) cần SELECT FOR UPDATE + UPDATE conditional
    trong cùng transaction để chống approval race — vì vậy KHÔNG dùng
    get_db_readonly ở đây.
    """
    return SQLAlchemyAICommandRepository(session=db)


async def get_dsl_dry_run_repo(
    db: AsyncSession = Depends(get_db_readonly),
) -> AbstractDSLDryRunRepository:
    """Inject DSL Dry Run Repository."""
    return SQLAlchemyDSLDryRunRepository(session=db)


async def get_audit_log_repo(
    db: AsyncSession = Depends(get_db_transactional),
) -> AbstractAuditLogRepository:
    """Inject Audit Log Repository."""
    return SQLAlchemyAuditLogRepository(session=db)


async def get_ai_command_use_case(
    request: Request,
    plugin_repo: AbstractPluginRepository = Depends(get_plugin_repo),
    dsl_dry_run_repo: AbstractDSLDryRunRepository = Depends(get_dsl_dry_run_repo),
    mattermost_adapter: MattermostAdapter = Depends(get_mattermost_adapter),
    n8n_adapter: N8nAdapter = Depends(get_n8n_adapter),
    qdrant_adapter: QdrantAdapter = Depends(get_qdrant_adapter),
    db: AsyncSession = Depends(get_db_transactional),
) -> AICommandUseCase:
    """Inject AICommandUseCase (dynamic DSL + local core actions + audit).
    Chia sẻ cùng transactional DB session cho ai_command_repo, audit_log_repo,
    notification_repo, role_repo và user_repo để tránh silent rollback (#741).
    """
    from app.adapters.external.local_manifest_parser import LocalManifestParser
    from app.adapters.repositories.ai_command_repo import SQLAlchemyAICommandRepository
    from app.adapters.repositories.audit_log_repo import SQLAlchemyAuditLogRepository
    from app.adapters.repositories.notification_repo import (
        SQLAlchemyNotificationRepository,
    )
    from app.adapters.repositories.role_repo import RoleRepository
    from app.adapters.repositories.tenant_repo import SQLAlchemyTenantRepository
    from app.adapters.repositories.user_repo import SQLAlchemyUserRepository

    ai_command_repo = SQLAlchemyAICommandRepository(session=db)
    audit_log_repo = SQLAlchemyAuditLogRepository(session=db)
    notification_repo = SQLAlchemyNotificationRepository(session=db)
    role_repo = RoleRepository(session=db)
    tenant_repo = SQLAlchemyTenantRepository(session=db)
    user_repo = SQLAlchemyUserRepository(session=db)
    redis_client = getattr(
        getattr(getattr(request, "app", None), "state", None), "redis_client", None
    )

    return AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=ai_command_repo,
        dsl_dry_run_repo=dsl_dry_run_repo,
        role_repo=role_repo,
        mattermost_adapter=mattermost_adapter,
        n8n_adapter=n8n_adapter,
        manifest_parser=LocalManifestParser(),
        qdrant_adapter=qdrant_adapter,
        audit_log_repo=audit_log_repo,
        user_repo=user_repo,
        notification_repo=notification_repo,
        redis_client=redis_client,
        session=db,
        tenant_repo=tenant_repo,
    )


def require_permission(permission: str, *, detail: str | None = None):
    """
    Middleware kiểm tra quyền hạn (RBAC) dựa trên Permission String.
    Bypass kiểm tra nếu user có role 'superadmin' hoặc 'tenant_admin'.
    """

    async def check_permission(
        context: TenantContext = Depends(get_current_tenant_context),
        role_repo: RoleRepository = Depends(get_role_repo),
    ) -> TenantContext:
        if has_admin_role(context.roles):
            return context

        user_permissions = await role_repo.get_user_permissions(
            context.user_id, tenant_id=context.tenant_id
        )
        if has_wildcard_permission(user_permissions):
            return context
        perm_dot = permission.replace(":", ".")
        perm_colon = permission.replace(".", ":")
        user_perms_set = set(user_permissions or [])
        for p in list(user_perms_set):
            user_perms_set.add(p.replace(":", "."))
            user_perms_set.add(p.replace(".", ":"))
        if (
            permission not in user_perms_set
            and perm_dot not in user_perms_set
            and perm_colon not in user_perms_set
        ):
            raise InsufficientPermissionsError(
                detail or f"Cần quyền '{permission}' để thực hiện hành động này."
            )
        return context

    return check_permission


def require_plugin_studio_permission():
    """Chỉ cho phép Quản trị viên, Ban Giám đốc (`*`) hoặc vai trò được cấp `plugins.studio`."""
    return require_permission(
        "plugins.studio",
        detail=(
            "Chỉ Quản trị viên hoặc Ban Giám đốc mới có quyền sử dụng "
            "AI Plugin Studio để tạo hoặc chỉnh sửa phân hệ."
        ),
    )


def require_studio_delete_permission():
    """Chỉ cho phép Ban Giám đốc / Super Admin gỡ hoàn toàn phân hệ khỏi Marketplace."""

    async def check_director_superadmin(
        context: TenantContext = Depends(get_current_tenant_context),
    ) -> TenantContext:
        if not has_superadmin_role(context.roles):
            raise InsufficientPermissionsError(
                "Chỉ Ban Giám đốc (Super Admin) mới có quyền gỡ hoàn toàn "
                "phân hệ khỏi Marketplace."
            )
        return context

    return check_director_superadmin


async def get_llm_port(request: Request = None) -> AbstractLLMPort | None:
    """Inject LLM Provider qua AbstractLLMPort (hỗ trợ Local LLM & OpenAI API)."""
    provider = (
        (getattr(settings, "LLM_PROVIDER", "local_llm") or "local_llm").strip().lower()
    )
    raw_base_url = (getattr(settings, "LLM_BASE_URL", "") or "").strip()
    raw_model = (getattr(settings, "LLM_MODEL_NAME", "") or "").strip()
    raw_api_key = (getattr(settings, "LLM_API_KEY", "") or "").strip()
    app_state = getattr(getattr(request, "app", None), "state", None)
    llm_http_client = getattr(app_state, "llm_http_client", None)

    if provider == "openai":
        openai_key = (getattr(settings, "OPENAI_API_KEY", "") or "").strip()
        api_key = raw_api_key if raw_api_key and raw_api_key != "dummy" else openai_key
        if not api_key:
            logger.warning(
                "LLM_PROVIDER=openai nhưng chưa cấu hình OPENAI_API_KEY/LLM_API_KEY, "
                "AI Orchestrator sẽ chạy fallback"
            )
            return None

        local_defaults = {
            "http://ollama:11434/v1",
            "http://localhost:11434/v1",
            "http://127.0.0.1:11434/v1",
        }
        normalized_base = raw_base_url.rstrip("/")
        base_url = (
            raw_base_url
            if normalized_base and normalized_base not in local_defaults
            else "https://api.openai.com/v1"
        )
        model_name = (
            "gpt-4.1-mini"
            if not raw_model or ":" in raw_model or raw_model == "llama3"
            else raw_model
        )
        return LocalLLMProvider(
            base_url=base_url,
            model_name=model_name,
            api_key=api_key,
            http_client=llm_http_client,
        )

    if raw_base_url == "":
        logger.warning(
            "LLM_BASE_URL chua duoc cau hinh, PluginSynthesizer se dung mock mode"
        )
        return None

    model_name = raw_model or "qwen2.5:7b"
    return LocalLLMProvider(
        base_url=raw_base_url,
        model_name=model_name,
        api_key=raw_api_key or "dummy",
        http_client=llm_http_client,
    )


async def get_ai_template_repo(
    db: AsyncSession = Depends(get_db_transactional),
):
    """Inject AIAgentTemplateRepository (transactional cho auto-seed & CRUD)."""
    from app.adapters.repositories.ai_template_repo import AIAgentTemplateRepository

    return AIAgentTemplateRepository(session=db)


async def get_ai_template_use_case(
    template_repo=Depends(get_ai_template_repo),
    role_repo: RoleRepository = Depends(get_role_repo),
):
    """Inject AIAgentTemplateUseCase."""
    from app.core.use_cases.ai_template import AIAgentTemplateUseCase

    return AIAgentTemplateUseCase(template_repo=template_repo, role_repo=role_repo)


async def get_ai_chat_use_case(
    llm_port: AbstractLLMPort = Depends(get_llm_port),
    ai_command_use_case: AICommandUseCase = Depends(get_ai_command_use_case),
    conversation_repo: ConversationRepository = Depends(get_conversation_repo),
    plugin_repo: AbstractPluginRepository = Depends(get_plugin_repo),
    template_repo=Depends(get_ai_template_repo),
) -> AIChatUseCase:
    """Inject AIChatUseCase (memory + catalog động từ plugin đã cài + AI templates)."""
    from app.adapters.external.local_manifest_parser import LocalManifestParser

    return AIChatUseCase(
        llm_port=llm_port,
        ai_command_use_case=ai_command_use_case,
        conversation_repo=conversation_repo,
        plugin_repo=plugin_repo,
        manifest_parser=LocalManifestParser(),
        template_repo=template_repo,
    )


async def get_data_snapshot_repo(
    db: AsyncSession = Depends(get_db_readonly),
):
    """Inject DataSnapshotRepository (read-only)."""
    from app.adapters.repositories.data_snapshot_repo import (
        SQLAlchemyDataSnapshotRepository,
    )

    return SQLAlchemyDataSnapshotRepository(session=db)


async def get_data_export_use_case(
    db: AsyncSession = Depends(get_db_transactional),
):
    """Inject DataExportUseCase (transactional — commit bản ghi data_snapshots)."""
    from app.adapters.repositories.data_snapshot_repo import (
        SQLAlchemyDataSnapshotRepository,
    )
    from app.core.use_cases.data_export import DataExportUseCase

    return DataExportUseCase(
        session=db,
        snapshot_repo=SQLAlchemyDataSnapshotRepository(session=db),
    )


async def get_public_intake_use_case(
    db: AsyncSession = Depends(get_db_transactional),
):
    """Inject PublicIntakeUseCase (transactional — không cần JWT)."""
    from app.core.use_cases.public_intake import PublicIntakeUseCase

    return PublicIntakeUseCase(
        tenant_repo=SQLAlchemyTenantRepository(session=db),
        plugin_repo=SQLAlchemyPluginRepository(session=db),
        audit_log_repo=SQLAlchemyAuditLogRepository(session=db),
        session=db,
    )


async def get_privacy_compliance_use_case(
    keycloak_adapter: KeycloakAdapter = Depends(get_keycloak_adapter),
    mattermost_adapter: MattermostAdapter = Depends(get_mattermost_adapter),
    outline_adapter: OutlineAdapter = Depends(get_outline_adapter),
    db: AsyncSession = Depends(get_db_transactional),
):
    """Inject PrivacyComplianceUseCase (NĐ 13/2023 + Admin 2FA)."""
    from app.adapters.repositories.privacy_repo import SQLAlchemyPrivacyRepository
    from app.core.use_cases.privacy_compliance import PrivacyComplianceUseCase

    return PrivacyComplianceUseCase(
        privacy_repo=SQLAlchemyPrivacyRepository(session=db),
        user_repo=SQLAlchemyUserRepository(session=db),
        audit_log_repo=SQLAlchemyAuditLogRepository(session=db),
        keycloak_adapter=keycloak_adapter,
        mattermost_adapter=mattermost_adapter,
        outline_adapter=outline_adapter,
        session=db,
    )


async def get_notification_repo(
    db: AsyncSession = Depends(get_db_readonly),
):
    """Inject NotificationRepository (read-only)."""
    from app.adapters.repositories.notification_repo import (
        SQLAlchemyNotificationRepository,
    )

    return SQLAlchemyNotificationRepository(session=db)


async def get_notification_repo_write(
    db: AsyncSession = Depends(get_db_transactional),
):
    """Inject NotificationRepository (transactional)."""
    from app.adapters.repositories.notification_repo import (
        SQLAlchemyNotificationRepository,
    )

    return SQLAlchemyNotificationRepository(session=db)


async def get_push_subscription_repo(
    db: AsyncSession = Depends(get_db_readonly),
):
    """Inject PushSubscriptionRepository (read-only)."""
    from app.adapters.repositories.push_subscription_repo import (
        SQLAlchemyPushSubscriptionRepository,
    )

    return SQLAlchemyPushSubscriptionRepository(session=db)


async def get_push_subscription_repo_write(
    db: AsyncSession = Depends(get_db_transactional),
):
    """Inject PushSubscriptionRepository (transactional)."""
    from app.adapters.repositories.push_subscription_repo import (
        SQLAlchemyPushSubscriptionRepository,
    )

    return SQLAlchemyPushSubscriptionRepository(session=db)
