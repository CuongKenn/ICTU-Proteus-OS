# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Core Domain — Tenant Onboarding Use Case

import inspect
import json
import logging
import re
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.repositories.base import AbstractTenantRepository
from app.core.domain.entities import (
    TenantContext,
    TenantEntity,
    TenantIntegrationEntity,
)
from app.core.domain.permissions import has_superadmin_role
from app.core.domain.ports import AbstractIdentityProviderPort

logger = logging.getLogger(__name__)

_SENSITIVE_CONFIG_KEYS = (
    "secret",
    "password",
    "passwd",
    "token",
    "api_key",
    "apikey",
    "private_key",
    "privatekey",
)


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(marker in lowered for marker in _SENSITIVE_CONFIG_KEYS)


def _mask_secret_value(val: Any) -> str:
    raw = str(val)
    if not raw:
        return ""
    if len(raw) > 6:
        return f"••••••••{raw[-4:]}"
    return "••••••••"


def mask_integration_config(config: dict[str, Any] | None) -> dict[str, Any]:
    """Trả bản sao config đã che giá trị nhạy cảm (#868), không sửa dict gốc."""
    if not isinstance(config, dict):
        return {}
    masked: dict[str, Any] = {}
    for k, v in config.items():
        if isinstance(v, dict):
            masked[k] = mask_integration_config(v)
        elif v is not None and _is_sensitive_key(str(k)):
            masked[k] = _mask_secret_value(v) if str(v) else v
        else:
            masked[k] = v
    return masked


def _mask_integration_entity(
    entity: TenantIntegrationEntity,
) -> TenantIntegrationEntity:
    return entity.model_copy(update={"config": mask_integration_config(entity.config)})


def mattermost_team_name(slug: str) -> str:
    """Slug hóa tên team MM: chữ thường, số, gạch ngang."""
    name = re.sub(r"[^a-z0-9-]+", "-", f"tenant-{slug}".lower()).strip("-")
    if not name or not name[0].isalpha():
        name = f"t-{name}" if name else "tenant"
    return name[:64]


async def ensure_tenant_mattermost_team(
    tenant_repo: AbstractTenantRepository,
    mm_adapter: Any,
    tenant_id: uuid.UUID,
) -> dict[str, Any]:
    """
    Đảm bảo tenant có Mattermost team riêng + kênh hệ thống.
    Idempotent: team/kênh tồn tại rồi thì dùng lại. Trả về
    {team_id, team_name, alerts_channel_id}. Raise MattermostAdapterError
    khi lỗi — caller quyết định best-effort hay fail cứng.
    """
    tenant = await tenant_repo.get_by_id(tenant_id)
    if not tenant:
        raise TenantOnboardingError("Tenant không tồn tại.")

    team_name = mattermost_team_name(tenant.slug)
    team = await mm_adapter.get_team_by_name(team_name)
    if not team:
        team = await mm_adapter.create_team(
            name=team_name, display_name=f"{tenant.name} (Proteus)"
        )
    alerts = await mm_adapter.create_channel(
        team_id=team["id"],
        name="canh-bao-he-thong",
        display_name="Cảnh báo hệ thống",
    )
    # Bot Proteus phải là member thì mới post được tin nhắn (duyệt plugin,
    # AI approval, cảnh báo install...). Best-effort.
    try:
        bot_id = await mm_adapter.get_bot_user_id()
        if bot_id:
            await mm_adapter.add_user_to_team(team["id"], bot_id)
            add_ch_fn = getattr(mm_adapter, "add_user_to_channel", None)
            if callable(add_ch_fn):
                maybe_res = add_ch_fn(alerts["id"], bot_id)
                if inspect.isawaitable(maybe_res):
                    await maybe_res
    except Exception as e:
        logger.warning("Không đưa được bot vào team/channel %s: %s", team["name"], e)
    config = {
        "team_id": team["id"],
        "team_name": team["name"],
        "alerts_channel_id": alerts["id"],
    }
    await tenant_repo.upsert_integration_config(tenant_id, "mattermost", config)
    if not getattr(tenant, "notify_channel_id", None):
        upd_fn = getattr(tenant_repo, "update", None)
        if callable(upd_fn):
            try:
                maybe_upd = upd_fn(tenant_id, {"notify_channel_id": alerts["id"]})
                if inspect.isawaitable(maybe_upd):
                    await maybe_upd
            except Exception as sync_err:
                logger.warning(
                    "Không đồng bộ được notify_channel_id cho tenant %s: %s",
                    tenant_id,
                    sync_err,
                )
    if hasattr(tenant_repo, "commit"):
        await tenant_repo.commit()
    logger.info(
        "Đảm bảo Mattermost team cho tenant",
        extra={"tenant_id": str(tenant_id), "team": team["name"]},
    )
    return config


async def resolve_tenant_mattermost_channel_id(
    tenant_repo: AbstractTenantRepository | None,
    tenant_id: Any,
    *,
    mm_adapter: Any = None,
    fallback: str = "",
) -> str:
    """Tìm kênh Mattermost `Cảnh báo hệ thống` riêng của tenant theo thứ tự ưu tiên:
    1. `tenants.notify_channel_id`
    2. `tenant_integrations (provider="mattermost").config["alerts_channel_id"]`
    3. Tự khởi tạo team/channel qua `ensure_tenant_mattermost_team` nếu bot token sẵn sàng
    4. Fallback global (`MATTERMOST_SYSTEM_CHANNEL_ID`)
    """
    if not tenant_id or tenant_repo is None:
        return fallback
    try:
        parsed_tid = (
            tenant_id if isinstance(tenant_id, uuid.UUID) else uuid.UUID(str(tenant_id))
        )
    except (ValueError, TypeError, AttributeError):
        return fallback

    try:
        tenant = await tenant_repo.get_by_id(parsed_tid)
        notify_ch = getattr(tenant, "notify_channel_id", None) if tenant else None
        if isinstance(notify_ch, str) and notify_ch.strip():
            return notify_ch.strip()
    except Exception as err:
        logger.warning("Tra notify_channel_id của tenant thất bại: %s", err)

    get_integ_fn = getattr(tenant_repo, "get_integration_by_provider", None)
    if callable(get_integ_fn):
        try:
            integ = await get_integ_fn(parsed_tid, "mattermost")
            raw_cfg = getattr(integ, "config", None) if integ is not None else None
            if isinstance(raw_cfg, str) and raw_cfg.strip():
                raw_cfg = json.loads(raw_cfg)
            if isinstance(raw_cfg, dict):
                for key in ("alerts_channel_id", "notify_channel_id", "channel_id"):
                    val = raw_cfg.get(key)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
        except Exception as err:
            logger.warning("Tra tenant_integrations.mattermost thất bại: %s", err)

    token = getattr(mm_adapter, "token", None) if mm_adapter is not None else None
    if isinstance(token, str) and token.strip():
        try:
            cfg = await ensure_tenant_mattermost_team(
                tenant_repo, mm_adapter, parsed_tid
            )
            alerts_ch = cfg.get("alerts_channel_id") if isinstance(cfg, dict) else None
            if isinstance(alerts_ch, str) and alerts_ch.strip():
                return alerts_ch.strip()
        except Exception as err:
            logger.warning(
                "Tự đồng bộ kênh Mattermost cho tenant %s thất bại: %s",
                parsed_tid,
                err,
            )

    return fallback


async def get_tenant_alerts_channel_id(
    tenant_repo: AbstractTenantRepository,
    mm_adapter: Any,
    tenant_id: uuid.UUID,
) -> str | None:
    """Trả về alerts channel của tenant (tự tạo team nếu chưa có).

    Dùng để điền channelId mặc định cho node Mattermost khi cài/upgrade plugin.
    Thất bại → None (caller bỏ qua, workflow để admin cấu hình tay).
    """
    if mm_adapter is None:
        return None
    try:
        config = await ensure_tenant_mattermost_team(tenant_repo, mm_adapter, tenant_id)
        return config.get("alerts_channel_id")
    except Exception as e:
        logger.warning("Không lấy được alerts channel cho tenant %s: %s", tenant_id, e)
        return None


class TenantOnboardingError(Exception):
    """Lỗi nghiệp vụ liên quan đến Tenant Onboarding."""

    pass


class TenantPermissionError(TenantOnboardingError):
    """Lỗi không có quyền thực hiện."""

    pass


class TenantOnboardingUseCase:
    """
    Quản lý vòng đời Tenant (Tổ chức).
    Chỉ superadmin mới được phép tạo Tenant.
    """

    def __init__(
        self,
        tenant_repo: AbstractTenantRepository,
        keycloak_adapter: AbstractIdentityProviderPort,
        session: AsyncSession,
        mattermost_adapter: Any = None,
        outline_adapter: Any = None,
    ) -> None:
        self.tenant_repo = tenant_repo
        self.keycloak_adapter = keycloak_adapter
        self.session = session
        self.mattermost_adapter = mattermost_adapter
        self.outline_adapter = outline_adapter

    def _require_superadmin(self, context: TenantContext) -> None:
        if not has_superadmin_role(context.roles):
            raise TenantPermissionError(
                "Chỉ superadmin mới có quyền thực hiện hành động này."
            )

    async def create_tenant(
        self, context: TenantContext, name: str, slug: str, plan: str
    ) -> TenantEntity:
        self._require_superadmin(context)

        # Validate slug
        existing = await self.tenant_repo.get_by_slug(slug)
        if existing:
            raise TenantOnboardingError(f"Tenant với slug '{slug}' đã tồn tại.")

        tenant_id = uuid.uuid4()

        # Trong kiến trúc Proteus, giả định dùng 1 Shared Realm,
        # tạo Group cho mỗi Tenant
        # Hoặc Realm riêng nếu keycloak_realm là slug.
        # Ở đây ta lưu realm = "master" (hoặc từ settings) và tạo Group theo slug.
        # Tạm lưu realm là "proteus"
        realm = "proteus"

        new_tenant = TenantEntity(
            id=tenant_id,
            name=name,
            slug=slug,
            keycloak_realm=realm,
            plan=plan,
            is_active=True,
        )

        # 1. Create in DB
        created_tenant = await self.tenant_repo.create(new_tenant)

        # 2. Create Keycloak Group (Best effort / Saga)
        # Giả định token admin đã có ở adapter hoặc truyền rỗng vì ta đang dùng client
        try:
            # We use client credentials in the adapter now
            await self.keycloak_adapter.create_tenant_group(
                realm=realm,
                group_name=f"tenant_{slug}",
            )
        except Exception as e:
            logger.error("Không thể tạo Keycloak group cho tenant %s: %s", slug, e)
            # Ở môi trường thực tế, nếu gọi KC lỗi, có thể cần rollback hoặc retry sau
            # Ở đây ta rollback giao dịch (nếu dùng chung self.session)
            # Vì AbstractTenantRepository không tự commit, ta có thể không commit.
            msg = f"Lỗi tạo Tenant Group trên Keycloak: {e}"
            raise TenantOnboardingError(msg) from e

        # 3. Tạo Mattermost team riêng (best-effort: chat down không chặn onboarding)
        if self.mattermost_adapter is not None:
            try:
                await ensure_tenant_mattermost_team(
                    self.tenant_repo, self.mattermost_adapter, tenant_id
                )
            except Exception as e:
                logger.warning("Bỏ qua tạo Mattermost team cho tenant %s: %s", slug, e)

        # 4. Khởi tạo cấu trúc tri thức P.A.R.A trên Outline (best-effort, độc lập #875)
        try:
            import asyncio

            from app.adapters.external.outline_adapter import OutlineAdapter

            para_adapter = self.outline_adapter or OutlineAdapter()
            await asyncio.wait_for(
                para_adapter.bootstrap_para_collections(
                    tenant_id=str(tenant_id), tenant_name=name
                ),
                timeout=2.5,
            )
        except Exception as e:
            logger.warning(
                "Bỏ qua khởi tạo không gian tri thức P.A.R.A cho tenant %s: %s",
                slug,
                e,
            )

        return created_tenant

    async def get_tenant(
        self, context: TenantContext, tenant_id: uuid.UUID
    ) -> TenantEntity:
        # User chỉ có quyền lấy thông tin Tenant của chính mình, trừ phi là superadmin
        tenant = await self.tenant_repo.get_by_id(tenant_id)
        if not tenant:
            raise TenantOnboardingError("Tenant không tồn tại.")
        if tenant.id != context.tenant_id and "superadmin" not in context.roles:
            raise TenantPermissionError("Không có quyền truy cập Tenant này.")
        return tenant

    async def update_tenant(
        self, context: TenantContext, tenant_id: uuid.UUID, data: dict[str, Any]
    ) -> TenantEntity:
        from app.core.domain.permissions import has_admin_role

        is_superadmin = "superadmin" in context.roles or "super_admin" in context.roles
        is_own_tenant = str(context.tenant_id) == str(tenant_id)
        if not (is_superadmin or (is_own_tenant and has_admin_role(context.roles))):
            raise TenantPermissionError(
                "Chỉ superadmin hoặc tenant_admin mới có quyền cập nhật Tenant này."
            )

        tenant = await self.tenant_repo.get_by_id(tenant_id)
        if not tenant:
            raise TenantOnboardingError("Tenant không tồn tại.")

        # Loại bỏ trường không cho phép: tenant_admin chỉ được đổi name (#733)
        allowed = ["name", "plan", "is_active"] if is_superadmin else ["name"]
        safe_data = {k: v for k, v in data.items() if k in allowed}

        if not safe_data:
            return tenant

        updated = await self.tenant_repo.update(tenant_id, safe_data)
        return updated

    async def delete_tenant(self, context: TenantContext, tenant_id: uuid.UUID) -> None:
        self._require_superadmin(context)

        tenant = await self.tenant_repo.get_by_id(tenant_id)
        if not tenant:
            raise TenantOnboardingError("Tenant không tồn tại.")

        await self.tenant_repo.soft_delete(tenant_id)

    async def get_integrations(
        self, context: TenantContext
    ) -> list[TenantIntegrationEntity]:
        if "tenant_admin" not in context.roles and "superadmin" not in context.roles:
            raise TenantPermissionError(
                "Chỉ tenant_admin mới có quyền xem integrations."
            )
        integrations = await self.tenant_repo.get_integrations(context.tenant_id)

        import asyncio
        import uuid

        import httpx

        from app.infrastructure.config import settings

        def is_configured(secret: str | None) -> bool:
            if not secret:
                return False
            if secret.startswith("CHANGE_ME"):
                return False
            return True

        # M4: KHÔNG dùng verify=False (MITM). Dùng SSLContext mặc định
        # (verify=True) + reuse 1 connection pool cho mọi check.
        import ssl as _ssl

        _ssl_ctx = _ssl.create_default_context()

        async def check_service(
            client: httpx.AsyncClient, url: str, is_configured_bool: bool
        ) -> bool:
            if not is_configured_bool:
                return False
            if not url:
                return False
            try:
                await client.get(url, timeout=1.5)
                return True
            except Exception:
                return False

        # Prepare config booleans
        kc_config = is_configured(settings.KEYCLOAK_URL)
        mm_config = is_configured(settings.MATTERMOST_BOT_TOKEN) or is_configured(
            settings.MATTERMOST_WEBHOOK_SECRET
        )
        n8n_config = is_configured(settings.N8N_API_KEY)
        mb_config = is_configured(settings.METABASE_SECRET_KEY)

        # M4: reuse 1 pool + gather parallel với overall timeout (5s).
        async with httpx.AsyncClient(verify=_ssl_ctx, timeout=1.5) as _client:
            try:
                kc_active, mm_active, n8n_active, mb_active = await asyncio.wait_for(
                    asyncio.gather(
                        check_service(_client, settings.KEYCLOAK_URL, kc_config),
                        check_service(_client, settings.MATTERMOST_URL, mm_config),
                        check_service(_client, settings.N8N_URL, n8n_config),
                        check_service(
                            _client,
                            settings.METABASE_INTERNAL_URL
                            or settings.METABASE_SITE_URL,
                            mb_config,
                        ),
                    ),
                    timeout=5.0,
                )
            except TimeoutError:
                logger.warning("Kiểm tra integrations timeout sau 5s.")
                kc_active = mm_active = n8n_active = mb_active = False

        sys_integrations = [
            TenantIntegrationEntity(
                id=uuid.uuid4(),
                tenant_id=context.tenant_id,
                provider="keycloak",
                config={"role": "Quản lý Định danh & SSO", "type": "Core Component"},
                is_active=kc_active,
                is_system=True,
            ),
            TenantIntegrationEntity(
                id=uuid.uuid4(),
                tenant_id=context.tenant_id,
                provider="mattermost",
                config={"role": "Nền tảng Chat & Webhook", "type": "Core Component"},
                is_active=mm_active,
                is_system=True,
            ),
            TenantIntegrationEntity(
                id=uuid.uuid4(),
                tenant_id=context.tenant_id,
                provider="n8n",
                config={"role": "Workflow Automation", "type": "Core Component"},
                is_active=n8n_active,
                is_system=True,
            ),
            TenantIntegrationEntity(
                id=uuid.uuid4(),
                tenant_id=context.tenant_id,
                provider="metabase",
                config={"role": "Data Analytics & BI", "type": "Core Component"},
                is_active=mb_active,
                is_system=True,
            ),
        ]

        # Override system integrations if the tenant has provided their own
        db_providers = {integration.provider for integration in integrations}
        filtered_sys_integrations = [
            si for si in sys_integrations if si.provider not in db_providers
        ]

        return [
            _mask_integration_entity(item)
            for item in (filtered_sys_integrations + integrations)
        ]

    async def add_integration(
        self, context: TenantContext, provider: str, config: dict[str, Any]
    ) -> TenantIntegrationEntity:
        if "tenant_admin" not in context.roles and "superadmin" not in context.roles:
            raise TenantPermissionError(
                "Chỉ tenant_admin mới có quyền thêm integration."
            )
        integration = TenantIntegrationEntity(
            id=uuid.uuid4(),
            tenant_id=context.tenant_id,
            provider=provider,
            config=dict(config) if isinstance(config, dict) else config,
            is_active=True,
        )
        saved = await self.tenant_repo.add_integration(integration)
        return _mask_integration_entity(saved)
