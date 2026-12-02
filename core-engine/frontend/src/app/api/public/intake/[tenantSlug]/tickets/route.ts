// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { NextRequest, NextResponse } from "next/server";
import { logger } from "@/lib/logger";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";
const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,62}$/;

export async function POST(
  request: NextRequest,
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

    const body = await request.json();
    const res = await fetch(
      `${BACKEND_URL}/api/v1/public/intake/${encodeURIComponent(cleanSlug)}/tickets`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }
    );
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      const detail =
        typeof data?.detail === "string"
          ? data.detail
          : Array.isArray(data?.detail)
          ? data.detail.map((d: any) => d?.msg).filter(Boolean).join("; ")
          : data?.error || "Không thể gửi yêu cầu hỗ trợ.";
      return NextResponse.json({ error: detail }, { status: res.status });
    }
    return NextResponse.json(data, { status: 201 });
  } catch (err) {
    logger.error("[BFF] Public intake ticket POST error:", err);
    return NextResponse.json({ error: "Lỗi máy chủ nội bộ." }, { status: 500 });
  }
}
