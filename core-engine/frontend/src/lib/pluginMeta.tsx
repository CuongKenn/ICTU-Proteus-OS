// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import {
  Blocks,
  Calendar,
  Car,
  FileText,
  FlaskConical,
  FolderKanban,
  Gauge,
  GraduationCap,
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
  iconGradient: string;
  domainLabel: string;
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

  if (code.includes("maturity") || code.includes("hpdi") || cat === "analytics") {
    return {
      icon: <Gauge className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--emerald)",
      surfaceBg: "var(--emerald-fill)",
      iconGradient: "linear-gradient(135deg, #10b981 0%, #0d9488 100%)",
      domainLabel: "Đo lường & Phân tích",
    };
  }
  if (code.includes("lab") || code.includes("equipment")) {
    return {
      icon: <FlaskConical className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--cyan)",
      surfaceBg: "var(--cyan-fill)",
      iconGradient: "linear-gradient(135deg, #06b6d4 0%, #2563eb 100%)",
      domainLabel: "Hạ tầng & Phòng Lab",
    };
  }
  if (code.includes("asset")) {
    return {
      icon: <Laptop className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--accent)",
      surfaceBg: "var(--accent-soft)",
      iconGradient: "linear-gradient(135deg, #0ea5e9 0%, #2563eb 100%)",
      domainLabel: "Tài sản & Thiết bị",
    };
  }
  if (code.includes("training") || code.includes("lms") || code.includes("edu")) {
    return {
      icon: <GraduationCap className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--violet)",
      surfaceBg: "var(--violet-fill)",
      iconGradient: "linear-gradient(135deg, #8b5cf6 0%, #ec4899 100%)",
      domainLabel: "Nhân sự & Đào tạo",
    };
  }
  if (code.includes("hr") || cat === "hr") {
    return {
      icon: <Users className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--violet)",
      surfaceBg: "var(--violet-fill)",
      iconGradient: "linear-gradient(135deg, #a855f7 0%, #6366f1 100%)",
      domainLabel: "Nhân sự & Đào tạo",
    };
  }
  if (code.includes("helpdesk") || code.includes("ticket") || cat === "it") {
    return {
      icon: <Headphones className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--cyan)",
      surfaceBg: "var(--cyan-fill)",
      iconGradient: "linear-gradient(135deg, #06b6d4 0%, #0284c7 100%)",
      domainLabel: "CNTT & Hỗ trợ",
    };
  }
  if (code.includes("finance") || code.includes("expense") || code.includes("advance") || cat === "finance") {
    return {
      icon: <Wallet className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--emerald)",
      surfaceBg: "var(--emerald-fill)",
      iconGradient: "linear-gradient(135deg, #10b981 0%, #059669 100%)",
      domainLabel: "Tài chính & Kế toán",
    };
  }
  if (code.includes("vehicle") || code.includes("fleet") || code.includes("dispatch") || code.includes("car")) {
    return {
      icon: <Car className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--cyan)",
      surfaceBg: "var(--cyan-fill)",
      iconGradient: "linear-gradient(135deg, #0284c7 0%, #4f46e5 100%)",
      domainLabel: "Điều hành & Hậu cần",
    };
  }
  if (code.includes("procurement") || code.includes("purchase")) {
    return {
      icon: <ShoppingCart className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--amber)",
      surfaceBg: "var(--amber-fill)",
      iconGradient: "linear-gradient(135deg, #f59e0b 0%, #d97706 100%)",
      domainLabel: "Mua sắm & Hợp đồng",
    };
  }
  if (code.includes("contract") || code.includes("crm") || cat === "crm") {
    return {
      icon: <Handshake className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--accent)",
      surfaceBg: "var(--accent-soft)",
      iconGradient: "linear-gradient(135deg, #3b82f6 0%, #4f46e5 100%)",
      domainLabel: "Mua sắm & Hợp đồng",
    };
  }
  if (code.includes("project") || code.includes("task") || cat === "operations") {
    return {
      icon: <FolderKanban className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--amber)",
      surfaceBg: "var(--amber-fill)",
      iconGradient: "linear-gradient(135deg, #f97316 0%, #ea580c 100%)",
      domainLabel: "Điều hành & Dự án",
    };
  }
  if (code.includes("document")) {
    return {
      icon: <FileText className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--violet)",
      surfaceBg: "var(--violet-fill)",
      iconGradient: "linear-gradient(135deg, #8b5cf6 0%, #6d28d9 100%)",
      domainLabel: "Văn bản & Tri thức",
    };
  }
  if (code.includes("meeting")) {
    return {
      icon: <Calendar className={iconClassName} strokeWidth={1.85} />,
      accentColor: "var(--cyan)",
      surfaceBg: "var(--cyan-fill)",
      iconGradient: "linear-gradient(135deg, #06b6d4 0%, #0891b2 100%)",
      domainLabel: "Điều hành & Dự án",
    };
  }

  return {
    icon: <Blocks className={iconClassName} strokeWidth={1.85} />,
    accentColor: "var(--accent)",
    surfaceBg: "var(--accent-soft)",
    iconGradient: "linear-gradient(135deg, #2563eb 0%, #4f46e5 100%)",
    domainLabel: category || "Phân hệ Nghiệp vụ",
  };
}
