// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

/* eslint-disable no-restricted-globals */

const CACHE_VERSION = "v1";
const STATIC_CACHE = `proteus-os-pwa-static-${CACHE_VERSION}`;
const SHELL_CACHE = `proteus-os-pwa-shell-${CACHE_VERSION}`;
const OFFLINE_URL = "/offline";

const PRECACHE_URLS = [
  OFFLINE_URL,
  "/manifest.webmanifest",
  "/icons/icon-192x192.png",
  "/icons/icon-512x512.png",
  "/icons/badge-72x72.png",
];

function sanitizeTargetUrl(rawUrl) {
  if (typeof rawUrl !== "string") return "/launchpad";
  const trimmed = rawUrl.trim();
  if (trimmed.startsWith("/") && !trimmed.startsWith("//")) {
    return trimmed;
  }
  return "/launchpad";
}

function isStaticAssetPath(pathname) {
  return (
    pathname.startsWith("/_next/static/") ||
    pathname.startsWith("/icons/") ||
    pathname.startsWith("/images/") ||
    pathname === "/favicon.ico" ||
    pathname === "/manifest.webmanifest"
  );
}

function shouldBypassRequest(request, url) {
  if (request.method !== "GET") return true;
  if (url.origin !== self.location.origin) return true;
  if (url.pathname.startsWith("/api/")) return true;
  if (url.pathname.startsWith("/plugins-mfe/")) return true;
  if (url.pathname.startsWith("/_next/webpack-hmr")) return true;

  const accept = request.headers.get("accept") || "";
  if (accept.includes("text/event-stream")) return true;

  const upgrade = request.headers.get("upgrade") || "";
  if (upgrade.toLowerCase() === "websocket") return true;

  return false;
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(SHELL_CACHE);
      await Promise.all(
        PRECACHE_URLS.map(async (assetUrl) => {
          try {
            const req = new Request(assetUrl, { cache: "reload" });
            const res = await fetch(req);
            if (res && res.ok) {
              await cache.put(assetUrl, res);
            }
          } catch {
            // Best-effort precache during install
          }
        })
      );
    })()
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(
        keys
          .filter(
            (key) =>
              key.startsWith("proteus-os-pwa-") &&
              key !== STATIC_CACHE &&
              key !== SHELL_CACHE
          )
          .map((key) => caches.delete(key))
      );
      await self.clients.claim();
    })()
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);

  if (shouldBypassRequest(request, url)) {
    return;
  }

  // Document navigation: Network-First WITHOUT caching authenticated HTML (Multi-Tenant RLS safety)
  if (request.mode === "navigate") {
    event.respondWith(
      (async () => {
        try {
          const networkResponse = await fetch(request);
          return networkResponse;
        } catch {
          const shellCache = await caches.open(SHELL_CACHE);
          const offlineFallback = await shellCache.match(OFFLINE_URL);
          if (offlineFallback) {
            return offlineFallback;
          }
          return new Response(
            "<!doctype html><html lang='vi'><meta charset='utf-8'><title>Proteus OS Offline</title><body style='font-family:sans-serif;padding:2rem;text-align:center'><h1>Mất kết nối mạng</h1><p>Vui lòng kiểm tra kết nối và thử lại.</p></body></html>",
            { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } }
          );
        }
      })()
    );
    return;
  }

  // Static immutable assets: Cache-First with network fill
  if (isStaticAssetPath(url.pathname)) {
    event.respondWith(
      (async () => {
        const cacheName =
          url.pathname === "/manifest.webmanifest" ||
          url.pathname.startsWith("/icons/")
            ? SHELL_CACHE
            : STATIC_CACHE;
        const cache = await caches.open(cacheName);
        const cached = await cache.match(request);
        if (cached) {
          return cached;
        }
        const networkResponse = await fetch(request);
        if (networkResponse && networkResponse.ok && networkResponse.type === "basic") {
          await cache.put(request, networkResponse.clone());
        }
        return networkResponse;
      })()
    );
  }
});

self.addEventListener("push", (event) => {
  let payload = {
    title: "Proteus OS",
    body: "Bạn có thông báo mới cần kiểm tra.",
    url: "/approvals",
    tag: "proteus-os-notification",
    requireInteraction: false,
  };

  if (event.data) {
    try {
      const parsed = event.data.json();
      if (parsed && typeof parsed === "object") {
        payload = {
          title:
            typeof parsed.title === "string" && parsed.title.trim()
              ? parsed.title.trim()
              : payload.title,
          body: typeof parsed.body === "string" ? parsed.body : payload.body,
          url: sanitizeTargetUrl(parsed.url),
          tag:
            typeof parsed.tag === "string" && parsed.tag.trim()
              ? parsed.tag.trim()
              : payload.tag,
          requireInteraction: Boolean(parsed.requireInteraction),
        };
      }
    } catch {
      const fallbackText = event.data.text();
      if (fallbackText) {
        payload.body = fallbackText;
      }
    }
  }

  const options = {
    body: payload.body,
    icon: "/icons/icon-192x192.png",
    badge: "/icons/badge-72x72.png",
    tag: payload.tag,
    renotify: true,
    requireInteraction: payload.requireInteraction,
    data: {
      url: sanitizeTargetUrl(payload.url),
    },
  };

  event.waitUntil(self.registration.showNotification(payload.title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const targetUrl = sanitizeTargetUrl(event.notification?.data?.url);

  event.waitUntil(
    (async () => {
      const windowClients = await self.clients.matchAll({
        type: "window",
        includeUncontrolled: true,
      });

      for (const client of windowClients) {
        try {
          const clientUrl = new URL(client.url);
          if (clientUrl.origin === self.location.origin) {
            await client.focus();
            if ("navigate" in client && typeof client.navigate === "function") {
              await client.navigate(targetUrl);
            }
            return;
          }
        } catch {
          // Ignore malformed client URL
        }
      }

      if (self.clients.openWindow) {
        await self.clients.openWindow(targetUrl);
      }
    })()
  );
});

self.addEventListener("message", (event) => {
  const data = event.data;
  if (!data || typeof data !== "object") return;

  if (data.type === "SKIP_WAITING") {
    self.skipWaiting();
    return;
  }

  if (data.type === "CLEAR_CACHES") {
    const promise = (async () => {
      await caches.delete(STATIC_CACHE);
      const shellCache = await caches.open(SHELL_CACHE);
      const requests = await shellCache.keys();
      await Promise.all(
        requests.map((req) => {
          const u = new URL(req.url);
          if (PRECACHE_URLS.includes(u.pathname)) {
            return Promise.resolve(false);
          }
          return shellCache.delete(req);
        })
      );
    })();
    if (typeof event.waitUntil === "function") {
      event.waitUntil(promise);
    }
  }
});
