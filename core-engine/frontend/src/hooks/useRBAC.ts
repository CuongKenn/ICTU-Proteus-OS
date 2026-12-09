// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { useState, useEffect, useCallback } from 'react';
import { useAuthStore } from '@/store/authStore';
import api from '@/lib/api';
import { logger } from '@/lib/logger';

const SUPERADMIN_ROLE_LIST = [
  'superadmin',
  'super_admin',
  'general_manager',
  'director',
  'principal',
  'giam_doc',
  'ban_giam_doc',
  'ceo',
] as const;

const SUPERADMIN_ROLES = new Set<string>(SUPERADMIN_ROLE_LIST);

const ADMIN_ROLES = new Set<string>([
  'admin',
  'tenant_admin',
  'system_admin',
  ...SUPERADMIN_ROLE_LIST,
]);

const normalizeRole = (role: string): string =>
  String(role || '').trim().toLowerCase().replace(/-/g, '_');

export interface PluginAccessTarget {
  code_name?: string;
  codeName?: string;
  roles?: string[];
  requiredRoles?: string[];
}

export function pluginPermissionPrefixes(codeName: string): string[] {
  const stem = (codeName || '').replace(/-module$/, '');
  const parts = stem.split('-').filter(Boolean);
  const candidates: string[] = [];
  if (parts.length > 0) candidates.push(parts[0]);
  if (parts.length >= 2) {
    candidates.push(`${parts[0]}_${parts[1]}`);
    candidates.push(`${parts[0]}-${parts[1]}`);
  }
  if (stem) {
    candidates.push(stem.replace(/-/g, '_'));
    candidates.push(stem);
  }
  return Array.from(new Set(candidates.filter(Boolean)));
}

/**
 * Hook custom để kiểm tra Role và Permission (RBAC) trên Frontend.
 */
export const useRBAC = () => {
  const { user, hasRole } = useAuthStore();
  const [permissions, setPermissions] = useState<string[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  const fetchPermissions = useCallback(async () => {
    if (!user || !user.roles || user.roles.length === 0) {
      setPermissions([]);
      setIsLoading(false);
      return;
    }

    // Nếu người dùng có role admin/tenant_admin/system_admin/Ban Giám đốc thì luôn có toàn quyền
    const hasAdminRole = user.roles.some((r) => ADMIN_ROLES.has(normalizeRole(r)));
    if (hasAdminRole) {
      setPermissions(['*']); // Wildcard permission cho Admin
      setIsLoading(false);
      return;
    }

    try {
      // Ưu tiên fetch từ /v1/users/me/permissions để không cần quyền roles.read (#733)
      try {
        const myPermsRes = await api.get('/v1/users/me/permissions');
        if (Array.isArray(myPermsRes.data) && myPermsRes.data.length > 0 && typeof myPermsRes.data[0] === 'string') {
          const perms = new Set<string>();
          myPermsRes.data.forEach((p: any) => {
            if (typeof p === 'string') {
              perms.add(p);
              perms.add(p.replace(/:/g, '.'));
              perms.add(p.replace(/\./g, ':'));
            }
          });
          setPermissions(Array.from(perms));
          setIsLoading(false);
          return;
        }
      } catch (meErr) {
        logger.debug('Fallback sang /v1/roles:', meErr);
      }

      // Cố gắng fetch từ API Roles
      const res = await api.get('/v1/roles');
      const allRoles = Array.isArray(res.data) ? res.data : [];
      const userRoles = allRoles.filter(
        (r: any) =>
          user.roles.includes(r.name) ||
          user.roles.includes(r.display_name) ||
          user.roles.includes(r.code_name)
      );

      const perms = new Set<string>();
      userRoles.forEach((r: any) => {
        if (!r.permissions) return;
        if (Array.isArray(r.permissions)) {
          r.permissions.forEach((p: any) => {
            if (typeof p === 'string') {
              perms.add(p);
              // Normalize dot and colon
              perms.add(p.replace(/:/g, '.'));
              perms.add(p.replace(/\./g, ':'));
            }
          });
        } else if (typeof r.permissions === 'object') {
          Object.entries(r.permissions).forEach(([mod, actions]) => {
            if (Array.isArray(actions)) {
              actions.forEach((act) => {
                perms.add(`${mod}:${act}`);
                perms.add(`${mod}.${act}`);
              });
            } else if (typeof actions === 'string') {
              perms.add(`${mod}:${actions}`);
              perms.add(`${mod}.${actions}`);
            }
          });
        }
      });
      setPermissions(Array.from(perms));
    } catch (err) {
      logger.warn("Could not fetch specific permissions for roles, relying on Role names only.");
      setPermissions([]);
    } finally {
      setIsLoading(false);
    }
  }, [user]);

  useEffect(() => {
    fetchPermissions();
  }, [fetchPermissions]);

  const hasPermission = useCallback(
    (requiredPermission: string) => {
      // 1. Wildcard toàn quyền
      if (
        permissions.includes('*') ||
        permissions.includes('*:*') ||
        permissions.includes('*.*')
      ) {
        return true;
      }

      // 2. Exact match
      if (permissions.includes(requiredPermission)) return true;

      // 3. Chuẩn hóa dot (.) và colon (:)
      const normalizedWithDot = requiredPermission.replace(/:/g, '.');
      const normalizedWithColon = requiredPermission.replace(/\./g, ':');
      if (
        permissions.includes(normalizedWithDot) ||
        permissions.includes(normalizedWithColon)
      ) {
        return true;
      }

      // 4. Wildcard theo resource (vd: "plugins:*" hoặc "plugins.*")
      const parts = requiredPermission.includes(':')
        ? requiredPermission.split(':')
        : requiredPermission.split('.');
      if (parts.length >= 2) {
        const resource = parts[0];
        if (
          permissions.includes(`${resource}:*`) ||
          permissions.includes(`${resource}.*`)
        ) {
          return true;
        }
      }

      return false;
    },
    [permissions]
  );

  const isSuperAdmin = Boolean(
    user?.roles?.some((r) => SUPERADMIN_ROLES.has(normalizeRole(r)))
  );

  const isAdmin = Boolean(
    user?.roles?.some((r) => ADMIN_ROLES.has(normalizeRole(r))) ||
      permissions.includes('*') ||
      permissions.includes('*:*') ||
      permissions.includes('*.*')
  );

  const canAccessPlugin = useCallback(
    (plugin: PluginAccessTarget) => {
      if (isAdmin) return true;
      const userRolesLower = new Set(
        (user?.roles || []).map((r) => String(r).trim().toLowerCase()).filter(Boolean)
      );
      const reqRoles = plugin.roles || plugin.requiredRoles || [];
      if (reqRoles.some((r) => userRolesLower.has(String(r).trim().toLowerCase()))) {
        return true;
      }
      const code = plugin.code_name || plugin.codeName || '';
      const prefixes = pluginPermissionPrefixes(code);
      if (prefixes.length === 0) return false;
      return permissions.some((perm) =>
        prefixes.some((pfx) => perm.startsWith(`${pfx}:`) || perm.startsWith(`${pfx}.`))
      );
    },
    [isAdmin, user, permissions]
  );

  const canManagePlugin = useCallback(
    (plugin: PluginAccessTarget) => {
      if (isAdmin) return true;
      return hasPermission('plugins:install') && canAccessPlugin(plugin);
    },
    [isAdmin, hasPermission, canAccessPlugin]
  );

  const canUsePluginStudio = Boolean(isAdmin || hasPermission('plugins.studio'));
  const canDeleteStudioPlugin = isSuperAdmin;

  return {
    roles: user?.roles || [],
    permissions,
    isAdmin,
    isSuperAdmin,
    hasRole,
    hasPermission,
    canAccessPlugin,
    canManagePlugin,
    canUsePluginStudio,
    canDeleteStudioPlugin,
    isLoading,
  };
};
