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

  // Cho các BFF routes & PWA public assets: bypass auth middleware
  const pathname = req.nextUrl.pathname;
  if (
    pathname.startsWith("/api/") ||
    pathname.startsWith("/intake") ||
    pathname === "/manifest.webmanifest" ||
    pathname === "/sw.js" ||
    pathname === "/offline" ||
    pathname === "/favicon.ico" ||
    pathname.startsWith("/icons/") ||
    pathname.startsWith("/images/")
  ) {
    return NextResponse.next();
  }

  return (authMiddleware as any)(req);
}

export const config = {
  matcher: [
    "/((?!$|login|signup|intake|offline|manifest\\.webmanifest|sw\\.js|icons/|images/|api/|_next/static|_next/image|favicon\\.ico).*)",
  ],
};
