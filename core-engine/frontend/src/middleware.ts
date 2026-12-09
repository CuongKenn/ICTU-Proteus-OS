// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { withAuth } from "next-auth/middleware";
import { NextRequest, NextResponse } from "next/server";
import { sessionCookieName } from "./lib/sessionCookie";

const authMiddleware = withAuth({
  pages: {
    signIn: "/login",
  },
  cookies: {
    sessionToken: {
      name: sessionCookieName(),
    },
  },
});

export default function middleware(req: NextRequest) {
  // CORS Preflight requests không mang cookie và không được redirect 307 (#732)
  if (req.method === "OPTIONS") {
    return NextResponse.next();
  }

  // Cho các BFF routes: để route handler tự kiểm tra token & trả JSON 401 thay vì redirect 307 HTML (#732, #746)
  const pathname = req.nextUrl.pathname;
  if (pathname.startsWith("/api/") || pathname.startsWith("/intake")) {
    return NextResponse.next();
  }

  return (authMiddleware as any)(req);
}

export const config = {
  matcher: [
    "/((?!$|login|signup|intake|api/|_next/static|_next/image|favicon.ico).*)",
  ],
};
