// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useState } from "react";
import { SettingsTabs } from "@/components/settings/SettingsTabs";
import { ProfileTab } from "@/components/settings/ProfileTab";
import { Settings, ShieldCheck } from "lucide-react";
import { AppearanceTab } from "@/components/settings/AppearanceTab";
import { TenantTab } from "@/components/settings/TenantTab";
import { IntegrationsTab } from "@/components/settings/IntegrationsTab";
import { KnowledgeTab } from "@/components/settings/KnowledgeTab";
import { AITemplatesTab } from "@/components/settings/AITemplatesTab";
import { SecurityTab } from "@/components/settings/SecurityTab";
import { PrivacyTab } from "@/components/settings/PrivacyTab";
import { AuditLogsTab } from "@/components/settings/AuditLogsTab";
import { AboutTab } from "@/components/settings/AboutTab";
import { UsersTab } from "@/components/settings/UsersTab";
import { RolesTab } from "@/components/settings/RolesTab";
import { PwaSettingsSection } from "@/components/pwa/PwaSettingsSection";
import { useSession } from "next-auth/react";

export type SettingsTabId =
  | "profile"
  | "tenant"
  | "users"
  | "roles"
  | "appearance"
  | "pwa"
  | "integrations"
  | "knowledge"
  | "ai-templates"
  | "security"
  | "privacy"
  | "audit-logs"
  | "about";

export const SettingsClient = () => {
  const [activeTab, setActiveTab] = useState<SettingsTabId>("profile");
  const { data: session } = useSession();

  const renderActiveTab = () => {
    switch (activeTab) {
      case "profile":
        return <ProfileTab session={session} />;
      case "tenant":
        return <TenantTab />;
      case "users":
        return <UsersTab />;
      case "roles":
        return <RolesTab />;
      case "integrations":
        return <IntegrationsTab />;
      case "knowledge":
        return <KnowledgeTab />;
      case "ai-templates":
        return <AITemplatesTab />;
      case "appearance":
        return <AppearanceTab />;
      case "pwa":
        return <PwaSettingsSection />;
      case "security":
        return <SecurityTab />;
      case "privacy":
        return <PrivacyTab />;
      case "audit-logs":
        return <AuditLogsTab />;
      case "about":
        return <AboutTab />;
      default:
        return (
          <div className="flex flex-col items-center justify-center h-64 rounded-xl border border-dashed border-line-hi">
            <Settings className="w-10 h-10 mb-3 text-ghost" />
            <p className="text-sm text-muted">Tính năng này đang trong quá trình phát triển.</p>
          </div>
        );
    }
  };

  return (
    <div className="w-full max-w-[1220px] mx-auto px-4 sm:px-6 lg:px-8 py-6 md:py-8 space-y-6">
      <div className="card relative overflow-hidden p-5 md:p-6">
        <div
          className="absolute inset-x-0 top-0 h-1"
          style={{
            background:
              "linear-gradient(90deg, #2563eb 0%, #6366f1 55%, #06b6d4 100%)",
          }}
        />
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div
              className="w-12 h-12 rounded-2xl flex items-center justify-center text-white shrink-0 shadow-md"
              style={{
                background: "linear-gradient(135deg, #2563eb 0%, #4f46e5 100%)",
              }}
            >
              <Settings className="w-6 h-6" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl md:text-2xl font-heading font-bold tracking-tight text-ink">
                  Cài đặt hệ thống
                </h1>
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/20">
                  <ShieldCheck className="w-3.5 h-3.5" />
                  Zero-Trust RBAC &amp; NĐ13
                </span>
              </div>
              <p className="text-sm text-muted mt-1">
                Quản lý hồ sơ, tổ chức (Tenant), phân quyền RBAC, kết nối dịch vụ SSO và kho tri thức Proteus AI.
              </p>
            </div>
          </div>
          {session?.user?.email && (
            <div className="hidden lg:flex flex-col items-end text-right shrink-0">
              <span className="text-xs font-semibold text-ink">
                {session.user.name || "Quản trị viên"}
              </span>
              <span className="text-[11px] font-mono text-dim">
                {session.user.email}
              </span>
            </div>
          )}
        </div>
      </div>

      <div className="flex flex-col md:flex-row gap-6 items-start">
        <div className="w-full md:w-64 shrink-0 md:sticky md:top-6">
          <SettingsTabs activeTab={activeTab} onChangeTab={setActiveTab} />
        </div>
        <div className="flex-1 min-w-0 w-full">
          <div className="card relative overflow-hidden p-6 md:p-7 min-h-[520px]">
            {renderActiveTab()}
          </div>
        </div>
      </div>
    </div>
  );
};
