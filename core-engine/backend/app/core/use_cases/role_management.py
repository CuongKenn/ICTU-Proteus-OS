# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

import uuid

from app.adapters.repositories.role_repo import RoleRepository
from app.core.domain.role_templates import get_template, list_templates
from app.infrastructure.models import RoleModel, UserRoleModel

RESERVED_SYSTEM_ROLE_NAMES: frozenset[str] = frozenset(
    {
        "superadmin",
        "super_admin",
        "proteus_admin",
        "system_admin",
        "realm-admin",
        "admin",
    }
)


def is_reserved_system_role_name(name: str | None) -> bool:
    norm = str(name or "").strip().lower()
    return norm in RESERVED_SYSTEM_ROLE_NAMES


class RoleManagementUseCase:
    """
    Use Case: Quản lý Roles & Permissions.
    """

    def __init__(self, role_repo: RoleRepository, user_repo=None):
        self.role_repo = role_repo
        self.user_repo = user_repo

    async def create_role(self, tenant_id: uuid.UUID, role_data: dict) -> RoleModel:
        if is_reserved_system_role_name(role_data.get("name")):
            raise ValueError(
                f"Không được phép tạo vai trò hệ thống dành riêng '{role_data.get('name')}'."
            )
        role_data["tenant_id"] = tenant_id
        role = await self.role_repo.create_role(role_data)
        if hasattr(self.role_repo, "commit"):
            await self.role_repo.commit()
        return role

    async def get_role(
        self, role_id: uuid.UUID, tenant_id: uuid.UUID
    ) -> RoleModel | None:
        return await self.role_repo.get_role(role_id, tenant_id)

    async def update_role(
        self, role_id: uuid.UUID, tenant_id: uuid.UUID, update_data: dict
    ) -> RoleModel:
        if "name" in update_data and is_reserved_system_role_name(
            update_data.get("name")
        ):
            raise ValueError(
                f"Không được phép đổi tên thành vai trò hệ thống '{update_data.get('name')}'."
            )
        # Prevent updating tenant_id or id
        update_data.pop("id", None)
        update_data.pop("tenant_id", None)
        role = await self.role_repo.update_role(role_id, tenant_id, update_data)
        if hasattr(self.role_repo, "commit"):
            await self.role_repo.commit()
        return role

    async def delete_role(self, role_id: uuid.UUID, tenant_id: uuid.UUID) -> None:
        await self.role_repo.delete_role(role_id, tenant_id)
        if hasattr(self.role_repo, "commit"):
            await self.role_repo.commit()

    async def list_roles(self, tenant_id: uuid.UUID) -> list[RoleModel]:
        return await self.role_repo.list_by_tenant(tenant_id)

    def list_role_templates(self) -> list[dict]:
        """Liệt kê template role theo loại tổ chức."""
        return list_templates()

    async def apply_role_template(
        self, tenant_id: uuid.UUID, template_key: str
    ) -> dict[str, list[str]]:
        """
        Tạo các role còn thiếu từ template (idempotent theo name).
        Trả về {created: [...], skipped: [...]}.
        """
        template = get_template(template_key)
        if not template:
            raise ValueError(f"Template '{template_key}' không tồn tại.")
        existing = {r.name for r in await self.role_repo.list_by_tenant(tenant_id)}
        created, skipped = [], []
        for role in template["roles"]:
            if role["name"] in existing:
                skipped.append(role["name"])
                continue
            await self.role_repo.create_role(
                {
                    "tenant_id": tenant_id,
                    "name": role["name"],
                    "display_name": role["display_name"],
                    "description": role.get("description", ""),
                    "permissions": role.get("permissions", []),
                }
            )
            created.append(role["name"])
        if hasattr(self.role_repo, "commit"):
            await self.role_repo.commit()
        return {"created": created, "skipped": skipped}

    async def assign_role_to_user(
        self,
        user_id: uuid.UUID,
        role_id: uuid.UUID,
        granted_by: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> UserRoleModel:
        # Validate role exists and belongs to tenant
        role = await self.role_repo.get_role(role_id, tenant_id)
        if not role:
            raise ValueError(f"Role {role_id} not found in tenant {tenant_id}")
        # C5: chặn cross-tenant — target user phải cùng tenant.
        if self.user_repo is not None:
            target = await self.user_repo.get(user_id)
            if not target:
                raise ValueError(f"User {user_id} not found")
            if str(target.tenant_id) != str(tenant_id):
                raise PermissionError(
                    "Không có quyền gán role cho user thuộc tenant khác."
                )

        admin_internal_id = None
        if self.user_repo and granted_by:
            admin_user = await self.user_repo.get_by_keycloak_id(granted_by)
            if admin_user:
                admin_internal_id = admin_user.id

        user_role = await self.role_repo.assign_role(
            user_id, role_id, admin_internal_id
        )
        if hasattr(self.role_repo, "commit"):
            await self.role_repo.commit()
        return user_role

    async def revoke_role_from_user(
        self, user_id: uuid.UUID, role_id: uuid.UUID, tenant_id: uuid.UUID
    ) -> None:
        # Validate role exists and belongs to tenant
        role = await self.role_repo.get_role(role_id, tenant_id)
        if not role:
            raise ValueError(f"Role {role_id} not found in tenant {tenant_id}")
        # C5: chặn cross-tenant — target user phải cùng tenant.
        if self.user_repo is not None:
            target = await self.user_repo.get(user_id)
            if not target:
                raise ValueError(f"User {user_id} not found")
            if str(target.tenant_id) != str(tenant_id):
                raise PermissionError(
                    "Không có quyền thu hồi role của user thuộc tenant khác."
                )

        await self.role_repo.revoke_role(user_id, role_id)
        if hasattr(self.role_repo, "commit"):
            await self.role_repo.commit()
