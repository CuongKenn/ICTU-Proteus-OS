// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Proteus OS Desktop Environment — ICTU Digital Operating System
// Môi trường Hệ điều hành đa cửa sổ (Start Menu, Taskbar, Snap Layouts, Proteus AI Dock).

import type { Metadata } from "next";
import { WindowsDesktopShell } from "@/components/desktop/WindowsDesktopShell";

export const metadata: Metadata = {
  title: "Proteus OS — Môi trường Hệ điều hành Số ICTU",
  description:
    "Không gian làm việc đa cửa sổ Hệ điều hành Proteus OS tích hợp Snap Layouts, Proteus AI và Micro-Frontend.",
};

export default function DesktopModePage() {
  return <WindowsDesktopShell />;
}
