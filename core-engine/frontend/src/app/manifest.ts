// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/launchpad",
    name: "Proteus OS — Hệ điều hành Quản trị Đa năng",
    short_name: "Proteus OS",
    description:
      "Hệ điều hành quản trị đa năng tích hợp AI, Workflow tự động hóa, Bản sao số & Phê duyệt HITL.",
    start_url: "/launchpad?source=pwa",
    scope: "/",
    display: "standalone",
    display_override: ["window-controls-overlay", "standalone", "minimal-ui"],
    orientation: "any",
    background_color: "#F4F3EF",
    theme_color: "#2563EB",
    lang: "vi",
    categories: ["business", "productivity", "utilities"],
    icons: [
      {
        src: "/icons/icon-192x192.png",
        sizes: "192x192",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/icons/icon-512x512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/icons/icon-maskable-192x192.png",
        sizes: "192x192",
        type: "image/png",
        purpose: "maskable",
      },
      {
        src: "/icons/icon-maskable-512x512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
    shortcuts: [
      {
        name: "Phê duyệt HITL",
        short_name: "Phê duyệt",
        description: "Mở hộp thư phê duyệt lệnh AI và quy trình",
        url: "/approvals",
        icons: [
          {
            src: "/icons/icon-192x192.png",
            sizes: "192x192",
            type: "image/png",
          },
        ],
      },
      {
        name: "Proteus AI",
        short_name: "AI",
        description: "Trợ lý điều phối AI doanh nghiệp",
        url: "/ai",
        icons: [
          {
            src: "/icons/icon-192x192.png",
            sizes: "192x192",
            type: "image/png",
          },
        ],
      },
      {
        name: "Bản sao số",
        short_name: "Digital Twin",
        description: "Trung tâm giám sát bản sao số NGSI-LD",
        url: "/digital-twin",
        icons: [
          {
            src: "/icons/icon-192x192.png",
            sizes: "192x192",
            type: "image/png",
          },
        ],
      },
      {
        name: "Marketplace",
        short_name: "Marketplace",
        description: "Quản lý và cài đặt phân hệ nghiệp vụ",
        url: "/marketplace",
        icons: [
          {
            src: "/icons/icon-192x192.png",
            sizes: "192x192",
            type: "image/png",
          },
        ],
      },
    ],
  };
}
