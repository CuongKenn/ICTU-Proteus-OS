// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import type { Metadata } from "next";
import { AppShell } from "@/components/AppShell";
import { ApprovalsCenterClient } from "@/components/approvals/ApprovalsCenterClient";

export const metadata: Metadata = {
  title: "Trung tâm Phê duyệt — Proteus OS",
};

export default function ApprovalsPage() {
  return (
    <AppShell>
      <ApprovalsCenterClient />
    </AppShell>
  );
}
