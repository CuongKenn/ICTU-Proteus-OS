// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useState } from "react";
import { Sidebar } from "@/components/Sidebar";
import { Topbar } from "@/components/Topbar";
import { AIChatWidget } from "@/components/AIChatWidget";
import { useSession } from "next-auth/react";
import { usePathname } from "next/navigation";
import { useNotifications } from "@/hooks/useNotifications";
import { PwaStatusBanners } from "@/components/pwa/PwaStatusBanners";

export function AppShell({ children }: { children: React.ReactNode }) {
  const { data: session } = useSession();
  const pathname = usePathname();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const currentUserId =
    (session?.user as { id?: string } | undefined)?.id ?? null;
  const currentUserEmail = session?.user?.email ?? null;

  useNotifications(Boolean(session), currentUserId, currentUserEmail);

  return (
    <div className="flex h-[100dvh] overflow-hidden bg-paper text-ink pwa-safe-shell">
      <Sidebar
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <Topbar onOpenMobileMenu={() => setMobileMenuOpen(true)} />
        <PwaStatusBanners />
        <main className="relative z-0 flex-1 overflow-y-auto bg-paper">
          {children}
        </main>
      </div>
      {session && pathname !== "/ai" && <AIChatWidget mode="floating" />}
    </div>
  );
}
