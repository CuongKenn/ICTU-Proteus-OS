// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useState } from "react";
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
  const [isOsWindow, setIsOsWindow] = useState(false);

  useEffect(() => {
    try {
      const embeddedByName =
        typeof window.name === "string" &&
        window.name.startsWith("proteus-win11-");
      const embeddedByQuery =
        new URLSearchParams(window.location.search).get("osWindow") === "1";
      if (embeddedByName || embeddedByQuery) {
        document.documentElement.classList.add("os-window-embed");
        setIsOsWindow(true);
      }
    } catch {
      // Ignore browser context restrictions
    }
  }, []);

  const currentUserId =
    (session?.user as { id?: string } | undefined)?.id ?? null;
  const currentUserEmail = session?.user?.email ?? null;

  useNotifications(Boolean(session), currentUserId, currentUserEmail);

  if (isOsWindow) {
    return (
      <div className="h-screen w-full flex flex-col overflow-hidden bg-paper text-ink">
        <main className="relative z-0 flex-1 h-full min-h-0 overflow-y-auto bg-paper">
          {children}
        </main>
      </div>
    );
  }

  return (
    <div className="flex h-[100dvh] overflow-hidden bg-paper text-ink pwa-safe-shell">
      <div data-appshell-chrome="true" className="flex h-full shrink-0">
        <Sidebar
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
        />
      </div>
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <div data-appshell-chrome="true" className="shrink-0">
          <Topbar onOpenMobileMenu={() => setMobileMenuOpen(true)} />
        </div>
        <PwaStatusBanners />
        <main className="relative z-0 flex-1 overflow-y-auto bg-paper">
          {children}
        </main>
      </div>
      {session && pathname !== "/ai" && (
        <div data-appshell-chrome="true">
          <AIChatWidget mode="floating" />
        </div>
      )}
    </div>
  );
}
