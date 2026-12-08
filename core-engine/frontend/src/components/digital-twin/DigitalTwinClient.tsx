// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// DigitalTwinClient — Bản sao số Thời gian thực (Issue #872)
// Giao diện tối giản tập trung vào dữ liệu & ngữ cảnh:
// 1. Header 1 dòng gọn gàng + Popover Kiến trúc ẩn mặc định
// 2. Thanh lọc tiếng Việt 1 dòng (chỉ hiện loại đang có dữ liệu + Chỉ xem cảnh báo)
// 3. Canvas Dot-Grid thoáng + Focus Mode (hover/click làm nổi bật node & liên kết)
// 4. Danh sách sạch & Inspector 2 tab (Tổng quan / Kỹ thuật)

"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { clsx } from "clsx";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Briefcase,
  Building2,
  Calendar,
  Check,
  CheckCircle2,
  Code2,
  Copy,
  Cpu,
  Database,
  ExternalLink,
  FileText,
  GitFork,
  Layers,
  LayoutGrid,
  Map as MapIcon,
  MapPin,
  Network,
  Package,
  Radio,
  RefreshCw,
  RotateCcw,
  Search,
  Server,
  ShieldCheck,
  Ticket,
  Users,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  DigitalTwinEntity,
  TwinConnectionMode,
  TwinRelationship,
  TwinStatusIndicator,
  useDigitalTwinLive,
} from "@/hooks/useDigitalTwinLive";

type ViewMode = "map" | "grid";
type CanvasMode = "gps" | "topology";
type InspectorTab = "overview" | "technical";

const ENTITY_TYPE_LABELS: Record<string, string> = {
  ALL: "Tất cả",
  Building: "Tòa nhà",
  Department: "Phòng ban",
  Room: "Phòng họp",
  MeetingBooking: "Lịch họp",
  AssetCategory: "Nhóm tài sản",
  Asset: "Tài sản",
  Employee: "Nhân sự",
  Project: "Dự án",
  Task: "Công việc",
  Ticket: "Sự cố",
  Customer: "Khách hàng",
  Lead: "Tiềm năng",
  Invoice: "Hóa đơn",
  PurchaseOrder: "Đơn mua sắm",
  Supplier: "Nhà cung cấp",
  Document: "Tài liệu",
};

const TYPE_PRIORITY = [
  "Building",
  "Department",
  "Room",
  "MeetingBooking",
  "AssetCategory",
  "Asset",
  "Employee",
  "Project",
  "Task",
  "Ticket",
  "Customer",
  "Lead",
  "Invoice",
  "PurchaseOrder",
  "Supplier",
  "Document",
];

function getTypeLabel(type: string): string {
  return ENTITY_TYPE_LABELS[type] ?? type;
}

const EMPTY_GEO_BOUNDS = {
  minLon: 0,
  maxLon: 1,
  minLat: 0,
  maxLat: 1,
};

const SVG_WIDTH = 920;
const SVG_HEIGHT = 520;
const SVG_PAD_LEFT = 88;
const SVG_PAD_RIGHT = 48;
const SVG_PAD_Y = 52;

function getEntityDisplayName(entity: DigitalTwinEntity): string {
  const p = entity.payload ?? {};
  const candidates = [
    p.name,
    p.title,
    p.fullName,
    p.companyName,
    p.invoiceNumber,
    p.assetCode,
    p.roomCode,
    p.projectCode,
    p.docCode,
    p.label,
    p.roomName,
    p.code,
  ];
  for (const c of candidates) {
    if (typeof c === "string" && c.trim()) return c.trim();
    if (c && typeof c === "object" && "value" in c) {
      const v = (c as Record<string, unknown>).value;
      if (typeof v === "string" && v.trim()) return v.trim();
    }
  }
  const parts = entity.entity_id.split(":");
  return parts.length >= 5 ? parts.slice(4).join(":") : entity.entity_id;
}

function getStatusConfig(status: TwinStatusIndicator): {
  label: string;
  badgeClass: string;
  colorVar: string;
  pulse: boolean;
} {
  switch (status) {
    case "critical":
      return {
        label: "Khẩn cấp",
        badgeClass: "status-badge status-badge--failed",
        colorVar: "var(--rose)",
        pulse: true,
      };
    case "warning":
      return {
        label: "Cảnh báo",
        badgeClass: "status-badge status-badge--warning",
        colorVar: "var(--amber)",
        pulse: true,
      };
    case "busy":
      return {
        label: "Đang bận",
        badgeClass:
          "status-badge border border-accent/30 bg-accent-soft text-accent",
        colorVar: "var(--cyan)",
        pulse: true,
      };
    case "normal":
    default:
      return {
        label: "Ổn định",
        badgeClass: "status-badge status-badge--active",
        colorVar: "var(--emerald)",
        pulse: false,
      };
  }
}

function getConnectionBadge(
  mode: TwinConnectionMode,
  liveEnabled: boolean
): {
  shortLabel: string;
  detailLabel: string;
  dotColor: string;
  pillClass: string;
} {
  if (!liveEnabled) {
    return {
      shortLabel: "Tạm dừng",
      detailLabel: "Tạm dừng đồng bộ thời gian thực",
      dotColor: "var(--dim)",
      pillClass: "border-line bg-paper-subtle text-muted",
    };
  }
  switch (mode) {
    case "hasura_ws":
      return {
        shortLabel: "Trực tiếp",
        detailLabel: "Hasura GraphQL WS (<2s)",
        dotColor: "var(--emerald)",
        pillClass:
          "border-semantic-emerald/30 bg-success-light text-semantic-emerald",
      };
    case "live_poll":
      return {
        shortLabel: "Trực tiếp",
        detailLabel: "Live Polling Sync (4s)",
        dotColor: "var(--emerald)",
        pillClass:
          "border-semantic-emerald/30 bg-success-light text-semantic-emerald",
      };
    case "reconnecting":
      return {
        shortLabel: "Đang nối lại",
        detailLabel: "Đang kết nối lại (Fallback 4s)",
        dotColor: "var(--amber)",
        pillClass:
          "border-semantic-amber/30 bg-warning-light text-semantic-amber",
      };
    case "offline":
    default:
      return {
        shortLabel: "Ngoại tuyến",
        detailLabel: "Ngoại tuyến (Offline)",
        dotColor: "var(--rose)",
        pillClass:
          "border-semantic-rose/30 bg-danger-light text-semantic-rose",
      };
  }
}

function getTypeIcon(type: string): React.ElementType {
  switch (type.toLowerCase()) {
    case "room":
    case "building":
      return Building2;
    case "meetingbooking":
      return Calendar;
    case "asset":
      return Cpu;
    case "assetcategory":
    case "purchaseorder":
    case "supplier":
      return Package;
    case "ticket":
      return Ticket;
    case "department":
      return Network;
    case "employee":
    case "customer":
    case "lead":
      return Users;
    case "project":
    case "task":
      return Briefcase;
    case "document":
    case "invoice":
      return FileText;
    default:
      return Layers;
  }
}

interface NormalizedProperty {
  key: string;
  value: string;
  unitCode?: string;
  observedAt?: string;
}

function extractNormalizedProperties(
  entity: DigitalTwinEntity
): NormalizedProperty[] {
  const skipKeys = new Set([
    "@context",
    "id",
    "type",
    "location",
    "coordinates",
  ]);
  const props: NormalizedProperty[] = [];

  for (const [key, rawVal] of Object.entries(entity.payload ?? {})) {
    if (skipKeys.has(key)) continue;

    if (rawVal && typeof rawVal === "object" && !Array.isArray(rawVal)) {
      const rec = rawVal as Record<string, unknown>;
      if (rec.type === "Relationship" || rec.type === "GeoProperty") {
        continue;
      }
      if ("value" in rec) {
        const inner = rec.value;
        const formatted =
          typeof inner === "object" && inner !== null
            ? JSON.stringify(inner)
            : String(inner ?? "—");
        props.push({
          key,
          value: formatted,
          unitCode:
            typeof rec.unitCode === "string" ? rec.unitCode : undefined,
          observedAt:
            typeof rec.observedAt === "string" ? rec.observedAt : undefined,
        });
        continue;
      }
    }

    const formatted =
      typeof rawVal === "object" && rawVal !== null
        ? JSON.stringify(rawVal)
        : String(rawVal ?? "—");
    props.push({ key, value: formatted });
  }

  return props;
}

function buildCanonicalJsonLd(
  entity: DigitalTwinEntity
): Record<string, unknown> {
  const basePayload = entity.payload ?? {};
  const contextValue = basePayload["@context"] ?? [
    "https://uri.etsi.org/ngsi-ld/v1/ngsi-ld-core-context-v1.6.jsonld",
    "https://schema.proteus-os.ictu.edu.vn/ngsi-ld/v1/digital-twin.jsonld",
  ];

  const doc: Record<string, unknown> = {
    "@context": contextValue,
    id: entity.entity_id,
    type: entity.type,
  };

  for (const [k, v] of Object.entries(basePayload)) {
    if (k === "@context" || k === "id" || k === "type") continue;
    doc[k] = v;
  }

  if (!doc.location && entity.coordinates) {
    doc.location = {
      type: "GeoProperty",
      value: {
        type: "Point",
        coordinates: entity.coordinates,
      },
    };
  }

  for (const rel of entity.relationships) {
    if (!(rel.predicate in doc)) {
      doc[rel.predicate] = {
        type: "Relationship",
        object: rel.target_id,
      };
    }
  }

  return doc;
}

function formatTimeShort(iso: string | null): string {
  if (!iso) return "Chưa đồng bộ";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function truncateLabel(text: string, maxChars = 24): string {
  return text.length > maxChars ? `${text.slice(0, maxChars - 1)}…` : text;
}

export const DigitalTwinClient: React.FC = () => {
  const {
    entities,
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
  } = useDigitalTwinLive();

  const [viewMode, setViewMode] = useState<ViewMode>("map");
  const [canvasMode, setCanvasMode] = useState<CanvasMode>("gps");
  const [typeFilter, setTypeFilter] = useState<string>("ALL");
  const [alertsOnly, setAlertsOnly] = useState<boolean>(false);
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("overview");
  const [showArchitecture, setShowArchitecture] = useState<boolean>(false);
  const [copiedJsonLd, setCopiedJsonLd] = useState<boolean>(false);

  const [zoom, setZoom] = useState<number>(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const didDragRef = useRef<boolean>(false);
  const dragStartRef = useRef<{
    clientX: number;
    clientY: number;
    panX: number;
    panY: number;
  } | null>(null);

  const typeCounts = useMemo(() => {
    const counts: Record<string, number> = { ALL: entities.length };
    for (const ent of entities) {
      counts[ent.type] = (counts[ent.type] ?? 0) + 1;
    }
    return counts;
  }, [entities]);

  const alertCount = useMemo(
    () =>
      entities.filter(
        (e) =>
          e.status_indicator === "critical" || e.status_indicator === "warning"
      ).length,
    [entities]
  );

  // Chỉ hiển thị các loại đang có dữ liệu thực tế
  const visibleFilterTabs = useMemo(() => {
    const rankOf = (t: string) => {
      const idx = TYPE_PRIORITY.indexOf(t);
      return idx === -1 ? 999 : idx;
    };
    const activeTypes = Object.keys(typeCounts)
      .filter((k) => k !== "ALL" && (typeCounts[k] ?? 0) > 0)
      .sort((a, b) => {
        const diff = rankOf(a) - rankOf(b);
        return diff !== 0 ? diff : a.localeCompare(b);
      });

    return [
      { key: "ALL", label: "Tất cả", count: entities.length },
      ...activeTypes.map((k) => ({
        key: k,
        label: getTypeLabel(k),
        count: typeCounts[k] ?? 0,
      })),
    ];
  }, [entities.length, typeCounts]);

  useEffect(() => {
    if (typeFilter !== "ALL" && (typeCounts[typeFilter] ?? 0) === 0) {
      setTypeFilter("ALL");
    }
  }, [typeCounts, typeFilter]);

  useEffect(() => {
    if (alertsOnly && alertCount === 0) {
      setAlertsOnly(false);
    }
  }, [alertCount, alertsOnly]);

  useEffect(() => {
    if (!lastSyncResult) return;
    const timer = setTimeout(() => {
      clearSyncResult();
    }, 8_000);
    return () => clearTimeout(timer);
  }, [clearSyncResult, lastSyncResult]);

  const filteredEntities = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return entities.filter((ent) => {
      if (typeFilter !== "ALL" && ent.type !== typeFilter) return false;
      if (
        alertsOnly &&
        ent.status_indicator !== "critical" &&
        ent.status_indicator !== "warning"
      ) {
        return false;
      }
      if (!q) return true;
      const name = getEntityDisplayName(ent).toLowerCase();
      const viType = getTypeLabel(ent.type).toLowerCase();
      return (
        name.includes(q) ||
        viType.includes(q) ||
        ent.entity_id.toLowerCase().includes(q) ||
        ent.type.toLowerCase().includes(q) ||
        JSON.stringify(ent.payload).toLowerCase().includes(q)
      );
    });
  }, [alertsOnly, entities, searchQuery, typeFilter]);

  const entityById = useMemo(
    () => new Map(entities.map((e) => [e.entity_id, e])),
    [entities]
  );

  // Mặc định đóng Inspector; chỉ đóng nếu thực thể đang chọn không còn tồn tại
  useEffect(() => {
    if (selectedId && !entityById.has(selectedId)) {
      setSelectedId(null);
    }
  }, [entityById, selectedId]);

  const selectedEntity = selectedId ? entityById.get(selectedId) ?? null : null;

  const geoBounds = useMemo(() => {
    const coords = entities
      .map((e) => e.coordinates)
      .filter((c): c is [number, number] => c !== null);

    if (coords.length === 0) return EMPTY_GEO_BOUNDS;

    const minLon = Math.min(...coords.map((c) => c[0]));
    const maxLon = Math.max(...coords.map((c) => c[0]));
    const minLat = Math.min(...coords.map((c) => c[1]));
    const maxLat = Math.max(...coords.map((c) => c[1]));
    const lonPad = Math.max((maxLon - minLon) * 0.16, 0.0012);
    const latPad = Math.max((maxLat - minLat) * 0.16, 0.001);

    return {
      minLon: minLon - lonPad,
      maxLon: maxLon + lonPad,
      minLat: minLat - latPad,
      maxLat: maxLat + latPad,
    };
  }, [entities]);

  const projectedPins = useMemo(() => {
    const spatial = filteredEntities.filter(
      (e): e is DigitalTwinEntity & { coordinates: [number, number] } =>
        e.coordinates !== null
    );

    const lonSpan = Math.max(geoBounds.maxLon - geoBounds.minLon, 0.0001);
    const latSpan = Math.max(geoBounds.maxLat - geoBounds.minLat, 0.0001);
    const usableW = SVG_WIDTH - SVG_PAD_LEFT - SVG_PAD_RIGHT;
    const usableH = SVG_HEIGHT - SVG_PAD_Y * 2;

    const bucketCount = new Map<string, number>();

    const rawPins = spatial.map((entity) => {
      const [lon, lat] = entity.coordinates;
      const baseX = SVG_PAD_LEFT + ((lon - geoBounds.minLon) / lonSpan) * usableW;
      const baseY =
        SVG_HEIGHT -
        SVG_PAD_Y -
        ((lat - geoBounds.minLat) / latSpan) * usableH;

      const bucketKey = `${lon.toFixed(5)}_${lat.toFixed(5)}`;
      const idx = bucketCount.get(bucketKey) ?? 0;
      bucketCount.set(bucketKey, idx + 1);

      const angle = idx * (Math.PI / 2.4);
      const radius = idx === 0 ? 0 : 22 + Math.floor((idx - 1) / 4) * 16;
      const x = baseX + Math.cos(angle) * radius;
      const y = baseY + Math.sin(angle) * radius;

      const shortLabel = truncateLabel(getEntityDisplayName(entity));
      const pillW = shortLabel.length * 6.0 + 18;

      return { entity, x, y, shortLabel, pillW };
    });

    const placedBoxes: Array<{ l: number; r: number; t: number; b: number }> = [];
    const overlaps = (box: { l: number; r: number; t: number; b: number }) =>
      placedBoxes.some(
        (p) => box.l < p.r + 4 && box.r + 4 > p.l && box.t < p.b + 2 && box.b + 2 > p.t
      );

    return rawPins.map((pin) => {
      const topBox = {
        l: pin.x - pin.pillW / 2,
        r: pin.x + pin.pillW / 2,
        t: pin.y - 38,
        b: pin.y - 18,
      };
      const bottomBox = {
        l: pin.x - pin.pillW / 2,
        r: pin.x + pin.pillW / 2,
        t: pin.y + 18,
        b: pin.y + 38,
      };
      const useBottom = overlaps(topBox) && !overlaps(bottomBox);
      placedBoxes.push(useBottom ? bottomBox : topBox);
      return {
        entity: pin.entity,
        x: pin.x,
        y: pin.y,
        labelOffsetY: useBottom ? 31 : -20,
      };
    });
  }, [filteredEntities, geoBounds]);

  const hasSpatialEntities = useMemo(
    () => filteredEntities.some((e) => e.coordinates !== null),
    [filteredEntities]
  );

  const spatialCount = projectedPins.length;
  const effectiveCanvasMode: CanvasMode = hasSpatialEntities
    ? canvasMode
    : "topology";

  // Đồ thị Ngữ cảnh Toàn bộ (vẽ toàn bộ thực thể theo cụm loại & liên kết)
  const topologyData = useMemo(() => {
    if (effectiveCanvasMode !== "topology" || filteredEntities.length === 0) {
      return {
        pins: [] as Array<{
          entity: DigitalTwinEntity;
          x: number;
          y: number;
          labelOffsetY: number;
        }>,
        groups: [] as Array<{
          type: string;
          count: number;
          x: number;
          y: number;
          w: number;
          h: number;
        }>,
      };
    }

    const rankOf = (t: string) => {
      const idx = TYPE_PRIORITY.indexOf(t);
      return idx === -1 ? 999 : idx;
    };

    const grouped = new Map<string, DigitalTwinEntity[]>();
    for (const ent of filteredEntities) {
      const list = grouped.get(ent.type) ?? [];
      list.push(ent);
      grouped.set(ent.type, list);
    }

    const sortedTypes = Array.from(grouped.keys()).sort((a, b) => {
      const diff = rankOf(a) - rankOf(b);
      return diff !== 0 ? diff : a.localeCompare(b);
    });

    const usableLeft = SVG_PAD_LEFT - 16;
    const usableW = SVG_WIDTH - usableLeft - (SVG_PAD_RIGHT - 16);
    const usableTop = SVG_PAD_Y - 12;
    const usableH = SVG_HEIGHT - usableTop * 2;

    const groupCount = sortedTypes.length;
    const rows = groupCount > 4 ? 2 : 1;
    const cols = Math.ceil(groupCount / rows);
    const cellW = usableW / cols;
    const cellH = usableH / rows;

    const rawPins: Array<{
      entity: DigitalTwinEntity;
      x: number;
      y: number;
      shortLabel: string;
      pillW: number;
    }> = [];
    const groups: Array<{
      type: string;
      count: number;
      x: number;
      y: number;
      w: number;
      h: number;
    }> = [];

    sortedTypes.forEach((typeName, gIdx) => {
      const items = grouped.get(typeName) ?? [];
      const row = Math.floor(gIdx / cols);
      const col = gIdx % cols;
      const boxPadX = 10;
      const boxPadY = 10;
      const gx = usableLeft + col * cellW + boxPadX;
      const gy = usableTop + row * cellH + boxPadY;
      const gw = Math.max(120, cellW - boxPadX * 2);
      const gh = Math.max(110, cellH - boxPadY * 2);
      groups.push({ type: typeName, count: items.length, x: gx, y: gy, w: gw, h: gh });

      const subCols = items.length > 4 ? 2 : 1;
      const subRows = Math.ceil(items.length / subCols);
      const innerTop = gy + 42;
      const innerH = Math.max(40, gh - 56);

      items.forEach((entity, idx) => {
        const sCol = idx % subCols;
        const sRow = Math.floor(idx / subCols);
        const x =
          subCols === 1 ? gx + gw / 2 : gx + (gw * (sCol + 0.5)) / subCols;
        const y =
          subRows === 1
            ? innerTop + innerH / 2
            : innerTop + ((innerH - 16) * (sRow + 0.5)) / subRows;

        const shortLabel = truncateLabel(getEntityDisplayName(entity));
        const pillW = shortLabel.length * 6.0 + 18;
        rawPins.push({ entity, x, y, shortLabel, pillW });
      });
    });

    const placedBoxes: Array<{ l: number; r: number; t: number; b: number }> = [];
    const overlaps = (box: { l: number; r: number; t: number; b: number }) =>
      placedBoxes.some(
        (p) => box.l < p.r + 4 && box.r + 4 > p.l && box.t < p.b + 2 && box.b + 2 > p.t
      );

    const pins = rawPins.map((pin) => {
      const topBox = {
        l: pin.x - pin.pillW / 2,
        r: pin.x + pin.pillW / 2,
        t: pin.y - 38,
        b: pin.y - 18,
      };
      const bottomBox = {
        l: pin.x - pin.pillW / 2,
        r: pin.x + pin.pillW / 2,
        t: pin.y + 18,
        b: pin.y + 38,
      };
      const useBottom = overlaps(topBox) && !overlaps(bottomBox);
      placedBoxes.push(useBottom ? bottomBox : topBox);
      return {
        entity: pin.entity,
        x: pin.x,
        y: pin.y,
        labelOffsetY: useBottom ? 31 : -20,
      };
    });

    return { pins, groups };
  }, [effectiveCanvasMode, filteredEntities]);

  const canvasPins =
    effectiveCanvasMode === "gps" ? projectedPins : topologyData.pins;

  const pinPosById = useMemo(
    () => new Map(canvasPins.map((p) => [p.entity.entity_id, { x: p.x, y: p.y }])),
    [canvasPins]
  );

  // Focus Mode: làm nổi bật node đang hover/chọn và các node liên kết
  const activeFocusId = hoveredId ?? selectedId;

  const focusedNodeIds = useMemo(() => {
    if (!activeFocusId) return null;
    const set = new Set<string>([activeFocusId]);
    const focusEnt = entityById.get(activeFocusId);
    if (focusEnt) {
      for (const rel of focusEnt.relationships) {
        set.add(rel.target_id);
      }
    }
    for (const other of entities) {
      for (const rel of other.relationships) {
        if (rel.target_id === activeFocusId) {
          set.add(other.entity_id);
        }
      }
    }
    return set;
  }, [activeFocusId, entities, entityById]);

  const allCanvasEdges = useMemo(() => {
    const edges: Array<{
      key: string;
      fromId: string;
      toId: string;
      predicate: string;
      fromX: number;
      fromY: number;
      toX: number;
      toY: number;
    }> = [];
    for (const { entity, x: fx, y: fy } of canvasPins) {
      for (const rel of entity.relationships) {
        const target = pinPosById.get(rel.target_id);
        if (!target) continue;
        edges.push({
          key: `edge-${entity.entity_id}-${rel.predicate}-${rel.target_id}`,
          fromId: entity.entity_id,
          toId: rel.target_id,
          predicate: rel.predicate,
          fromX: fx,
          fromY: fy,
          toX: target.x,
          toY: target.y,
        });
      }
    }
    return edges;
  }, [canvasPins, pinPosById]);

  const selectedGraphLinks = useMemo(() => {
    if (!selectedEntity) return [];

    const links: Array<
      TwinRelationship & { direction: "outbound" | "inbound"; existsInLoaded: boolean }
    > = [];
    const seen = new Set<string>();

    for (const rel of selectedEntity.relationships) {
      const key = `out:${rel.predicate}:${rel.target_id}`;
      if (seen.has(key)) continue;
      seen.add(key);
      const targetEnt = entityById.get(rel.target_id);
      links.push({
        predicate: rel.predicate,
        target_id: rel.target_id,
        target_type: targetEnt?.type ?? rel.target_type,
        target_label: targetEnt
          ? getEntityDisplayName(targetEnt)
          : rel.target_label,
        direction: "outbound",
        existsInLoaded: Boolean(targetEnt),
      });
    }

    for (const other of entities) {
      if (other.entity_id === selectedEntity.entity_id) continue;
      for (const rel of other.relationships) {
        if (rel.target_id === selectedEntity.entity_id) {
          const key = `in:${rel.predicate}:${other.entity_id}`;
          if (seen.has(key)) continue;
          seen.add(key);
          links.push({
            predicate: rel.predicate,
            target_id: other.entity_id,
            target_type: other.type,
            target_label: getEntityDisplayName(other),
            direction: "inbound",
            existsInLoaded: true,
          });
        }
      }
    }

    return links;
  }, [entities, entityById, selectedEntity]);

  const connBadge = getConnectionBadge(connectionMode, liveEnabled);

  const handleZoomIn = () => setZoom((z) => Math.min(2.4, +(z + 0.25).toFixed(2)));
  const handleZoomOut = () => setZoom((z) => Math.max(0.75, +(z - 0.25).toFixed(2)));
  const handleResetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handlePointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if ((e.target as HTMLElement).closest("[data-pin-node='true']")) return;
    didDragRef.current = false;
    setIsDragging(true);
    dragStartRef.current = {
      clientX: e.clientX,
      clientY: e.clientY,
      panX: pan.x,
      panY: pan.y,
    };
  };

  const handlePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!isDragging || !dragStartRef.current) return;
    const dx = e.clientX - dragStartRef.current.clientX;
    const dy = e.clientY - dragStartRef.current.clientY;
    if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
      didDragRef.current = true;
    }
    setPan({
      x: Math.max(-320, Math.min(320, dragStartRef.current.panX + dx)),
      y: Math.max(-220, Math.min(220, dragStartRef.current.panY + dy)),
    });
  };

  const handlePointerUp = (e: React.PointerEvent<SVGSVGElement>) => {
    const clickedBlankCanvas =
      isDragging &&
      !didDragRef.current &&
      !(e.target as HTMLElement).closest("[data-pin-node='true']");
    setIsDragging(false);
    dragStartRef.current = null;
    if (clickedBlankCanvas && selectedId) {
      setSelectedId(null);
    }
  };

  const handleJumpToEntity = (targetId: string) => {
    if (entityById.has(targetId)) {
      if (typeFilter !== "ALL") {
        const target = entityById.get(targetId);
        if (target && target.type !== typeFilter) {
          setTypeFilter("ALL");
        }
      }
      if (alertsOnly) {
        setAlertsOnly(false);
      }
      if (searchQuery) {
        setSearchQuery("");
      }
      setSelectedId(targetId);
    }
  };

  const handleCopyJsonLd = async () => {
    if (!selectedEntity) return;
    try {
      const jsonStr = JSON.stringify(
        buildCanonicalJsonLd(selectedEntity),
        null,
        2
      );
      await navigator.clipboard.writeText(jsonStr);
      setCopiedJsonLd(true);
      setTimeout(() => setCopiedJsonLd(false), 1800);
    } catch {
      /* Clipboard không khả dụng */
    }
  };

  const lonTicks = useMemo(() => {
    const steps = 4;
    const usableW = SVG_WIDTH - SVG_PAD_LEFT - SVG_PAD_RIGHT;
    return Array.from({ length: steps + 1 }, (_, i) => {
      const ratio = i / steps;
      const val =
        geoBounds.minLon + (geoBounds.maxLon - geoBounds.minLon) * ratio;
      const x = SVG_PAD_LEFT + usableW * ratio;
      return { x, label: `${val.toFixed(4)}°E` };
    });
  }, [geoBounds]);

  const latTicks = useMemo(() => {
    const steps = 3;
    return Array.from({ length: steps + 1 }, (_, i) => {
      const ratio = i / steps;
      const val =
        geoBounds.minLat + (geoBounds.maxLat - geoBounds.minLat) * ratio;
      const y =
        SVG_HEIGHT - SVG_PAD_Y - (SVG_HEIGHT - SVG_PAD_Y * 2) * ratio;
      return { y, label: `${val.toFixed(4)}°N` };
    });
  }, [geoBounds]);

  return (
    <div className="p-4 md:p-5 pb-20 space-y-3 max-w-[1600px] mx-auto animate-fade-in">
      {/* ═══════════════════════════════════════════════════════════
          1. HEADER 1 THANH GỌN GÀNG + THANH LỌC TIẾNG VIỆT 1 DÒNG
         ═══════════════════════════════════════════════════════════ */}
      <section className="card p-3.5 md:p-4 space-y-3 relative">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Trái: Tên trang + Trạng thái + Bộ đếm */}
          <div className="flex flex-wrap items-center gap-2.5 min-w-0">
            <div
              className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0 border border-accent/25 bg-accent-soft text-accent"
              aria-hidden="true"
            >
              <Network className="w-4 h-4" />
            </div>
            <h1 className="font-heading text-lg font-bold text-ink tracking-tight">
              Bản sao số
            </h1>

            <button
              type="button"
              onClick={() => setLiveEnabled(!liveEnabled)}
              title={connBadge.detailLabel}
              aria-pressed={liveEnabled}
              className={clsx(
                "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border transition-colors",
                connBadge.pillClass
              )}
            >
              <span
                className={clsx(
                  "w-1.5 h-1.5 rounded-full shrink-0",
                  liveEnabled && "animate-pulse"
                )}
                style={{ backgroundColor: connBadge.dotColor }}
              />
              {connBadge.shortLabel}
            </button>

            <span className="text-xs text-muted tabular-nums">
              <strong className="font-semibold text-ink">{entities.length}</strong>{" "}
              thực thể
              {alertCount > 0 && (
                <>
                  {" · "}
                  <strong className="font-semibold text-semantic-rose">
                    {alertCount} cảnh báo
                  </strong>
                </>
              )}
            </span>
          </div>

          {/* Phải: Tìm kiếm + Chế độ + Đồng bộ + Kiến trúc */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-48 sm:w-56">
              <Search className="w-3.5 h-3.5 text-dim absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Tìm thực thể..."
                aria-label="Tìm kiếm thực thể số"
                className="input-field input-field-icon py-1 text-xs h-8"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => setSearchQuery("")}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-dim hover:text-ink"
                  aria-label="Xóa tìm kiếm"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            <div
              className="inline-flex rounded-lg p-0.5 bg-paper-subtle border border-line shrink-0"
              role="tablist"
              aria-label="Chế độ hiển thị"
            >
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "map"}
                onClick={() => setViewMode("map")}
                className={clsx(
                  "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all",
                  viewMode === "map"
                    ? "bg-paper-white text-ink shadow-sm border border-line"
                    : "text-muted hover:text-ink"
                )}
              >
                <MapIcon className="w-3.5 h-3.5" />
                Đồ thị
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "grid"}
                onClick={() => setViewMode("grid")}
                className={clsx(
                  "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all",
                  viewMode === "grid"
                    ? "bg-paper-white text-ink shadow-sm border border-line"
                    : "text-muted hover:text-ink"
                )}
              >
                <LayoutGrid className="w-3.5 h-3.5" />
                Danh sách
              </button>
            </div>

            <button
              type="button"
              onClick={() => void syncFromPlugins()}
              disabled={isSyncing}
              className="btn-ghost btn-sm h-8 border border-accent/30 bg-accent-soft/40 text-accent hover:bg-accent-soft"
              title="Đồng bộ tự động dữ liệu từ các Plugin đang bật"
            >
              <RefreshCw
                className={clsx("w-3.5 h-3.5", isSyncing && "animate-spin")}
              />
              {isSyncing ? "Đang đồng bộ..." : "Đồng bộ"}
            </button>

            <button
              type="button"
              onClick={() => setShowArchitecture((prev) => !prev)}
              aria-expanded={showArchitecture}
              className={clsx(
                "btn-ghost btn-sm h-8 border",
                showArchitecture
                  ? "border-accent bg-accent-soft text-accent"
                  : "border-line text-muted hover:text-ink"
              )}
              title="Xem kiến trúc đồng bộ Lớp 3 (NGSI-LD, Outbox, PostGIS, PII Gatekeeper)"
            >
              <Server className="w-3.5 h-3.5" />
              Kiến trúc
            </button>
          </div>
        </div>

        {/* Popover / Panel Kiến trúc (ẩn mặc định, mở khi bấm nút Kiến trúc) */}
        {showArchitecture && (
          <div className="p-3.5 rounded-xl bg-paper-subtle border border-line space-y-3 animate-scale-in">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-semibold text-ink">
                  Luồng dữ liệu thời gian thực ETSI NGSI-LD v1.6
                </span>
                <span className="mono-tag inline-flex items-center gap-1">
                  <ShieldCheck className="w-3.5 h-3.5 text-semantic-emerald" />
                  PII Gatekeeper Active
                </span>
                <span className="text-dim">•</span>
                <span className="text-muted">
                  Nguồn:{" "}
                  <code className="font-mono text-[11px] text-ink-soft">
                    {source}
                  </code>{" "}
                  · {formatTimeShort(lastUpdatedAt)}
                </span>
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => void refresh()}
                  disabled={isRefreshing}
                  className="btn-ghost btn-sm h-7 text-xs"
                >
                  <RefreshCw
                    className={clsx(
                      "w-3 h-3",
                      isRefreshing && "animate-spin"
                    )}
                  />
                  Làm mới
                </button>
                <button
                  type="button"
                  onClick={() => setShowArchitecture(false)}
                  className="icon-btn p-1"
                  aria-label="Đóng bảng kiến trúc"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
              <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-paper-white border border-line">
                <div className="flex items-center gap-2 min-w-0">
                  <Database className="w-4 h-4 text-accent shrink-0" />
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-ink truncate">
                      ① PostgreSQL Outbox (ACID)
                    </div>
                    <div className="text-[11px] text-dim truncate">
                      Transactional Event Capture & RLS
                    </div>
                  </div>
                </div>
                <ArrowRight className="w-3.5 h-3.5 text-accent shrink-0 hidden md:block" />
              </div>

              <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-paper-white border border-line">
                <div className="flex items-center gap-2 min-w-0">
                  <Server className="w-4 h-4 text-accent shrink-0" />
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-ink truncate">
                      ② FIWARE Orion-LD (NGSI-LD)
                    </div>
                    <div className="text-[11px] text-dim truncate">
                      Context Broker & Anti-Loop Sync
                    </div>
                  </div>
                </div>
                <ArrowRight className="w-3.5 h-3.5 text-accent shrink-0 hidden md:block" />
              </div>

              <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-paper-white border border-line">
                <div className="flex items-center gap-2 min-w-0">
                  <Activity className="w-4 h-4 text-semantic-emerald shrink-0" />
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-ink truncate">
                      ③ PostGIS Spatial & Hasura Live
                    </div>
                    <div className="text-[11px] text-dim truncate">
                      WGS84 Geometry • {connBadge.detailLabel}
                    </div>
                  </div>
                </div>
                <Radio className="w-3.5 h-3.5 text-semantic-emerald shrink-0" />
              </div>
            </div>
          </div>
        )}

        {/* Thanh lọc 1 dòng tiếng Việt (chỉ hiện loại đang có dữ liệu) */}
        {(entities.length > 0 || alertsOnly) && (
          <div className="flex items-center gap-1.5 overflow-x-auto pt-1 pb-0.5 border-t border-line/60">
            {visibleFilterTabs.map((tab) => {
              const active = typeFilter === tab.key;
              return (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setTypeFilter(tab.key)}
                  className={clsx(
                    "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all border shrink-0 tabular-nums",
                    active
                      ? "bg-accent-solid text-white border-transparent shadow-sm"
                      : "bg-paper-white text-muted border-line hover:border-line-hi hover:text-ink"
                  )}
                >
                  <span>{tab.label}</span>
                  <span
                    className={clsx(
                      "text-[11px] font-semibold",
                      active ? "text-white/85" : "text-dim"
                    )}
                  >
                    {tab.count}
                  </span>
                </button>
              );
            })}

            {alertCount > 0 && (
              <button
                type="button"
                onClick={() => setAlertsOnly((prev) => !prev)}
                aria-pressed={alertsOnly}
                className={clsx(
                  "ml-auto inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all border shrink-0 tabular-nums",
                  alertsOnly
                    ? "bg-danger-light text-semantic-rose border-semantic-rose/40"
                    : "bg-paper-white text-muted border-line hover:border-semantic-amber/50 hover:text-ink"
                )}
              >
                <AlertTriangle className="w-3.5 h-3.5 text-semantic-amber" />
                Chỉ xem cảnh báo ({alertCount})
              </button>
            )}
          </div>
        )}

        {/* Thông báo kết quả đồng bộ từ Plugin */}
        {lastSyncResult && !error && (
          <div className="flex items-center justify-between gap-3 px-3 py-2 rounded-lg border border-semantic-emerald/30 bg-success-light text-xs text-ink animate-scale-in">
            <div className="flex items-center gap-2 min-w-0">
              <CheckCircle2 className="w-4 h-4 text-semantic-emerald shrink-0" />
              <span className="truncate">
                Đã kiểm tra{" "}
                <strong className="font-semibold tabular-nums">
                  {lastSyncResult.plugins_checked}
                </strong>{" "}
                plugin · đồng bộ{" "}
                <strong className="font-semibold tabular-nums">
                  {lastSyncResult.entities_synced}
                </strong>{" "}
                thực thể
                {lastSyncResult.entities_pruned > 0 && (
                  <>
                    {" · đã dọn "}
                    <strong className="font-semibold tabular-nums">
                      {lastSyncResult.entities_pruned}
                    </strong>{" "}
                    bản ghi cũ
                  </>
                )}
                {lastSyncResult.outbox_processed > 0 && (
                  <>
                    {" · xả "}
                    <strong className="font-semibold tabular-nums">
                      {lastSyncResult.outbox_processed}
                    </strong>{" "}
                    sự kiện outbox
                  </>
                )}
              </span>
            </div>
            <button
              type="button"
              onClick={clearSyncResult}
              className="icon-btn p-1 shrink-0"
              aria-label="Đóng thông báo đồng bộ"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Thông báo lỗi hoặc hướng dẫn nạp dữ liệu thật (#925) */}
        {error && (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 rounded-lg border border-semantic-amber/30 bg-warning-light text-xs text-ink">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-semantic-amber shrink-0" />
              <span>{error}</span>
            </div>
            <button
              type="button"
              onClick={() => void refresh()}
              className="btn-ghost btn-sm shrink-0"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Thử lại
            </button>
          </div>
        )}

        {!isLoading && !error && entities.length === 0 && (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3.5 rounded-lg border border-line bg-paper-subtle text-xs text-muted">
            <div className="flex items-start gap-2.5">
              <MapPin className="w-4 h-4 text-accent shrink-0 mt-0.5" />
              <div className="space-y-1">
                <p className="text-ink font-medium">
                  {schemaReady
                    ? "Chưa có thực thể số nào trong context.entity_state."
                    : "Bảng context.entity_state chưa sẵn sàng (cần chạy migration Alembic)."}
                </p>
                <p>
                  {emptyHint ||
                    "Hãy nạp dữ liệu thật qua POST /api/v1/context/entities, script deploy/scripts/seed_context_entities.sql hoặc bấm Đồng bộ từ Plugin."}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => void refresh()}
              className="btn-ghost btn-sm shrink-0"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Kiểm tra lại
            </button>
          </div>
        )}
      </section>

      {/* ═══════════════════════════════════════════════════════════
          2. KHÔNG GIAN CHÍNH: ĐỒ THỊ / DANH SÁCH + INSPECTOR (CHỈ MỞ KHI CHỌN)
         ═══════════════════════════════════════════════════════════ */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <div
          className={clsx(
            selectedEntity ? "lg:col-span-8" : "lg:col-span-12",
            "space-y-3"
          )}
        >
          {viewMode === "map" ? (
            <div className="card overflow-hidden">
              {/* Thanh công cụ Canvas gọn */}
              <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 border-b border-line bg-paper-subtle/50">
                <div className="flex flex-wrap items-center gap-2.5 text-xs text-muted">
                  {hasSpatialEntities ? (
                    <div
                      className="inline-flex rounded-lg p-0.5 bg-paper-white border border-line"
                      role="tablist"
                      aria-label="Chế độ bản đồ và đồ thị"
                    >
                      <button
                        type="button"
                        role="tab"
                        aria-selected={effectiveCanvasMode === "gps"}
                        onClick={() => setCanvasMode("gps")}
                        className={clsx(
                          "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all tabular-nums",
                          effectiveCanvasMode === "gps"
                            ? "bg-accent-solid text-white shadow-sm"
                            : "text-muted hover:text-ink"
                        )}
                      >
                        <MapPin className="w-3.5 h-3.5" />
                        Bản đồ GPS ({spatialCount})
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={effectiveCanvasMode === "topology"}
                        onClick={() => setCanvasMode("topology")}
                        className={clsx(
                          "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all tabular-nums",
                          effectiveCanvasMode === "topology"
                            ? "bg-accent-solid text-white shadow-sm"
                            : "text-muted hover:text-ink"
                        )}
                      >
                        <Network className="w-3.5 h-3.5" />
                        Đồ thị toàn bộ ({filteredEntities.length})
                      </button>
                    </div>
                  ) : (
                    <div className="inline-flex items-center gap-1.5 font-medium text-ink">
                      <Network className="w-3.5 h-3.5 text-accent" />
                      <span>Đồ thị toàn bộ ({filteredEntities.length})</span>
                    </div>
                  )}
                  <span className="hidden sm:inline">
                    Di chuột hoặc bấm vào điểm nút để lọc liên kết
                  </span>
                </div>

                <div className="flex items-center gap-3">
                  <div className="hidden md:flex items-center gap-2.5 text-[11px] text-muted">
                    <span className="inline-flex items-center gap-1">
                      <span
                        className="w-2 h-2 rounded-full"
                        style={{ background: "var(--emerald)" }}
                      />
                      Ổn định
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span
                        className="w-2 h-2 rounded-full"
                        style={{ background: "var(--cyan)" }}
                      />
                      Đang bận
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span
                        className="w-2 h-2 rounded-full"
                        style={{ background: "var(--amber)" }}
                      />
                      Cảnh báo
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span
                        className="w-2 h-2 rounded-full"
                        style={{ background: "var(--rose)" }}
                      />
                      Khẩn cấp
                    </span>
                  </div>

                  <div className="inline-flex items-center rounded-lg border border-line bg-paper-white p-0.5">
                    <button
                      type="button"
                      onClick={handleZoomOut}
                      className="icon-btn w-6 h-6"
                      title="Thu nhỏ"
                      aria-label="Thu nhỏ bản đồ"
                    >
                      <ZoomOut className="w-3.5 h-3.5" />
                    </button>
                    <span className="px-1.5 text-[11px] font-mono tabular-nums text-ink-soft">
                      {Math.round(zoom * 100)}%
                    </span>
                    <button
                      type="button"
                      onClick={handleZoomIn}
                      className="icon-btn w-6 h-6"
                      title="Phóng to"
                      aria-label="Phóng to bản đồ"
                    >
                      <ZoomIn className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={handleResetView}
                      className="icon-btn w-6 h-6 border-l border-line rounded-l-none"
                      title="Đặt lại góc nhìn"
                      aria-label="Đặt lại góc nhìn bản đồ"
                    >
                      <RotateCcw className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              </div>

              {/* SVG Canvas: Dot-Grid + Focus Mode */}
              <div className="relative w-full aspect-[16/8.8] min-h-[420px] bg-paper select-none overflow-hidden">
                <svg
                  viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
                  className={clsx(
                    "w-full h-full block",
                    isDragging ? "cursor-grabbing" : "cursor-grab"
                  )}
                  onPointerDown={handlePointerDown}
                  onPointerMove={handlePointerMove}
                  onPointerUp={handlePointerUp}
                  onPointerLeave={handlePointerUp}
                  role="img"
                  aria-label="Đồ thị Bản sao số"
                >
                  <defs>
                    <pattern
                      id="dt-dot-grid"
                      width="22"
                      height="22"
                      patternUnits="userSpaceOnUse"
                    >
                      <circle
                        cx="2"
                        cy="2"
                        r="1.1"
                        fill="var(--line-hi)"
                        fillOpacity="0.6"
                      />
                    </pattern>
                  </defs>

                  <rect
                    x="0"
                    y="0"
                    width={SVG_WIDTH}
                    height={SVG_HEIGHT}
                    fill="var(--paper)"
                  />
                  <rect
                    x="0"
                    y="0"
                    width={SVG_WIDTH}
                    height={SVG_HEIGHT}
                    fill="url(#dt-dot-grid)"
                  />

                  <g
                    transform={`translate(${SVG_WIDTH / 2 + pan.x}, ${
                      SVG_HEIGHT / 2 + pan.y
                    }) scale(${zoom}) translate(${-SVG_WIDTH / 2}, ${
                      -SVG_HEIGHT / 2
                    })`}
                  >
                    {/* Lưới tọa độ WGS84 tinh tế khi ở chế độ Bản đồ GPS */}
                    {effectiveCanvasMode === "gps" && projectedPins.length > 0 && (
                      <>
                        {lonTicks.map((t) => (
                          <g key={`lon-${t.label}`}>
                            <line
                              x1={t.x}
                              y1={SVG_PAD_Y - 12}
                              x2={t.x}
                              y2={SVG_HEIGHT - SVG_PAD_Y + 12}
                              stroke="var(--line)"
                              strokeWidth="0.7"
                              strokeOpacity="0.55"
                            />
                            <text
                              x={t.x}
                              y={SVG_HEIGHT - 14}
                              textAnchor="middle"
                              fill="var(--dim)"
                              fontSize="9.5"
                              fontFamily="monospace"
                            >
                              {t.label}
                            </text>
                          </g>
                        ))}

                        {latTicks.map((t) => (
                          <g key={`lat-${t.label}`}>
                            <line
                              x1={SVG_PAD_LEFT - 12}
                              y1={t.y}
                              x2={SVG_WIDTH - SVG_PAD_RIGHT + 12}
                              y2={t.y}
                              stroke="var(--line)"
                              strokeWidth="0.7"
                              strokeOpacity="0.55"
                            />
                            <text
                              x={SVG_PAD_LEFT - 18}
                              y={t.y + 3}
                              textAnchor="end"
                              fill="var(--dim)"
                              fontSize="9.5"
                              fontFamily="monospace"
                            >
                              {t.label}
                            </text>
                          </g>
                        ))}
                      </>
                    )}

                    {/* Khung cụm gọn tiếng Việt ở chế độ Đồ thị toàn bộ */}
                    {effectiveCanvasMode === "topology" &&
                      topologyData.groups.map((grp) => (
                        <g key={`topo-grp-${grp.type}`}>
                          <rect
                            x={grp.x}
                            y={grp.y}
                            width={grp.w}
                            height={grp.h}
                            rx="12"
                            fill="var(--paper-subtle)"
                            fillOpacity="0.45"
                            stroke="var(--line)"
                            strokeWidth="1"
                          />
                          <text
                            x={grp.x + 12}
                            y={grp.y + 20}
                            fill="var(--muted)"
                            fontSize="10.5"
                            fontWeight="600"
                          >
                            {`${getTypeLabel(grp.type)} · ${grp.count}`}
                          </text>
                        </g>
                      ))}

                    {/* Cạnh đồ thị với Focus Mode (hết mạng nhện) */}
                    {allCanvasEdges.map((edge) => {
                      const isHighlighted =
                        activeFocusId !== null &&
                        (edge.fromId === activeFocusId ||
                          edge.toId === activeFocusId);
                      const mx = (edge.fromX + edge.toX) / 2;
                      const my = (edge.fromY + edge.toY) / 2 - 12;

                      const strokeColor = isHighlighted
                        ? "var(--accent)"
                        : "var(--line-hi)";
                      const strokeOpacity =
                        activeFocusId === null
                          ? 0.28
                          : isHighlighted
                            ? 0.9
                            : 0.08;
                      const strokeWidth = isHighlighted ? 1.85 : 1;

                      return (
                        <g key={edge.key}>
                          <path
                            d={`M ${edge.fromX} ${edge.fromY} Q ${mx} ${my} ${edge.toX} ${edge.toY}`}
                            fill="none"
                            stroke={strokeColor}
                            strokeOpacity={strokeOpacity}
                            strokeWidth={strokeWidth}
                          />
                        </g>
                      );
                    })}

                    {/* Pin / Node kèm Icon phân loại bên trong + Focus Mode */}
                    {canvasPins.map(({ entity, x, y, labelOffsetY }) => {
                      const st = getStatusConfig(entity.status_indicator);
                      const Icon = getTypeIcon(entity.type);
                      const isSelected =
                        selectedEntity?.entity_id === entity.entity_id;
                      const isDimmed =
                        focusedNodeIds !== null &&
                        !focusedNodeIds.has(entity.entity_id);
                      const shortLabel = truncateLabel(
                        getEntityDisplayName(entity)
                      );
                      const pillW = shortLabel.length * 6.0 + 18;

                      return (
                        <g
                          key={entity.entity_id}
                          data-pin-node="true"
                          transform={`translate(${x}, ${y})`}
                          opacity={isDimmed ? 0.22 : 1}
                          onMouseEnter={() => setHoveredId(entity.entity_id)}
                          onMouseLeave={() =>
                            setHoveredId((prev) =>
                              prev === entity.entity_id ? null : prev
                            )
                          }
                          onClick={(ev) => {
                            ev.stopPropagation();
                            setSelectedId(entity.entity_id);
                          }}
                          className="cursor-pointer transition-opacity duration-150"
                        >
                          {st.pulse && !isDimmed && (
                            <circle
                              r={isSelected ? 22 : 18}
                              fill={st.colorVar}
                              fillOpacity="0.16"
                            >
                              <animate
                                attributeName="r"
                                values={isSelected ? "15;25;15" : "13;21;13"}
                                dur={
                                  entity.status_indicator === "critical"
                                    ? "1.5s"
                                    : "2.4s"
                                }
                                repeatCount="indefinite"
                              />
                              <animate
                                attributeName="fill-opacity"
                                values="0.28;0.04;0.28"
                                dur={
                                  entity.status_indicator === "critical"
                                    ? "1.5s"
                                    : "2.4s"
                                }
                                repeatCount="indefinite"
                              />
                            </circle>
                          )}

                          {isSelected && (
                            <circle
                              r="18"
                              fill="none"
                              stroke="var(--accent)"
                              strokeWidth="2"
                            />
                          )}

                          <circle
                            r={isSelected ? 15 : 13}
                            fill="var(--paper-white)"
                            stroke={st.colorVar}
                            strokeWidth={isSelected ? 2.6 : 2}
                          />

                          <Icon
                            x={-6.5}
                            y={-6.5}
                            width={13}
                            height={13}
                            stroke={st.colorVar}
                            strokeWidth={2.1}
                          />

                          <g transform={`translate(0, ${labelOffsetY})`}>
                            <rect
                              x={-pillW / 2}
                              y="-14"
                              width={pillW}
                              height="18"
                              rx="5"
                              fill={
                                isSelected
                                  ? "var(--ink)"
                                  : "var(--paper-white)"
                              }
                              fillOpacity={isSelected ? 1 : 0.94}
                              stroke={
                                isSelected ? "var(--ink)" : "var(--line-hi)"
                              }
                              strokeWidth="0.9"
                            />
                            <text
                              x="0"
                              y="-2"
                              textAnchor="middle"
                              fill={
                                isSelected ? "var(--paper-white)" : "var(--ink)"
                              }
                              fontSize="9.8"
                              fontWeight={isSelected ? "700" : "500"}
                            >
                              {shortLabel}
                            </text>
                          </g>
                        </g>
                      );
                    })}
                  </g>
                </svg>

                {isLoading && (
                  <div className="absolute inset-0 bg-paper/70 backdrop-blur-[1px] flex items-center justify-center">
                    <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-paper-white border border-line shadow-card text-xs font-medium text-ink">
                      <RefreshCw className="w-4 h-4 animate-spin text-accent" />
                      Đang tải Bản sao số...
                    </div>
                  </div>
                )}
              </div>
            </div>
          ) : (
            /* ═══════════════════════════════════════════════════════════
               CHẾ ĐỘ DANH SÁCH (SẠCH & TỐI GIẢN: TÊN + LOẠI, TRẠNG THÁI, LIÊN KẾT)
               ═══════════════════════════════════════════════════════════ */
            <div className="card p-4 space-y-3">
              {filteredEntities.length === 0 ? (
                <div className="py-12 text-center text-sm text-muted">
                  Không có thực thể nào khớp với bộ lọc hiện tại.
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                  {filteredEntities.map((entity) => {
                    const Icon = getTypeIcon(entity.type);
                    const st = getStatusConfig(entity.status_indicator);
                    const isSelected =
                      selectedEntity?.entity_id === entity.entity_id;

                    return (
                      <button
                        key={entity.entity_id}
                        type="button"
                        onClick={() => setSelectedId(entity.entity_id)}
                        className={clsx(
                          "card-interactive text-left p-3.5 space-y-3",
                          isSelected &&
                            "ring-2 ring-accent border-accent bg-accent-soft/30"
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-2.5 min-w-0">
                            <div className="w-8 h-8 rounded-lg flex items-center justify-center bg-paper-subtle border border-line text-accent shrink-0">
                              <Icon className="w-4 h-4" />
                            </div>
                            <div className="text-sm font-semibold text-ink truncate">
                              {getEntityDisplayName(entity)}
                            </div>
                          </div>
                          <span className="tag-chip shrink-0">
                            {getTypeLabel(entity.type)}
                          </span>
                        </div>

                        <div className="flex items-center justify-between gap-2 pt-2 border-t border-line/70 text-xs">
                          <span className={st.badgeClass}>{st.label}</span>
                          <span className="inline-flex items-center gap-1 text-[11px] text-muted tabular-nums">
                            <GitFork className="w-3 h-3 text-accent" />
                            {entity.relationships.length} liên kết
                          </span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>

        {/* ═══════════════════════════════════════════════════════════
            3. INSPECTOR DRAWER BÊN PHẢI (2 TAB: TỔNG QUAN / KỸ THUẬT)
           ═══════════════════════════════════════════════════════════ */}
        {selectedEntity && (
          <aside
            aria-label="Chi tiết thực thể bản sao số"
            className="lg:col-span-4 card overflow-hidden animate-scale-in"
          >
            <div className="p-4 border-b border-line bg-paper-subtle/50 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2.5 min-w-0">
                  {(() => {
                    const Icon = getTypeIcon(selectedEntity.type);
                    return (
                      <div className="w-9 h-9 rounded-lg flex items-center justify-center bg-accent-soft border border-accent/25 text-accent shrink-0 mt-0.5">
                        <Icon className="w-4 h-4" />
                      </div>
                    );
                  })()}
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="tag-chip">
                        {getTypeLabel(selectedEntity.type)}
                      </span>
                      <span
                        className={
                          getStatusConfig(selectedEntity.status_indicator)
                            .badgeClass
                        }
                      >
                        {
                          getStatusConfig(selectedEntity.status_indicator)
                            .label
                        }
                      </span>
                    </div>
                    <h2 className="text-base font-bold text-ink mt-1 leading-snug">
                      {getEntityDisplayName(selectedEntity)}
                    </h2>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => setSelectedId(null)}
                  className="icon-btn p-1.5 shrink-0"
                  aria-label="Đóng bảng chi tiết thực thể"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div
                className="grid grid-cols-2 gap-1 p-1 rounded-lg bg-paper-white border border-line"
                role="tablist"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={inspectorTab === "overview"}
                  onClick={() => setInspectorTab("overview")}
                  className={clsx(
                    "inline-flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-md text-xs font-medium transition-all",
                    inspectorTab === "overview"
                      ? "bg-accent-solid text-white shadow-sm"
                      : "text-muted hover:text-ink"
                  )}
                >
                  <GitFork className="w-3.5 h-3.5" />
                  Tổng quan
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={inspectorTab === "technical"}
                  onClick={() => setInspectorTab("technical")}
                  className={clsx(
                    "inline-flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-md text-xs font-medium transition-all",
                    inspectorTab === "technical"
                      ? "bg-accent-solid text-white shadow-sm"
                      : "text-muted hover:text-ink"
                  )}
                >
                  <Code2 className="w-3.5 h-3.5" />
                  Kỹ thuật
                </button>
              </div>
            </div>

            <div className="p-4 max-h-[540px] overflow-y-auto space-y-4">
              {inspectorTab === "overview" ? (
                <>
                  {selectedEntity.source_plugin && (
                    <Link
                      href={`/plugins/${encodeURIComponent(selectedEntity.source_plugin)}`}
                      className="w-full btn-accent btn-sm justify-center"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                      Mở trong phân hệ nghiệp vụ
                    </Link>
                  )}

                  {/* Thuộc tính chính */}
                  <div className="space-y-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-dim">
                      Thuộc tính chính
                    </h3>
                    {(() => {
                      const props = extractNormalizedProperties(selectedEntity);
                      if (props.length === 0) {
                        return (
                          <div className="p-3 rounded-lg border border-line text-xs text-muted">
                            Chưa có thuộc tính bổ sung.
                          </div>
                        );
                      }
                      return (
                        <div className="divide-y divide-line rounded-lg border border-line bg-paper-white">
                          {props.map((p) => (
                            <div
                              key={p.key}
                              className="flex items-center justify-between gap-3 px-3 py-2 text-xs"
                            >
                              <span className="font-mono text-muted truncate">
                                {p.key}
                              </span>
                              <span className="font-medium text-ink text-right break-all tabular-nums">
                                {p.value}
                                {p.unitCode && (
                                  <span className="ml-1 text-[11px] font-mono text-dim">
                                    ({p.unitCode})
                                  </span>
                                )}
                              </span>
                            </div>
                          ))}
                        </div>
                      );
                    })()}
                  </div>

                  {/* Thực thể liên quan */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-dim">
                        Thực thể liên quan
                      </h3>
                      <span className="tag-chip tabular-nums">
                        {selectedGraphLinks.length} liên kết
                      </span>
                    </div>

                    {selectedGraphLinks.length === 0 ? (
                      <div className="p-3.5 rounded-lg border border-dashed border-line text-xs text-muted text-center">
                        Chưa có liên kết sang thực thể khác.
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {selectedGraphLinks.map((rel, idx) => {
                          const TargetIcon = getTypeIcon(rel.target_type);
                          return (
                            <button
                              key={`${rel.direction}-${rel.predicate}-${rel.target_id}-${idx}`}
                              type="button"
                              disabled={!rel.existsInLoaded}
                              onClick={() => handleJumpToEntity(rel.target_id)}
                              className={clsx(
                                "w-full text-left p-2.5 rounded-lg border transition-all flex items-center justify-between gap-2.5",
                                rel.existsInLoaded
                                  ? "bg-paper-white border-line hover:border-accent hover:bg-accent-soft/40 cursor-pointer group"
                                  : "bg-paper-subtle/50 border-line opacity-75 cursor-default"
                              )}
                            >
                              <div className="min-w-0 space-y-1">
                                <div className="flex items-center gap-1.5 text-[11px] font-mono text-accent">
                                  <span>
                                    {rel.direction === "outbound" ? "→" : "←"}
                                  </span>
                                  <span className="font-semibold">
                                    {rel.predicate}
                                  </span>
                                  <span className="tag-chip">
                                    {getTypeLabel(rel.target_type)}
                                  </span>
                                </div>
                                <div className="flex items-center gap-2 min-w-0">
                                  <TargetIcon className="w-3.5 h-3.5 text-muted shrink-0" />
                                  <span className="text-xs font-semibold text-ink truncate">
                                    {rel.target_label}
                                  </span>
                                </div>
                              </div>

                              {rel.existsInLoaded && (
                                <ArrowRight className="w-4 h-4 text-dim group-hover:text-accent group-hover:translate-x-0.5 transition-all shrink-0" />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </>
              ) : (
                /* Tab 2: Kỹ thuật (PII Gatekeeper, URN, WGS84, JSON-LD) */
                <div className="space-y-3.5">
                  <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg border border-semantic-emerald/25 bg-success-light text-xs">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-semantic-emerald">
                      <ShieldCheck className="w-4 h-4 shrink-0" />
                      PII Gatekeeper Protected
                    </span>
                    <span className="text-[11px] text-muted">
                      Zero PII Leaked
                    </span>
                  </div>

                  <div className="space-y-1">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-dim">
                      URN định danh
                    </div>
                    <div className="p-2.5 rounded-lg bg-paper-subtle border border-line font-mono text-[11px] text-ink-soft break-all">
                      {selectedEntity.entity_id}
                    </div>
                  </div>

                  <div className="p-2.5 rounded-lg bg-paper-subtle/70 border border-line flex items-center justify-between gap-2 text-xs">
                    <span className="text-muted inline-flex items-center gap-1.5">
                      <MapPin className="w-3.5 h-3.5 text-accent" />
                      Tọa độ PostGIS (WGS84):
                    </span>
                    {selectedEntity.coordinates ? (
                      <span className="font-mono font-semibold text-ink tabular-nums">
                        [{selectedEntity.coordinates[0].toFixed(5)},{" "}
                        {selectedEntity.coordinates[1].toFixed(5)}]
                      </span>
                    ) : (
                      <span className="text-dim italic">
                        Chưa gắn tọa độ GPS
                      </span>
                    )}
                  </div>

                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <div className="text-xs font-semibold text-ink flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-semantic-emerald" />
                        ETSI NGSI-LD v1.6 (@context)
                      </div>

                      <button
                        type="button"
                        onClick={() => void handleCopyJsonLd()}
                        className="btn-accent btn-sm shrink-0"
                      >
                        {copiedJsonLd ? (
                          <>
                            <Check className="w-3.5 h-3.5" />
                            Đã sao chép!
                          </>
                        ) : (
                          <>
                            <Copy className="w-3.5 h-3.5" />
                            Copy JSON-LD
                          </>
                        )}
                      </button>
                    </div>

                    <pre
                      className="p-3 rounded-xl font-mono text-[11px] leading-relaxed overflow-x-auto border"
                      style={{
                        background: "var(--plate)",
                        color: "#E2E8F0",
                        borderColor: "var(--plate-border)",
                      }}
                    >
                      {JSON.stringify(
                        buildCanonicalJsonLd(selectedEntity),
                        null,
                        2
                      )}
                    </pre>
                  </div>
                </div>
              )}
            </div>
          </aside>
        )}
      </div>
    </div>
  );
};
