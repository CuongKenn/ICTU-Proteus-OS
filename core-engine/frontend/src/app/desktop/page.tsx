// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Windows 11 Enterprise Desktop Mode — Proteus OS
// Môi trường đa cửa sổ chuẩn Fluent Design (Start Menu, Taskbar, Snap Layouts, Copilot Dock).

import type { Metadata } from "next";
import { WindowsDesktopShell } from "@/components/desktop/WindowsDesktopShell";

export const metadata: Metadata = {
  title: "Windows 11 Desktop — Proteus OS",
  description:
    "Không gian làm việc đa cửa sổ chuẩn Windows 11 Fluent Design tích hợp Snap Layouts, Proteus Copilot AI và Micro-Frontend.",
};

export default function DesktopModePage() {
  return <WindowsDesktopShell />;
}
