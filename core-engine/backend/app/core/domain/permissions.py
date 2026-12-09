# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Core Domain — Permission helpers (single source of truth).
# DB tồn tại 2 format permissions (list ["*"] và dict {"mod": [...]})
# nên mọi check quyền phải đi qua helper này thay vì so sánh inline.

from __future__ import annotations

DIRECTOR_ROLES: frozenset[str] = frozenset(
    {
        "general_manager",
        "director",
        "principal",
        "giam_doc",
        "ban_giam_doc",
        "ceo",
    }
)
"""Các vai trò Ban Giám đốc mặc định mang quyền Super Admin."""

SUPERADMIN_ROLES: frozenset[str] = (
    frozenset({"superadmin", "super_admin"}) | DIRECTOR_ROLES
)
"""Các vai trò Super Admin cấp cao (bao gồm Ban Giám đốc)."""

ADMIN_ROLES: tuple[str, ...] = (
    "superadmin",
    "super_admin",
    "tenant_admin",
    "general_manager",
    "director",
    "principal",
    "giam_doc",
    "ban_giam_doc",
    "ceo",
)
"""Role được bypass mọi kiểm tra permission chi tiết."""

_ADMIN_ROLES_SET: frozenset[str] = frozenset(ADMIN_ROLES)

_WILDCARDS: frozenset[str] = frozenset({"*", "*:*"})
"""Wildcard liệt kê mọi quyền (dạng list ["*"] hoặc dict {"*": ["*"]})."""


def _normalize_role(role: str) -> str:
    return str(role or "").strip().lower().replace("-", "_")


def has_admin_role(roles: list[str] | tuple[str, ...]) -> bool:
    """True nếu user mang role quản trị (bypass permission chi tiết)."""
    return any(_normalize_role(r) in _ADMIN_ROLES_SET for r in (roles or ()))


def has_superadmin_role(roles: list[str] | tuple[str, ...]) -> bool:
    """True nếu user mang role superadmin hoặc vai trò Ban Giám đốc."""
    return any(_normalize_role(r) in SUPERADMIN_ROLES for r in (roles or ()))


def has_wildcard_permission(permissions: list[str]) -> bool:
    """True nếu danh sách permission đã flatten chứa wildcard."""
    return any(p in _WILDCARDS for p in permissions)


def plugin_permission_prefixes(
    plugin_code: str, action_prefix: str | None = None
) -> tuple[str, ...]:
    """Sinh các prefix hợp lệ của plugin (hỗ trợ cả single-word và multi-word slug)."""
    stem = (plugin_code or "").removesuffix("-module")
    parts = [p for p in stem.split("-") if p]
    raw_candidates: list[str] = []
    if action_prefix:
        raw_candidates.append(action_prefix)
        raw_candidates.append(action_prefix.replace("-", "_"))
    if parts:
        raw_candidates.append(parts[0])
    if len(parts) >= 2:
        raw_candidates.append("_".join(parts[:2]))
        raw_candidates.append("-".join(parts[:2]))
    if stem:
        raw_candidates.append(stem.replace("-", "_"))
        raw_candidates.append(stem)

    unique: list[str] = []
    for item in raw_candidates:
        cleaned = item.strip()
        if cleaned and cleaned not in unique:
            unique.append(cleaned)
    return tuple(unique)


def filter_plugin_permissions(
    permissions: list[str],
    plugin_code: str,
    action_prefix: str | None = None,
) -> list[str]:
    """Lọc các permission thuộc về plugin (khớp `<pfx>:*` hoặc `<pfx>.*`)."""
    prefixes = plugin_permission_prefixes(plugin_code, action_prefix=action_prefix)
    matched: list[str] = []
    for perm in permissions:
        perm_str = str(perm)
        if any(
            perm_str.startswith(f"{pfx}:") or perm_str.startswith(f"{pfx}.")
            for pfx in prefixes
        ):
            matched.append(perm_str)
    return matched


def can_access_plugin(
    roles: list[str] | tuple[str, ...],
    permissions: list[str],
    plugin_code: str,
    plugin_roles: list[str] | tuple[str, ...] | None = None,
) -> bool:
    """Kiểm tra user có vai trò/quyền gắn với plugin cụ thể hay không (fail-closed)."""
    if has_admin_role(roles) or has_wildcard_permission(permissions):
        return True
    user_roles_lower = {str(r).strip().lower() for r in (roles or ()) if r}
    for req_role in plugin_roles or ():
        clean = str(req_role).strip().lower()
        if clean and clean in user_roles_lower:
            return True
    return bool(filter_plugin_permissions(permissions, plugin_code))
