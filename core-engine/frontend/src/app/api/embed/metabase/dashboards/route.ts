// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// BFF API Route — List Tenant Metabase Dashboards

import { NextRequest, NextResponse } from "next/server";
import { getBffAuth } from "@/lib/bffAuth";
import { withRotatedCookie } from "@/lib/sessionCookie";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

export async function GET(request: NextRequest) {
  const auth = await getBffAuth(request);
  if (!auth.success) {
    return auth.response;
  }

  const { accessToken, rotatedCookieValue } = auth;

  try {
    const response = await fetch(`${BACKEND_URL}/api/v1/embed/metabase/dashboards`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        "Content-Type": "application/json",
      },
      cache: "no-store",
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const errorMsg =
        (typeof data?.detail === "string" && data.detail) ||
        (typeof data?.error === "string" && data.error) ||
        `Backend error: ${response.status}`;
      return withRotatedCookie(
        NextResponse.json({ error: errorMsg }, { status: response.status }),
        rotatedCookieValue,
        request
      );
    }

    return withRotatedCookie(NextResponse.json(data), rotatedCookieValue, request);
  } catch {
    return withRotatedCookie(
      NextResponse.json(
        { error: "Không thể tải danh sách dashboard Metabase (Backend Error)" },
        { status: 500 }
      ),
      rotatedCookieValue,
      request
    );
  }
}
