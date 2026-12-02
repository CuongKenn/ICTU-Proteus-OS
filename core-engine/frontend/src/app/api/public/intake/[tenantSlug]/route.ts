// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { NextRequest, NextResponse } from "next/server";
import { logger } from "@/lib/logger";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";
const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,62}$/;

export async function GET(
  _request: NextRequest,
  context: { params: Promise<{ tenantSlug: string }> }
) {
  try {
    const { tenantSlug } = await context.params;
    const cleanSlug = (tenantSlug || "").trim().toLowerCase();
    if (!SLUG_RE.test(cleanSlug)) {
      return NextResponse.json(
        { error: "Mã tổ chức (tenantSlug) không hợp lệ." },
        { status: 400 }
      );
    }

    const res = await fetch(
      `${BACKEND_URL}/api/v1/public/intake/${encodeURIComponent(cleanSlug)}`,
      { method: "GET", cache: "no-store" }
    );
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      return NextResponse.json(
        { error: data?.detail || data?.error || "Không thể tải cổng tiếp nhận hỗ trợ." },
        { status: res.status }
      );
    }
    return NextResponse.json(data, { status: 200 });
  } catch (err) {
    logger.error("[BFF] Public intake portal GET error:", err);
    return NextResponse.json({ error: "Lỗi máy chủ nội bộ." }, { status: 500 });
  }
}
