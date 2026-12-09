// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// useDigitalTwinLive — Realtime Digital Twin Hook (Issues #849 & #872)
// 1. Tải snapshot ban đầu từ BFF `/api/proxy/v1/context/entities`.
// 2. Nếu `NEXT_PUBLIC_HASURA_WS_URL` được cấu hình: mở Hasura GraphQL Subscription (`< 2s`).
// 3. Tự động chuyển sang Live Polling Fallback mượt (chu kỳ 4s) khi môi trường local/demo
//    chưa bật Hasura WS hoặc khi WS đang kết nối lại.

"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import api, { extractErrorMessage } from "@/lib/api";
import { HasuraLiveClient } from "@/lib/hasuraLiveClient";
import { logger } from "@/lib/logger";
import { useSession } from "@/hooks/useSession";

export type TwinStatusIndicator = "normal" | "busy" | "warning" | "critical";

export type TwinConnectionMode =
  | "hasura_ws"
  | "live_poll"
  | "reconnecting"
  | "offline";

export interface TwinRelationship {
  predicate: string;
  target_id: string;
  target_type: string;
  target_label: string;
}

export interface DigitalTwinEntity {
  entity_id: string;
  type: string;
  tenant_id: string;
  source_plugin: string | null;
  payload: Record<string, unknown>;
  coordinates: [number, number] | null; // [lon, lat] — WGS84 / EPSG:4326
  status_indicator: TwinStatusIndicator;
  relationships: TwinRelationship[];
  updated_at: string | null;
}

export interface EntitiesResponse {
  entities?: DigitalTwinEntity[];
  items?: DigitalTwinEntity[];
  total: number;
  source: string;
  tenant_id?: string;
  center?: unknown;
}

const LIVE_POLL_INTERVAL_MS = 4_000;

export const HASURA_ENTITY_SUBSCRIPTION = `
  subscription WatchDigitalTwinEntities {
    context_entity_state(
      order_by: { updated_at: desc }
      limit: 250
    ) {
      entity_id
      type
      payload
      updated_at
    }
  }
`;

function unwrapNgsiValue(prop: unknown): unknown {
  if (prop && typeof prop === "object" && !Array.isArray(prop)) {
    const rec = prop as Record<string, unknown>;
    if ("value" in rec) return rec.value;
    if ("object" in rec) return rec.object;
  }
  return prop;
}

function extractCoordinatesFromPayload(
  rawCoords: unknown,
  payload: Record<string, unknown>
): [number, number] | null {
  if (
    Array.isArray(rawCoords) &&
    rawCoords.length >= 2 &&
    typeof rawCoords[0] === "number" &&
    typeof rawCoords[1] === "number" &&
    Number.isFinite(rawCoords[0]) &&
    Number.isFinite(rawCoords[1])
  ) {
    return [rawCoords[0], rawCoords[1]];
  }

  const loc = payload.location as Record<string, any> | undefined;
  const geoCoords =
    loc?.value?.coordinates ?? loc?.coordinates ?? payload.coordinates;
  if (
    Array.isArray(geoCoords) &&
    geoCoords.length >= 2 &&
    typeof geoCoords[0] === "number" &&
    typeof geoCoords[1] === "number" &&
    Number.isFinite(geoCoords[0]) &&
    Number.isFinite(geoCoords[1])
  ) {
    return [geoCoords[0], geoCoords[1]];
  }
  return null;
}

function inferStatusIndicator(
  explicit: unknown,
  payload: Record<string, unknown>
): TwinStatusIndicator {
  if (
    explicit === "normal" ||
    explicit === "busy" ||
    explicit === "warning" ||
    explicit === "critical"
  ) {
    return explicit;
  }

  const rawStatus = String(
    unwrapNgsiValue(payload.status) ??
      unwrapNgsiValue(payload.state) ??
      unwrapNgsiValue(payload.severity) ??
      unwrapNgsiValue(payload.occupancyStatus) ??
      ""
  ).toLowerCase();

  if (
    rawStatus.includes("critical") ||
    rawStatus.includes("error") ||
    rawStatus.includes("down") ||
    rawStatus.includes("fault") ||
    rawStatus.includes("urgent")
  ) {
    return "critical";
  }
  if (
    rawStatus.includes("warn") ||
    rawStatus.includes("degrad") ||
    rawStatus.includes("maintenance") ||
    rawStatus.includes("open") ||
    rawStatus.includes("pending")
  ) {
    return "warning";
  }
  if (
    rawStatus.includes("busy") ||
    rawStatus.includes("occupied") ||
    rawStatus.includes("in_use") ||
    rawStatus.includes("in_progress") ||
    rawStatus.includes("high")
  ) {
    return "busy";
  }
  return "normal";
}

function parseUrnLabel(urn: string): { type: string; shortId: string } {
  const parts = urn.split(":");
  if (parts.length >= 5 && parts[0] === "urn" && parts[1] === "ngsi-ld") {
    return {
      type: parts[2] || "Entity",
      shortId: parts.slice(4).join(":"),
    };
  }
  return {
    type: "Entity",
    shortId: urn,
  };
}

function extractRelationships(
  explicit: unknown,
  payload: Record<string, unknown>
): TwinRelationship[] {
  if (Array.isArray(explicit) && explicit.length > 0) {
    const mapped = explicit
      .filter(
        (r): r is Record<string, unknown> =>
          Boolean(r && typeof r === "object") &&
          Boolean((r as any).target_id || (r as any).target || (r as any).object)
      )
      .map((r: any) => {
        const targetId = String(r.target_id || r.target || r.object);
        const parsed = parseUrnLabel(targetId);
        return {
          predicate: String(r.predicate || r.name || "relatedTo"),
          target_id: targetId,
          target_type: String(r.target_type || parsed.type),
          target_label: String(r.target_label || parsed.shortId),
        };
      });
    if (mapped.length > 0) {
      return mapped;
    }
  }

  const derived: TwinRelationship[] = [];
  for (const [key, val] of Object.entries(payload)) {
    if (!val || typeof val !== "object" || Array.isArray(val)) continue;
    const rec = val as Record<string, unknown>;
    if (rec.type === "Relationship" && typeof rec.object === "string") {
      const parsed = parseUrnLabel(rec.object);
      derived.push({
        predicate: key,
        target_id: rec.object,
        target_type: parsed.type,
        target_label:
          typeof rec.targetLabel === "string" ? rec.targetLabel : parsed.shortId,
      });
    }
  }
  return derived;
}

export function normalizeTwinEntity(
  raw: Record<string, any>,
  fallbackTenantId?: string | null
): DigitalTwinEntity | null {
  const entityId = typeof raw?.entity_id === "string" ? raw.entity_id : raw?.id;
  if (!entityId || typeof entityId !== "string") return null;

  let payload: Record<string, unknown> = {};
  if (typeof raw.payload === "string") {
    try {
      payload = JSON.parse(raw.payload);
    } catch {
      payload = {};
    }
  } else if (raw.payload && typeof raw.payload === "object") {
    payload = raw.payload as Record<string, unknown>;
  }

  const parsedUrn = parseUrnLabel(entityId);
  const entityType =
    typeof raw.type === "string" && raw.type
      ? raw.type
      : typeof payload.type === "string" && payload.type
        ? payload.type
        : parsedUrn.type;

  const tenantId =
    typeof raw.tenant_id === "string" && raw.tenant_id
      ? raw.tenant_id
      : fallbackTenantId ?? "default";

  const coordinates = extractCoordinatesFromPayload(raw.coordinates, payload);
  const statusIndicator = inferStatusIndicator(raw.status_indicator, payload);
  const relationships = extractRelationships(raw.relationships, payload);

  const sourcePlugin =
    typeof raw.source_plugin === "string" && raw.source_plugin.trim()
      ? raw.source_plugin.trim()
      : null;

  return {
    entity_id: entityId,
    type: entityType,
    tenant_id: tenantId,
    source_plugin: sourcePlugin,
    payload,
    coordinates,
    status_indicator: statusIndicator,
    relationships,
    updated_at: typeof raw.updated_at === "string" ? raw.updated_at : null,
  };
}

export interface DigitalTwinSyncResult {
  plugins_checked: number;
  triggers_ensured: number;
  entities_synced: number;
  entities_pruned: number;
  outbox_processed: number;
  synced_at: string;
}

export interface UseDigitalTwinLiveReturn {
  entities: DigitalTwinEntity[];
  total: number;
  source: string;
  connectionMode: TwinConnectionMode;
  liveEnabled: boolean;
  setLiveEnabled: (enabled: boolean) => void;
  isLoading: boolean;
  isRefreshing: boolean;
  isSyncing: boolean;
  lastSyncResult: DigitalTwinSyncResult | null;
  clearSyncResult: () => void;
  error: string | null;
  lastUpdatedAt: string | null;
  emptyHint: string | null;
  schemaReady: boolean;
  refresh: () => Promise<void>;
  syncFromPlugins: () => Promise<void>;
}

export function useDigitalTwinLive(): UseDigitalTwinLiveReturn {
  const { user, status: sessionStatus } = useSession();
  const tenantId = user?.tenant_id ?? null;
  const hasuraWsUrl = (process.env.NEXT_PUBLIC_HASURA_WS_URL ?? "").trim();

  const [entities, setEntities] = useState<DigitalTwinEntity[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [source, setSource] = useState<string>("entity_state");
  const [liveEnabled, setLiveEnabled] = useState<boolean>(true);
  const [connectionMode, setConnectionMode] =
    useState<TwinConnectionMode>("live_poll");
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [isSyncing, setIsSyncing] = useState<boolean>(false);
  const [lastSyncResult, setLastSyncResult] =
    useState<DigitalTwinSyncResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<string | null>(null);
  const [emptyHint, setEmptyHint] = useState<string | null>(null);
  const [schemaReady, setSchemaReady] = useState<boolean>(true);

  const inFlightRef = useRef<boolean>(false);
  const pendingRefreshRef = useRef<boolean>(false);
  const wsConnectedRef = useRef<boolean>(false);

  const fetchSnapshot = useCallback(
    async (silent = false) => {
      if (inFlightRef.current) {
        if (!silent) {
          pendingRefreshRef.current = true;
        }
        return;
      }
      inFlightRef.current = true;

      if (!silent) {
        setIsRefreshing(true);
      }

      try {
        const res = await api.get("/v1/context/entities");
        const rawData = res.data ?? {};
        const rawItems: Record<string, any>[] = Array.isArray(rawData.entities)
          ? rawData.entities
          : Array.isArray(rawData.items)
            ? rawData.items
            : Array.isArray(rawData)
              ? rawData
              : [];

        const normalized = rawItems
          .map((item) => normalizeTwinEntity(item, tenantId))
          .filter((item): item is DigitalTwinEntity => {
            if (!item) return false;
            // Cô lập tenant phía client
            if (tenantId && item.tenant_id && item.tenant_id !== tenantId) {
              return false;
            }
            return true;
          });

        setEntities(normalized);
        setTotal(
          typeof rawData.total === "number" ? rawData.total : normalized.length
        );
        setSource(
          typeof rawData.source === "string" && rawData.source
            ? rawData.source
            : "entity_state"
        );
        setEmptyHint(
          typeof rawData.empty_hint === "string" ? rawData.empty_hint : null
        );
        setSchemaReady(rawData.schema_ready !== false);
        setError(null);
        setLastUpdatedAt(new Date().toISOString());

        if (liveEnabled && !wsConnectedRef.current) {
          setConnectionMode((prev) =>
            prev === "reconnecting" ? "reconnecting" : "live_poll"
          );
        }
      } catch (err) {
        logger.warn("Failed to fetch Digital Twin entities snapshot", err);
        setError(
          extractErrorMessage(
            err,
            "Chưa kết nối được dịch vụ Context Broker / Digital Twin."
          )
        );
        if (!wsConnectedRef.current) {
          setConnectionMode("offline");
        }
      } finally {
        inFlightRef.current = false;
        setIsLoading(false);
        setIsRefreshing(false);
        if (pendingRefreshRef.current) {
          pendingRefreshRef.current = false;
          void fetchSnapshot(false);
        }
      }
    },
    [liveEnabled, tenantId]
  );

  // 1. Tải snapshot ban đầu khi phiên sẵn sàng
  useEffect(() => {
    if (sessionStatus === "loading") return;
    if (sessionStatus === "unauthenticated") {
      setIsLoading(false);
      setConnectionMode("offline");
      return;
    }
    void fetchSnapshot(false);
  }, [sessionStatus, fetchSnapshot]);

  // 2. Kết nối Hasura WebSocket Subscription nếu `NEXT_PUBLIC_HASURA_WS_URL` được cấu hình
  useEffect(() => {
    if (
      !liveEnabled ||
      !hasuraWsUrl ||
      sessionStatus !== "authenticated"
    ) {
      wsConnectedRef.current = false;
      if (!liveEnabled) {
        setConnectionMode("offline");
      }
      return;
    }

    let client: HasuraLiveClient | null = null;
    let unsubscribe: (() => void) | null = null;

    try {
      client = new HasuraLiveClient({
        url: hasuraWsUrl,
        tenantId,
        onStatusChange: (st) => {
          if (st === "connected") {
            wsConnectedRef.current = true;
            setConnectionMode("hasura_ws");
            setError(null);
          } else if (st === "reconnecting") {
            wsConnectedRef.current = false;
            setConnectionMode("reconnecting");
          } else if (st === "closed") {
            wsConnectedRef.current = false;
          }
        },
      });

      unsubscribe = client.subscribe<{
        context_entity_state?: Record<string, any>[];
      }>({
        id: "digital_twin_live",
        query: HASURA_ENTITY_SUBSCRIPTION,
        variables: {},
        onNext: (data) => {
          const rows = data?.context_entity_state;
          if (!Array.isArray(rows)) return;

          const incoming = rows
            .map((r) => normalizeTwinEntity(r, tenantId))
            .filter((item): item is DigitalTwinEntity => Boolean(item));

          setEntities((prev) => {
            if (prev.length === 0) return incoming;
            const prevById = new Map(prev.map((p) => [p.entity_id, p]));
            return incoming.map((inc) => {
              const existing = prevById.get(inc.entity_id);
              // Giữ lại coordinates/relationships giàu ngữ nghĩa từ BFF nếu row raw chưa đính kèm
              return {
                ...inc,
                coordinates: inc.coordinates ?? existing?.coordinates ?? null,
                relationships:
                  inc.relationships.length > 0
                    ? inc.relationships
                    : existing?.relationships ?? [],
              };
            });
          });
          setTotal(incoming.length);
          setSource("hasura.graphql-transport-ws");
          setLastUpdatedAt(new Date().toISOString());
        },
        onError: (wsErr) => {
          logger.warn("Hasura subscription reported error, falling back to live polling", wsErr);
          wsConnectedRef.current = false;
          setConnectionMode("live_poll");
          unsubscribe?.();
          client?.dispose();
        },
      });
    } catch (initErr) {
      logger.warn("Could not initialize HasuraLiveClient, using poll fallback", initErr);
      wsConnectedRef.current = false;
      setConnectionMode("live_poll");
    }

    return () => {
      wsConnectedRef.current = false;
      unsubscribe?.();
      client?.dispose();
    };
  }, [hasuraWsUrl, liveEnabled, sessionStatus, tenantId]);

  // 3. Live Polling Fallback mượt (chu kỳ 4s) khi chưa bật Hasura WS hoặc khi WS đang reconnecting
  useEffect(() => {
    if (!liveEnabled) {
      setConnectionMode("offline");
      return;
    }

    if (sessionStatus !== "authenticated") return;

    const timer = setInterval(() => {
      if (wsConnectedRef.current) return;
      if (
        typeof document !== "undefined" &&
        document.visibilityState === "hidden"
      ) {
        return;
      }
      void fetchSnapshot(true);
    }, LIVE_POLL_INTERVAL_MS);

    return () => {
      clearInterval(timer);
    };
  }, [fetchSnapshot, liveEnabled, sessionStatus]);

  const refresh = useCallback(async () => {
    await fetchSnapshot(false);
  }, [fetchSnapshot]);

  const clearSyncResult = useCallback(() => {
    setLastSyncResult(null);
  }, []);

  const syncFromPlugins = useCallback(async () => {
    if (isSyncing) return;
    setIsSyncing(true);
    setError(null);
    try {
      const res = await api.post("/v1/context/sync");
      const data = res?.data ?? {};
      setLastSyncResult({
        plugins_checked: Number(data.plugins_checked ?? 0),
        triggers_ensured: Number(data.triggers_ensured ?? 0),
        entities_synced: Number(data.entities_synced ?? 0),
        entities_pruned: Number(data.entities_pruned ?? 0),
        outbox_processed: Number(data.outbox_processed ?? 0),
        synced_at: new Date().toISOString(),
      });
      await fetchSnapshot(false);
    } catch (err) {
      logger.warn("Failed to sync Digital Twin from active plugins", err);
      setLastSyncResult(null);
      setError(
        extractErrorMessage(
          err,
          "Không thể đồng bộ dữ liệu từ các Plugin vào Bản sao số."
        )
      );
    } finally {
      setIsSyncing(false);
    }
  }, [fetchSnapshot, isSyncing]);

  return useMemo(
    () => ({
      entities,
      total,
      source,
      connectionMode,
      liveEnabled,
      setLiveEnabled,
      isLoading,
      isRefreshing,
      isSyncing,
      lastSyncResult,
      clearSyncResult,
      error,
      lastUpdatedAt,
      emptyHint,
      schemaReady,
      refresh,
      syncFromPlugins,
    }),
    [
      clearSyncResult,
      connectionMode,
      emptyHint,
      entities,
      error,
      isLoading,
      isRefreshing,
      isSyncing,
      lastSyncResult,
      lastUpdatedAt,
      liveEnabled,
      refresh,
      schemaReady,
      source,
      syncFromPlugins,
      total,
    ]
  );
}
