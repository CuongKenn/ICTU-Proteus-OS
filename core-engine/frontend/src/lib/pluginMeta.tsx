// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import {
  Blocks,
  Calendar,
  FileText,
  FolderKanban,
  Gauge,
  Handshake,
  Headphones,
  Laptop,
  ShoppingCart,
  Users,
  Wallet,
} from "lucide-react";

const PLUGIN_DISPLAY_NAMES: Record<string, string> = {
  "asset-module": "Quản lý Tài sản Thiết bị",
  "hr-module": "HR Core",
  "it-helpdesk-module": "IT Service Desk",
  "finance-module": "Tài chính Kế toán",
  "project-module": "Quản lý Dự án",
  "crm-module": "Quản lý Khách hàng (CRM)",
  "document-module": "Quản lý Văn bản",
  "meeting-module": "Quản lý Phòng họp",
  "procurement-module": "Mua sắm & Đấu thầu",
  "maturity-assessment": "Đánh giá Độ chín Số (HPDI)",
};

export interface PluginVisualSpec {
  icon: React.ReactNode;
  accentColor: string;
  surfaceBg: string;
}

export function getPluginDisplayName(codeName: string): string {
  const key = codeName.trim().toLowerCase();
  if (PLUGIN_DISPLAY_NAMES[key]) return PLUGIN_DISPLAY_NAMES[key];
  return codeName.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function getPluginVisual(
  codeName?: string,
  category?: string,
  iconClassName = "w-5 h-5"
): PluginVisualSpec {
  const code = (codeName || "").trim().toLowerCase();
  const cat = (category || "").trim().toLowerCase();

  if (code.includes("asset")) {
    return {
      icon: <Laptop className={iconClassName} strokeWidth={1.75} />,
      accentColor: "var(--accent)",
      surfaceBg: "var(--accent-soft)",
    };
  }
  if (code.includes("hr") || cat === "hr") {
    return {
      icon: <Users className={iconClassName} strokeWidth={1.75} />,
      accentColor: "var(--violet)",
      surfaceBg: "var(--violet-fill)",
    };
  }
  if (code.includes("helpdesk") || cat === "it") {
    return {
      icon: <Headphones className={iconClassName} strokeWidth={1.75} />,
      accentColor: "var(--cyan)",
      surfaceBg: "var(--cyan-fill)",
    };
  }
  if (code.includes("finance") || cat === "finance") {
    return {
      icon: <Wallet className={iconClassName} strokeWidth={1.75} />,
      accentColor: "var(--emerald)",
      surfaceBg: "var(--emerald-fill)",
    };
  }
  if (code.includes("project") || cat === "operations") {
    return {
      icon: <FolderKanban className={iconClassName} strokeWidth={1.75} />,
      accentColor: "var(--amber)",
      surfaceBg: "var(--amber-fill)",
    };
  }
  if (code.includes("crm") || cat === "crm") {
    return {
      icon: <Handshake className={iconClassName} strokeWidth={1.75} />,
      accentColor: "var(--accent)",
      surfaceBg: "var(--accent-soft)",
    };
  }
  if (code.includes("document")) {
    return {
      icon: <FileText className={iconClassName} strokeWidth={1.75} />,
      accentColor: "var(--violet)",
      surfaceBg: "var(--violet-fill)",
    };
  }
  if (code.includes("meeting")) {
    return {
      icon: <Calendar className={iconClassName} strokeWidth={1.75} />,
      accentColor: "var(--cyan)",
      surfaceBg: "var(--cyan-fill)",
    };
  }
  if (code.includes("procurement")) {
    return {
      icon: <ShoppingCart className={iconClassName} strokeWidth={1.75} />,
      accentColor: "var(--amber)",
      surfaceBg: "var(--amber-fill)",
    };
  }
  if (code.includes("maturity") || cat === "analytics") {
    return {
      icon: <Gauge className={iconClassName} strokeWidth={1.75} />,
      accentColor: "var(--emerald)",
      surfaceBg: "var(--emerald-fill)",
    };
  }

  return {
    icon: <Blocks className={iconClassName} strokeWidth={1.75} />,
    accentColor: "var(--accent)",
    surfaceBg: "var(--accent-soft)",
  };
}
