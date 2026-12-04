// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// BFF API Route — GET /api/notifications/stream
// Pipe SSE từ FastAPI GET /api/v1/notifications/stream về browser.

import { NextRequest } from "next/server";
import { getBffAuth } from "@/lib/bffAuth";
import { withRotatedCookie } from "@/lib/sessionCookie";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

export async function GET(request: NextRequest): Promise<Response> {
  const auth = await getBffAuth(request);
  if (!auth.success) {
    return auth.response;
  }

  const { accessToken, rotatedCookieValue } = auth;

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND_URL}/api/v1/notifications/stream`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        Accept: "text/event-stream",
      },
      cache: "no-store",
    });
  } catch {
    return withRotatedCookie(
      Response.json(
        { error: "Service Unavailable", message: "Không thể kết nối luồng thông báo." },
        { status: 503 }
      ),
      rotatedCookieValue,
      request
    );
  }

  if (!upstream.ok || !upstream.body) {
    return withRotatedCookie(
      Response.json(
        { error: "Upstream Error", message: "Luồng thông báo không khả dụng." },
        { status: upstream.status || 502 }
      ),
      rotatedCookieValue,
      request
    );
  }

  const streamRes = new Response(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });

  return withRotatedCookie(streamRes, rotatedCookieValue, request);
}
