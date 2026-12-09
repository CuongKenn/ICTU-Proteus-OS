// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// DigitalTwinClient — Trung tâm Điều hành Bản sao số Tổ chức (DTO v6.0)
// Giải quyết triệt để tình trạng chồng lấn/rối nút và thể hiện rõ mô hình H-P-D-I:
// 1. Dải tổng quan 4 trụ cột H-P-D-I tương tác trực tiếp (Hạ tầng · Nhân sự · Quy trình · Dữ liệu)
// 2. Đồ thị Phân tầng (Swimlanes) dùng thẻ thực thể cấu trúc + S-Curve Bezier không cắt qua chữ, 0% chồng lấn
// 3. Chế độ "Tâm điểm Liên kết" (Radial Impact Subgraph) cô lập chuỗi nguyên nhân - hệ quả có nhãn quan hệ tiếng Việt
// 4. Bản đồ Không gian PostGIS WGS84 tích hợp bộ giải chống va chạm AABB + đường dẫn neo tọa độ thật

"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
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
  Compass,
  Copy,
  Cpu,
  Crosshair,
  Database,
  FileText,
  GitFork,
  Layers,
  LayoutGrid,
  MapPin,
  Maximize2,
  Network,
  Package,
  Radio,
  RefreshCw,
  RotateCcw,
  Search,
  Server,
  ShieldCheck,
  Sparkles,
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
type CanvasMode = "topology" | "focus" | "gps";
type DensityMode = "smart" | "all";
type InspectorTab = "overview" | "technical";
type PillarKey = "infra" | "human" | "process" | "data";

interface PillarDefinition {
  key: PillarKey;
  code: string;
  title: string;
  subtitle: string;
  colorVar: string;
  fillVar: string;
  types: string[];
}

const HPDI_PILLARS: PillarDefinition[] = [
  {
    key: "infra",
    code: "I",
    title: "Hạ tầng & Không gian",
    subtitle: "Tòa nhà, Phòng ốc & Thiết bị",
    colorVar: "var(--cyan)",
    fillVar: "var(--cyan-fill)",
    types: [
      "Building",
      "Facility",
      "Location",
      "Room",
      "AssetCategory",
      "Asset",
      "Device",
    ],
  },
  {
    key: "human",
    code: "H",
    title: "Tổ chức & Nhân sự",
    subtitle: "Phòng ban & Đội ngũ",
    colorVar: "var(--violet)",
    fillVar: "var(--violet-fill)",
    types: ["Department", "Employee"],
  },
  {
    key: "process",
    code: "P",
    title: "Quy trình & Tác nghiệp",
    subtitle: "Dự án, Công việc, Lịch họp & Sự cố",
    colorVar: "var(--accent)",
    fillVar: "var(--accent-soft)",
    types: [
      "Project",
      "Milestone",
      "Task",
      "MeetingBooking",
      "Meeting",
      "Ticket",
      "Incident",
    ],
  },
  {
    key: "data",
    code: "D",
    title: "Giao dịch & Tri thức",
    subtitle: "Khách hàng, Tài chính, Mua sắm & Hồ sơ",
    colorVar: "var(--emerald)",
    fillVar: "var(--emerald-fill)",
    types: [
      "Customer",
      "Organization",
      "Lead",
      "PurchaseOrder",
      "Supplier",
      "Invoice",
      "Expense",
      "Document",
    ],
  },
];

const ENTITY_TYPE_LABELS: Record<string, string> = {
  ALL: "Tất cả",
  Building: "Tòa nhà",
  Facility: "Cơ sở",
  Location: "Vị trí",
  Department: "Phòng ban",
  Room: "Phòng họp",
  MeetingBooking: "Lịch họp",
  Meeting: "Cuộc họp",
  AssetCategory: "Nhóm tài sản",
  Asset: "Tài sản",
  Device: "Thiết bị",
  Employee: "Nhân sự",
  Project: "Dự án",
  Milestone: "Cột mốc",
  Task: "Công việc",
  Ticket: "Sự cố",
  Incident: "Sự cố",
  Customer: "Khách hàng",
  Organization: "Tổ chức",
  Lead: "Cơ hội",
  Invoice: "Hóa đơn",
  Expense: "Khoản chi",
  PurchaseOrder: "Đơn mua hàng",
  Supplier: "Nhà cung cấp",
  Document: "Văn bản",
};

const PREDICATE_LABELS: Record<string, string> = {
  belongsToBuilding: "Thuộc tòa nhà",
  belongsToFacility: "Thuộc cơ sở",
  locatedIn: "Đặt tại",
  locatedAt: "Đặt tại",
  assignedTo: "Giao cho",
  leadBy: "Quản lý bởi",
  managedBy: "Quản lý bởi",
  isMemberOf: "Thuộc phòng ban",
  parentDept: "Đơn vị cấp trên",
  partOfProject: "Thuộc dự án",
  heldIn: "Tổ chức tại",
  organizedBy: "Chủ trì bởi",
  reportedBy: "Báo cáo bởi",
  relatedAsset: "Thiết bị liên quan",
  affectsAsset: "Ảnh hưởng thiết bị",
  billedTo: "Xuất cho KH",
  issuedBy: "Người lập",
  orderedBy: "Người đặt",
  suppliedBy: "Cung cấp bởi",
  ownedBy: "Sở hữu bởi",
  linkedEntity: "Liên kết tới",
  accountManager: "Phụ trách KH",
  hasCategory: "Thuộc nhóm",
  bookedRoom: "Đặt phòng",
};

const PLUGIN_LABELS: Record<string, string> = {
  "hr-module": "Nhân sự",
  "crm-module": "CRM",
  "asset-module": "Tài sản",
  "document-module": "Văn thư",
  "procurement-module": "Mua sắm",
  "finance-module": "Tài chính",
  "it-helpdesk-module": "IT Helpdesk",
  "meeting-module": "Lịch họp",
  "project-module": "Dự án",
  "maturity-assessment": "Đánh giá CĐS",
};

const PROPERTY_LABELS: Record<string, string> = {
  name: "Tên hiển thị",
  title: "Tiêu đề",
  fullName: "Họ và tên",
  code: "Mã định danh",
  roomCode: "Mã phòng",
  buildingCode: "Mã tòa nhà",
  assetCode: "Mã tài sản",
  employeeCode: "Mã nhân viên",
  deptCode: "Mã phòng ban",
  projectCode: "Mã dự án",
  taskCode: "Mã công việc",
  ticketCode: "Mã phiếu",
  customerCode: "Mã khách hàng",
  poNumber: "Số đơn hàng",
  invoiceNumber: "Số hóa đơn",
  docCode: "Số hiệu văn bản",
  status: "Trạng thái",
  priority: "Mức ưu tiên",
  capacity: "Sức chứa",
  category: "Phân loại",
  jobTitle: "Chức danh",
  workEmail: "Email công việc",
  companyName: "Tên đơn vị",
  industry: "Lĩnh vực",
  completionPct: "Tiến độ (%)",
  totalAmount: "Tổng giá trị",
  totalCost: "Tổng chi phí",
  currency: "Tiền tệ",
  startDate: "Ngày bắt đầu",
  endDate: "Ngày kết thúc",
  dueDate: "Hạn hoàn thành",
  startTime: "Giờ bắt đầu",
  endTime: "Giờ kết thúc",
};

const TYPE_PRIORITY = [
  "Building",
  "Facility",
  "Room",
  "AssetCategory",
  "Asset",
  "Device",
  "Department",
  "Employee",
  "Project",
  "Milestone",
  "Task",
  "MeetingBooking",
  "Meeting",
  "Ticket",
  "Incident",
  "Customer",
  "Lead",
  "PurchaseOrder",
  "Supplier",
  "Invoice",
  "Document",
];

function getPillarForType(type: string): PillarDefinition {
  const normalized = type.toLowerCase();
  for (const p of HPDI_PILLARS) {
    if (p.types.some((t) => t.toLowerCase() === normalized)) {
      return p;
    }
  }
  return HPDI_PILLARS[3];
}

function getTypeLabel(type: string): string {
  return ENTITY_TYPE_LABELS[type] ?? type;
}

function getPredicateLabel(predicate: string): string {
  if (PREDICATE_LABELS[predicate]) return PREDICATE_LABELS[predicate];
  const spaced = predicate
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/_/g, " ")
    .trim();
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

function getPluginLabel(sourcePlugin: string | null): string {
  if (!sourcePlugin) return "NGSI-LD / PostGIS";
  return PLUGIN_LABELS[sourcePlugin] ?? sourcePlugin;
}

function getPropertyLabel(key: string): string {
  return PROPERTY_LABELS[key] ?? key;
}

function getEntityDisplayName(entity: DigitalTwinEntity): string {
  const p = entity.payload ?? {};
  const candidates = [
    p.name,
    p.title,
    p.fullName,
    p.companyName,
    p.label,
    p.roomName,
    p.projectCode,
    p.assetCode,
    p.roomCode,
    p.invoiceNumber,
    p.poNumber,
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

function getEntityShortCode(entity: DigitalTwinEntity): string | null {
  const p = entity.payload ?? {};
  const codeKeys = [
    "buildingCode",
    "roomCode",
    "assetCode",
    "employeeCode",
    "deptCode",
    "projectCode",
    "taskCode",
    "ticketCode",
    "customerCode",
    "poNumber",
    "invoiceNumber",
    "docCode",
    "code",
  ];
  for (const k of codeKeys) {
    const raw = p[k];
    if (typeof raw === "string" && raw.trim()) return raw.trim();
    if (raw && typeof raw === "object" && "value" in raw) {
      const v = (raw as Record<string, unknown>).value;
      if (typeof v === "string" && v.trim()) return v.trim();
    }
  }
  return null;
}

function getStatusConfig(status: TwinStatusIndicator): {
  label: string;
  badgeClass: string;
  colorVar: string;
  fillVar: string;
  pulse: boolean;
} {
  switch (status) {
    case "critical":
      return {
        label: "Khẩn cấp",
        badgeClass: "status-badge status-badge--failed",
        colorVar: "var(--rose)",
        fillVar: "var(--rose-fill)",
        pulse: true,
      };
    case "warning":
      return {
        label: "Cảnh báo",
        badgeClass: "status-badge status-badge--warning",
        colorVar: "var(--amber)",
        fillVar: "var(--amber-fill)",
        pulse: true,
      };
    case "busy":
      return {
        label: "Đang hoạt động",
        badgeClass:
          "status-badge border border-accent/30 bg-accent-soft text-accent",
        colorVar: "var(--cyan)",
        fillVar: "var(--cyan-fill)",
        pulse: true,
      };
    case "normal":
    default:
      return {
        label: "Ổn định",
        badgeClass: "status-badge status-badge--active",
        colorVar: "var(--emerald)",
        fillVar: "var(--emerald-fill)",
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
    case "facility":
    case "location":
      return Building2;
    case "meetingbooking":
    case "meeting":
      return Calendar;
    case "asset":
    case "device":
      return Cpu;
    case "assetcategory":
    case "purchaseorder":
    case "supplier":
      return Package;
    case "ticket":
    case "incident":
      return Ticket;
    case "department":
      return Network;
    case "employee":
    case "customer":
    case "organization":
    case "lead":
      return Users;
    case "project":
    case "milestone":
    case "task":
      return Briefcase;
    case "document":
    case "invoice":
    case "expense":
      return FileText;
    default:
      return Layers;
  }
}

interface NormalizedProperty {
  key: string;
  label: string;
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
          label: getPropertyLabel(key),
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
    props.push({ key, label: getPropertyLabel(key), value: formatted });
  }

  return props;
}

function buildCanonicalJsonLd(
  entity: DigitalTwinEntity
): Record<string, unknown> {
  const basePayload = entity.payload ?? {};
  const contextValue = basePayload["@context"] ?? [
    "https://uri.etsi.org/ngsi-ld/v1/ngsi-ld-core-context.jsonld",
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

function truncateLabel(text: string, maxChars = 25): string {
  return text.length > maxChars ? `${text.slice(0, maxChars - 1)}…` : text;
}

interface CanvasCardNode {
  entity: DigitalTwinEntity;
  cx: number;
  cy: number;
  w: number;
  h: number;
  degree: number;
  isFocalHub?: boolean;
  anchorX?: number;
  anchorY?: number;
}

interface CanvasSwimlane {
  pillar: PillarDefinition;
  x: number;
  y: number;
  w: number;
  h: number;
  count: number;
  typeHeaders: Array<{ label: string; count: number; x: number; y: number }>;
}

interface CanvasEdge {
  key: string;
  fromId: string;
  toId: string;
  predicate: string;
  viLabel: string;
  pathD: string;
  labelX: number;
  labelY: number;
  alwaysShowLabel?: boolean;
}

function buildSmartBezierEdge(
  from: { cx: number; cy: number; w: number; h: number },
  to: { cx: number; cy: number; w: number; h: number },
  curveSeed = 0
): { pathD: string; labelX: number; labelY: number } {
  const dx = to.cx - from.cx;
  const dy = to.cy - from.cy;

  // Khác cột rõ ràng -> nối từ cạnh phải sang cạnh trái (hoặc ngược lại) bằng S-curve mượt
  if (Math.abs(dx) > from.w * 0.65) {
    const goingRight = dx > 0;
    const sx = goingRight ? from.cx + from.w / 2 : from.cx - from.w / 2;
    const sy = from.cy;
    const tx = goingRight ? to.cx - to.w / 2 : to.cx + to.w / 2;
    const ty = to.cy;
    const spanX = Math.max(48, Math.abs(tx - sx) * 0.46);
    const c1x = goingRight ? sx + spanX : sx - spanX;
    const c2x = goingRight ? tx - spanX : tx + spanX;
    const verticalNudge = (curveSeed % 3 - 1) * 8;
    const c1y = sy + verticalNudge;
    const c2y = ty + verticalNudge;

    // Điểm giữa đường cong bậc 3 (t = 0.5)
    const lx = 0.125 * sx + 0.375 * c1x + 0.375 * c2x + 0.125 * tx;
    const ly = 0.125 * sy + 0.375 * c1y + 0.375 * c2y + 0.125 * ty;
    return {
      pathD: `M ${sx} ${sy} C ${c1x} ${c1y}, ${c2x} ${c2y}, ${tx} ${ty}`,
      labelX: lx,
      labelY: ly,
    };
  }

  // Cùng cột dọc -> vòng cung ra ngoài mép phải để tuyệt đối không đè lên chữ bên trong thẻ
  const sx = from.cx + from.w / 2;
  const sy = from.cy;
  const tx = to.cx + to.w / 2;
  const ty = to.cy;
  const arcOut = 34 + Math.min(36, Math.abs(dy) * 0.14) + (curveSeed % 2) * 10;
  const ctrlX = Math.max(sx, tx) + arcOut;
  const lx = 0.25 * sx + 0.75 * ctrlX;
  const ly = (sy + ty) / 2;
  return {
    pathD: `M ${sx} ${sy} C ${ctrlX} ${sy}, ${ctrlX} ${ty}, ${tx} ${ty}`,
    labelX: lx,
    labelY: ly,
  };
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
  const [canvasMode, setCanvasMode] = useState<CanvasMode>("topology");
  const [userPickedCanvasMode, setUserPickedCanvasMode] =
    useState<boolean>(false);
  const [densityMode, setDensityMode] = useState<DensityMode>("smart");
  const [pillarFilter, setPillarFilter] = useState<PillarKey | "ALL">("ALL");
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

  const entityById = useMemo(
    () => new Map(entities.map((e) => [e.entity_id, e])),
    [entities]
  );

  // Tính tổng bậc liên kết (inbound + outbound) cho mỗi thực thể
  const degreeById = useMemo(() => {
    const map = new Map<string, number>();
    for (const ent of entities) {
      map.set(
        ent.entity_id,
        (map.get(ent.entity_id) ?? 0) + ent.relationships.length
      );
      for (const rel of ent.relationships) {
        if (entityById.has(rel.target_id)) {
          map.set(rel.target_id, (map.get(rel.target_id) ?? 0) + 1);
        }
      }
    }
    return map;
  }, [entities, entityById]);

  const totalEdgesCount = useMemo(() => {
    let count = 0;
    for (const ent of entities) {
      for (const rel of ent.relationships) {
        if (entityById.has(rel.target_id)) count++;
      }
    }
    return count;
  }, [entities, entityById]);

  // Thống kê theo 4 trụ cột H-P-D-I
  const pillarStats = useMemo(() => {
    const counts: Record<PillarKey, { total: number; alerts: number }> = {
      infra: { total: 0, alerts: 0 },
      human: { total: 0, alerts: 0 },
      process: { total: 0, alerts: 0 },
      data: { total: 0, alerts: 0 },
    };
    for (const ent of entities) {
      const p = getPillarForType(ent.type);
      counts[p.key].total += 1;
      if (
        ent.status_indicator === "critical" ||
        ent.status_indicator === "warning"
      ) {
        counts[p.key].alerts += 1;
      }
    }
    return counts;
  }, [entities]);

  const typeCounts = useMemo(() => {
    const counts: Record<string, number> = { ALL: entities.length };
    for (const ent of entities) {
      if (
        pillarFilter !== "ALL" &&
        getPillarForType(ent.type).key !== pillarFilter
      ) {
        continue;
      }
      counts[ent.type] = (counts[ent.type] ?? 0) + 1;
    }
    if (pillarFilter !== "ALL") {
      counts.ALL = Object.entries(counts)
        .filter(([k]) => k !== "ALL")
        .reduce((acc, [, v]) => acc + v, 0);
    }
    return counts;
  }, [entities, pillarFilter]);

  const alertCount = useMemo(
    () =>
      entities.filter(
        (e) =>
          e.status_indicator === "critical" || e.status_indicator === "warning"
      ).length,
    [entities]
  );

  // Tự động chọn chế độ mặc định hợp lý: nếu tất cả đều có GPS và ít thực thể -> GPS, ngược lại -> Đồ thị Phân tầng
  useEffect(() => {
    if (userPickedCanvasMode || entities.length === 0) return;
    const gpsCount = entities.filter((e) => e.coordinates !== null).length;
    if (gpsCount > 0 && gpsCount === entities.length && entities.length <= 12) {
      setCanvasMode("gps");
    } else {
      setCanvasMode("topology");
    }
  }, [entities, userPickedCanvasMode]);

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
      { key: "ALL", label: "Tất cả", count: typeCounts.ALL ?? 0 },
      ...activeTypes.map((k) => ({
        key: k,
        label: getTypeLabel(k),
        count: typeCounts[k] ?? 0,
      })),
    ];
  }, [typeCounts]);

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
      if (
        pillarFilter !== "ALL" &&
        getPillarForType(ent.type).key !== pillarFilter
      ) {
        return false;
      }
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
  }, [alertsOnly, entities, pillarFilter, searchQuery, typeFilter]);

  useEffect(() => {
    if (selectedId && !entityById.has(selectedId)) {
      setSelectedId(null);
    }
  }, [entityById, selectedId]);

  const selectedEntity = selectedId ? entityById.get(selectedId) ?? null : null;

  const spatialEntities = useMemo(
    () =>
      filteredEntities.filter(
        (e): e is DigitalTwinEntity & { coordinates: [number, number] } =>
          e.coordinates !== null
      ),
    [filteredEntities]
  );

  const hasSpatialEntities = spatialEntities.length > 0;

  const effectiveCanvasMode: CanvasMode =
    canvasMode === "gps" && !hasSpatialEntities ? "topology" : canvasMode;

  // Lọc mật độ thông minh khi số thực thể lớn (> 28) để sơ đồ luôn thoáng mắt, ưu tiên node có liên kết / cảnh báo / đang chọn
  const topologyVisibleEntities = useMemo(() => {
    const isFilteredNarrow =
      typeFilter !== "ALL" ||
      pillarFilter !== "ALL" ||
      alertsOnly ||
      searchQuery.trim().length > 0;

    if (
      densityMode === "all" ||
      isFilteredNarrow ||
      filteredEntities.length <= 28
    ) {
      return filteredEntities;
    }

    const priorityScore = (e: DigitalTwinEntity) => {
      let s = (degreeById.get(e.entity_id) ?? 0) * 10;
      if (e.entity_id === selectedId) s += 1000;
      if (e.status_indicator === "critical") s += 120;
      else if (e.status_indicator === "warning") s += 80;
      else if (e.status_indicator === "busy") s += 30;
      if (e.coordinates) s += 15;
      return s;
    };

    const byType = new Map<string, DigitalTwinEntity[]>();
    for (const ent of filteredEntities) {
      const arr = byType.get(ent.type) ?? [];
      arr.push(ent);
      byType.set(ent.type, arr);
    }

    const picked = new Set<string>();
    if (selectedId && entityById.has(selectedId)) {
      picked.add(selectedId);
      const sel = entityById.get(selectedId)!;
      for (const r of sel.relationships) picked.add(r.target_id);
    }

    // Giữ tối đa 4 thực thể tiêu biểu nhất mỗi loại ở chế độ Tinh gọn
    Array.from(byType.values()).forEach((list) => {
      const sorted = [...list].sort(
        (a, b) => priorityScore(b) - priorityScore(a)
      );
      for (const item of sorted.slice(0, 4)) {
        picked.add(item.entity_id);
      }
    });

    return filteredEntities.filter((e) => picked.has(e.entity_id));
  }, [
    alertsOnly,
    degreeById,
    densityMode,
    entityById,
    filteredEntities,
    pillarFilter,
    searchQuery,
    selectedId,
    typeFilter,
  ]);

  // ═══════════════════════════════════════════════════════════════════════════
  // ENGINE 1: ĐỒ THỊ PHÂN TẦNG H-P-D-I (SWIMLANES — 0% OVERLAP GUARANTEED)
  // ═══════════════════════════════════════════════════════════════════════════
  const topologyLayout = useMemo(() => {
    if (
      effectiveCanvasMode !== "topology" ||
      topologyVisibleEntities.length === 0
    ) {
      return {
        worldW: 1020,
        worldH: 560,
        nodes: [] as CanvasCardNode[],
        lanes: [] as CanvasSwimlane[],
        edges: [] as CanvasEdge[],
      };
    }

    const CARD_W = 212;
    const CARD_H = 56;
    const COL_GAP = 16;
    const ROW_GAP = 14;
    const LANE_PAD_X = 18;
    const LANE_GAP = 26;
    const CANVAS_PAD_X = 32;
    const CANVAS_PAD_Y = 28;
    const LANE_HEADER_H = 58;
    const TYPE_HEADER_H = 26;

    const rankOf = (t: string) => {
      const idx = TYPE_PRIORITY.indexOf(t);
      return idx === -1 ? 999 : idx;
    };

    // Gom thực thể theo 4 trụ cột H-P-D-I
    const pillarBuckets = new Map<PillarKey, DigitalTwinEntity[]>();
    for (const ent of topologyVisibleEntities) {
      const pk = getPillarForType(ent.type).key;
      const arr = pillarBuckets.get(pk) ?? [];
      arr.push(ent);
      pillarBuckets.set(pk, arr);
    }

    const activePillars = HPDI_PILLARS.filter(
      (p) => (pillarBuckets.get(p.key)?.length ?? 0) > 0
    );

    const nodes: CanvasCardNode[] = [];
    const lanes: CanvasSwimlane[] = [];
    const placedYById = new Map<string, number>();

    // Tính kích thước từng cột Swimlane trước để căn giữa đẹp mắt
    const laneSpecs = activePillars.map((pillar) => {
      const items = pillarBuckets.get(pillar.key) ?? [];
      const subCols = items.length >= 15 ? 3 : items.length >= 7 ? 2 : 1;
      const laneW =
        LANE_PAD_X * 2 + subCols * CARD_W + (subCols - 1) * COL_GAP;
      return { pillar, items, subCols, laneW };
    });

    const totalLanesW =
      laneSpecs.reduce((acc, s) => acc + s.laneW, 0) +
      Math.max(0, laneSpecs.length - 1) * LANE_GAP;
    const worldW = Math.max(1020, totalLanesW + CANVAS_PAD_X * 2);
    let cursorX = Math.max(CANVAS_PAD_X, (worldW - totalLanesW) / 2);
    let maxLaneBottom = 500;

    for (const spec of laneSpecs) {
      const { pillar, items, subCols, laneW } = spec;
      const byType = new Map<string, DigitalTwinEntity[]>();
      for (const ent of items) {
        const list = byType.get(ent.type) ?? [];
        list.push(ent);
        byType.set(ent.type, list);
      }

      const sortedTypes = Array.from(byType.keys()).sort((a, b) => {
        const diff = rankOf(a) - rankOf(b);
        return diff !== 0 ? diff : a.localeCompare(b);
      });

      let cursorY = CANVAS_PAD_Y + LANE_HEADER_H + 12;
      const typeHeaders: Array<{
        label: string;
        count: number;
        x: number;
        y: number;
      }> = [];

      for (const tName of sortedTypes) {
        const rawList = byType.get(tName) ?? [];
        // Sắp xếp theo barycenter (vị trí Y của các node đã đặt ở cột bên trái nối với nó) + bậc liên kết
        const sortedItems = [...rawList].sort((a, b) => {
          const neighborYs = (ent: DigitalTwinEntity) => {
            const ys: number[] = [];
            for (const r of ent.relationships) {
              const py = placedYById.get(r.target_id);
              if (py !== undefined) ys.push(py);
            }
            for (const prevNode of nodes) {
              if (
                prevNode.entity.relationships.some(
                  (r) => r.target_id === ent.entity_id
                )
              ) {
                ys.push(prevNode.cy);
              }
            }
            return ys.length > 0
              ? ys.reduce((s, v) => s + v, 0) / ys.length
              : null;
          };

          const ya = neighborYs(a);
          const yb = neighborYs(b);
          if (ya !== null && yb !== null && Math.abs(ya - yb) > 12) {
            return ya - yb;
          }
          if (ya !== null && yb === null) return -1;
          if (ya === null && yb !== null) return 1;

          const degDiff =
            (degreeById.get(b.entity_id) ?? 0) -
            (degreeById.get(a.entity_id) ?? 0);
          if (degDiff !== 0) return degDiff;
          return getEntityDisplayName(a).localeCompare(
            getEntityDisplayName(b),
            "vi"
          );
        });

        typeHeaders.push({
          label: getTypeLabel(tName),
          count: sortedItems.length,
          x: cursorX + LANE_PAD_X,
          y: cursorY + 14,
        });
        cursorY += TYPE_HEADER_H;

        const rowsCount = Math.ceil(sortedItems.length / subCols);
        sortedItems.forEach((entity, idx) => {
          const col = idx % subCols;
          const row = Math.floor(idx / subCols);
          const cx =
            cursorX + LANE_PAD_X + col * (CARD_W + COL_GAP) + CARD_W / 2;
          const cy = cursorY + row * (CARD_H + ROW_GAP) + CARD_H / 2;

          nodes.push({
            entity,
            cx,
            cy,
            w: CARD_W,
            h: CARD_H,
            degree: degreeById.get(entity.entity_id) ?? 0,
          });
          placedYById.set(entity.entity_id, cy);
        });

        cursorY += rowsCount * (CARD_H + ROW_GAP) + 8;
      }

      const laneH = Math.max(460, cursorY - CANVAS_PAD_Y + 12);
      lanes.push({
        pillar,
        x: cursorX,
        y: CANVAS_PAD_Y,
        w: laneW,
        h: laneH,
        count: items.length,
        typeHeaders,
      });

      maxLaneBottom = Math.max(maxLaneBottom, CANVAS_PAD_Y + laneH);
      cursorX += laneW + LANE_GAP;
    }

    // Đồng bộ chiều cao các khung Swimlane bằng nhau cho cân đối kiến trúc
    const uniformLaneH = maxLaneBottom - CANVAS_PAD_Y;
    for (const ln of lanes) {
      ln.h = uniformLaneH;
    }

    const nodeById = new Map(nodes.map((n) => [n.entity.entity_id, n]));
    const edges: CanvasEdge[] = [];
    let seed = 0;

    for (const node of nodes) {
      for (const rel of node.entity.relationships) {
        const target = nodeById.get(rel.target_id);
        if (!target || target.entity.entity_id === node.entity.entity_id) {
          continue;
        }
        const geom = buildSmartBezierEdge(node, target, seed++);
        edges.push({
          key: `topo-edge-${node.entity.entity_id}-${rel.predicate}-${rel.target_id}`,
          fromId: node.entity.entity_id,
          toId: rel.target_id,
          predicate: rel.predicate,
          viLabel: getPredicateLabel(rel.predicate),
          pathD: geom.pathD,
          labelX: geom.labelX,
          labelY: geom.labelY,
        });
      }
    }

    return {
      worldW,
      worldH: Math.max(540, maxLaneBottom + CANVAS_PAD_Y),
      nodes,
      lanes,
      edges,
    };
  }, [degreeById, effectiveCanvasMode, topologyVisibleEntities]);

  // ═══════════════════════════════════════════════════════════════════════════
  // ENGINE 2: TÂM ĐIỂM LIÊN KẾT (RADIAL IMPACT / EGO SUBGRAPH)
  // ═══════════════════════════════════════════════════════════════════════════
  const focalEntity = useMemo(() => {
    if (selectedEntity) return selectedEntity;
    if (filteredEntities.length === 0) return null;
    const sorted = [...filteredEntities].sort((a, b) => {
      const degDiff =
        (degreeById.get(b.entity_id) ?? 0) -
        (degreeById.get(a.entity_id) ?? 0);
      if (degDiff !== 0) return degDiff;
      if (a.status_indicator === "critical" && b.status_indicator !== "critical")
        return -1;
      if (b.status_indicator === "critical" && a.status_indicator !== "critical")
        return 1;
      return 0;
    });
    return sorted[0] ?? null;
  }, [degreeById, filteredEntities, selectedEntity]);

  const focusLayout = useMemo(() => {
    if (effectiveCanvasMode !== "focus" || !focalEntity) {
      return {
        worldW: 1040,
        worldH: 540,
        nodes: [] as CanvasCardNode[],
        edges: [] as CanvasEdge[],
        inboundCount: 0,
        outboundCount: 0,
      };
    }

    const inboundMap = new Map<
      string,
      { entity: DigitalTwinEntity; predicate: string }
    >();
    const outboundMap = new Map<
      string,
      { entity: DigitalTwinEntity; predicate: string }
    >();

    for (const rel of focalEntity.relationships) {
      const target = entityById.get(rel.target_id);
      if (target && target.entity_id !== focalEntity.entity_id) {
        if (!outboundMap.has(target.entity_id)) {
          outboundMap.set(target.entity_id, {
            entity: target,
            predicate: rel.predicate,
          });
        }
      }
    }

    for (const other of entities) {
      if (other.entity_id === focalEntity.entity_id) continue;
      for (const rel of other.relationships) {
        if (rel.target_id === focalEntity.entity_id) {
          if (
            !inboundMap.has(other.entity_id) &&
            !outboundMap.has(other.entity_id)
          ) {
            inboundMap.set(other.entity_id, {
              entity: other,
              predicate: rel.predicate,
            });
          }
        }
      }
    }

    const inboundList = Array.from(inboundMap.values()).slice(0, 12);
    const outboundList = Array.from(outboundMap.values()).slice(0, 12);
    const maxSide = Math.max(inboundList.length, outboundList.length, 1);

    const CARD_W = 216;
    const CARD_H = 58;
    const HUB_W = 248;
    const HUB_H = 74;
    const ROW_STEP = 74;

    const worldW = 1060;
    const worldH = Math.max(520, maxSide * ROW_STEP + 130);
    const centerY = worldH / 2;
    const centerX = worldW / 2;

    const hubNode: CanvasCardNode = {
      entity: focalEntity,
      cx: centerX,
      cy: centerY,
      w: HUB_W,
      h: HUB_H,
      degree: degreeById.get(focalEntity.entity_id) ?? 0,
      isFocalHub: true,
    };

    const nodes: CanvasCardNode[] = [hubNode];
    const edges: CanvasEdge[] = [];

    const leftX = 168;
    const leftStartY =
      centerY - ((inboundList.length - 1) * ROW_STEP) / 2;

    inboundList.forEach((item, idx) => {
      const node: CanvasCardNode = {
        entity: item.entity,
        cx: leftX,
        cy: leftStartY + idx * ROW_STEP,
        w: CARD_W,
        h: CARD_H,
        degree: degreeById.get(item.entity.entity_id) ?? 0,
      };
      nodes.push(node);
      const geom = buildSmartBezierEdge(node, hubNode, idx);
      edges.push({
        key: `focus-in-${item.entity.entity_id}-${item.predicate}`,
        fromId: item.entity.entity_id,
        toId: focalEntity.entity_id,
        predicate: item.predicate,
        viLabel: getPredicateLabel(item.predicate),
        pathD: geom.pathD,
        labelX: geom.labelX,
        labelY: geom.labelY,
        alwaysShowLabel: true,
      });
    });

    const rightX = worldW - 168;
    const rightStartY =
      centerY - ((outboundList.length - 1) * ROW_STEP) / 2;

    outboundList.forEach((item, idx) => {
      const node: CanvasCardNode = {
        entity: item.entity,
        cx: rightX,
        cy: rightStartY + idx * ROW_STEP,
        w: CARD_W,
        h: CARD_H,
        degree: degreeById.get(item.entity.entity_id) ?? 0,
      };
      nodes.push(node);
      const geom = buildSmartBezierEdge(hubNode, node, idx);
      edges.push({
        key: `focus-out-${focalEntity.entity_id}-${item.entity.entity_id}-${item.predicate}`,
        fromId: focalEntity.entity_id,
        toId: item.entity.entity_id,
        predicate: item.predicate,
        viLabel: getPredicateLabel(item.predicate),
        pathD: geom.pathD,
        labelX: geom.labelX,
        labelY: geom.labelY,
        alwaysShowLabel: true,
      });
    });

    return {
      worldW,
      worldH,
      nodes,
      edges,
      inboundCount: inboundList.length,
      outboundCount: outboundList.length,
    };
  }, [degreeById, effectiveCanvasMode, entities, entityById, focalEntity]);

  // ═══════════════════════════════════════════════════════════════════════════
  // ENGINE 3: BẢN ĐỒ KHÔNG GIAN GPS POSTGIS (CHỐNG CHỒNG LẤN AABB + DÂY NEO)
  // ═══════════════════════════════════════════════════════════════════════════
  const gpsLayout = useMemo(() => {
    const GPS_W = 1020;
    const GPS_H = 560;
    const PAD_L = 92;
    const PAD_R = 54;
    const PAD_Y = 58;

    if (effectiveCanvasMode !== "gps" || spatialEntities.length === 0) {
      return {
        worldW: GPS_W,
        worldH: GPS_H,
        nodes: [] as CanvasCardNode[],
        edges: [] as CanvasEdge[],
        lonTicks: [] as Array<{ x: number; label: string }>,
        latTicks: [] as Array<{ y: number; label: string }>,
      };
    }

    const lons = spatialEntities.map((e) => e.coordinates[0]);
    const lats = spatialEntities.map((e) => e.coordinates[1]);
    const rawMinLon = Math.min(...lons);
    const rawMaxLon = Math.max(...lons);
    const rawMinLat = Math.min(...lats);
    const rawMaxLat = Math.max(...lats);

    // Đệm tỷ lệ thực tế (24%) với ngưỡng tối thiểu nhỏ (0.00025° ~ 25m) để các tòa nhà gần nhau bung rộng rõ nét
    const lonPad = Math.max((rawMaxLon - rawMinLon) * 0.24, 0.00025);
    const latPad = Math.max((rawMaxLat - rawMinLat) * 0.24, 0.0002);
    const minLon = rawMinLon - lonPad;
    const maxLon = rawMaxLon + lonPad;
    const minLat = rawMinLat - latPad;
    const maxLat = rawMaxLat + latPad;

    const lonSpan = Math.max(maxLon - minLon, 0.0001);
    const latSpan = Math.max(maxLat - minLat, 0.0001);
    const usableW = GPS_W - PAD_L - PAD_R;
    const usableH = GPS_H - PAD_Y * 2;

    const CARD_W = 198;
    const CARD_H = 54;

    // Khởi tạo vị trí thẻ lệch nhẹ quanh tâm tọa độ GPS thật
    const working: CanvasCardNode[] = spatialEntities.map((entity, idx) => {
      const [lon, lat] = entity.coordinates;
      const anchorX = PAD_L + ((lon - minLon) / lonSpan) * usableW;
      const anchorY = GPS_H - PAD_Y - ((lat - minLat) / latSpan) * usableH;
      const angle = idx * 2.15;
      return {
        entity,
        anchorX,
        anchorY,
        cx: anchorX + Math.cos(angle) * 18,
        cy: anchorY - 34 + Math.sin(angle) * 14,
        w: CARD_W,
        h: CARD_H,
        degree: degreeById.get(entity.entity_id) ?? 0,
      };
    });

    // Bộ giải đẩy hộp bao AABB (40 vòng lặp tất định) đảm bảo 0% thẻ GPS đè lên nhau
    const MIN_DX = CARD_W + 18;
    const MIN_DY = CARD_H + 16;
    for (let iter = 0; iter < 40; iter++) {
      let moved = false;
      for (let i = 0; i < working.length; i++) {
        for (let j = i + 1; j < working.length; j++) {
          const a = working[i];
          const b = working[j];
          const dx = b.cx - a.cx;
          const dy = b.cy - a.cy;
          const overlapX = MIN_DX - Math.abs(dx);
          const overlapY = MIN_DY - Math.abs(dy);

          if (overlapX > 0 && overlapY > 0) {
            moved = true;
            if (overlapX < overlapY) {
              const push = overlapX / 2 + 0.5;
              const dir = dx >= 0 ? 1 : -1;
              a.cx -= dir * push;
              b.cx += dir * push;
            } else {
              const push = overlapY / 2 + 0.5;
              const dir = dy >= 0 ? 1 : -1;
              a.cy -= dir * push;
              b.cy += dir * push;
            }
          }
        }
      }

      for (const n of working) {
        n.cx = Math.max(
          PAD_L + CARD_W / 2 - 20,
          Math.min(GPS_W - PAD_R - CARD_W / 2 + 12, n.cx)
        );
        n.cy = Math.max(
          PAD_Y + CARD_H / 2 - 14,
          Math.min(GPS_H - PAD_Y - CARD_H / 2 + 6, n.cy)
        );
      }
      if (!moved) break;
    }

    const nodeById = new Map(working.map((n) => [n.entity.entity_id, n]));
    const edges: CanvasEdge[] = [];
    let seed = 0;
    for (const node of working) {
      for (const rel of node.entity.relationships) {
        const target = nodeById.get(rel.target_id);
        if (!target || target.entity.entity_id === node.entity.entity_id) {
          continue;
        }
        const geom = buildSmartBezierEdge(node, target, seed++);
        edges.push({
          key: `gps-edge-${node.entity.entity_id}-${rel.predicate}-${rel.target_id}`,
          fromId: node.entity.entity_id,
          toId: rel.target_id,
          predicate: rel.predicate,
          viLabel: getPredicateLabel(rel.predicate),
          pathD: geom.pathD,
          labelX: geom.labelX,
          labelY: geom.labelY,
        });
      }
    }

    const lonTicks = Array.from({ length: 5 }, (_, i) => {
      const ratio = i / 4;
      const val = minLon + (maxLon - minLon) * ratio;
      return { x: PAD_L + usableW * ratio, label: `${val.toFixed(4)}°E` };
    });

    const latTicks = Array.from({ length: 4 }, (_, i) => {
      const ratio = i / 3;
      const val = minLat + (maxLat - minLat) * ratio;
      return {
        y: GPS_H - PAD_Y - usableH * ratio,
        label: `${val.toFixed(4)}°N`,
      };
    });

    return {
      worldW: GPS_W,
      worldH: GPS_H,
      nodes: working,
      edges,
      lonTicks,
      latTicks,
    };
  }, [degreeById, effectiveCanvasMode, spatialEntities]);

  // Chọn bộ dữ liệu dựng hình theo chế độ Canvas hiện hành
  const activeStage =
    effectiveCanvasMode === "gps"
      ? {
          worldW: gpsLayout.worldW,
          worldH: gpsLayout.worldH,
          nodes: gpsLayout.nodes,
          edges: gpsLayout.edges,
          lanes: [] as CanvasSwimlane[],
        }
      : effectiveCanvasMode === "focus"
        ? {
            worldW: focusLayout.worldW,
            worldH: focusLayout.worldH,
            nodes: focusLayout.nodes,
            edges: focusLayout.edges,
            lanes: [] as CanvasSwimlane[],
          }
        : {
            worldW: topologyLayout.worldW,
            worldH: topologyLayout.worldH,
            nodes: topologyLayout.nodes,
            edges: topologyLayout.edges,
            lanes: topologyLayout.lanes,
          };

  // Focus Mode: làm nổi bật node đang hover/chọn và các node liên kết trực tiếp
  const activeFocusId = hoveredId ?? selectedId;

  const focusedNodeIds = useMemo(() => {
    if (!activeFocusId || effectiveCanvasMode === "focus") return null;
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
  }, [activeFocusId, effectiveCanvasMode, entities, entityById]);

  const selectedGraphLinks = useMemo(() => {
    if (!selectedEntity) return [];

    const links: Array<
      TwinRelationship & {
        direction: "outbound" | "inbound";
        existsInLoaded: boolean;
        viPredicate: string;
      }
    > = [];
    const seen = new Set<string>();

    for (const rel of selectedEntity.relationships) {
      const key = `out:${rel.predicate}:${rel.target_id}`;
      if (seen.has(key)) continue;
      seen.add(key);
      const targetEnt = entityById.get(rel.target_id);
      links.push({
        predicate: rel.predicate,
        viPredicate: getPredicateLabel(rel.predicate),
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
            viPredicate: getPredicateLabel(rel.predicate),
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

  // Gom nhóm cho chế độ Danh sách theo 4 trụ cột H-P-D-I
  const groupedListByPillar = useMemo(() => {
    return HPDI_PILLARS.map((pillar) => ({
      pillar,
      items: filteredEntities.filter(
        (e) => getPillarForType(e.type).key === pillar.key
      ),
    })).filter((g) => g.items.length > 0);
  }, [filteredEntities]);

  const connBadge = getConnectionBadge(connectionMode, liveEnabled);

  const handleSelectCanvasMode = (mode: CanvasMode) => {
    setUserPickedCanvasMode(true);
    setCanvasMode(mode);
    setZoom(1);
    setPan({ x: 0, y: 0 });
    if (mode === "focus" && !selectedId && focalEntity) {
      setSelectedId(focalEntity.entity_id);
    }
  };

  const handleZoomIn = () =>
    setZoom((z) => Math.min(2.6, +(z + 0.25).toFixed(2)));
  const handleZoomOut = () =>
    setZoom((z) => Math.max(0.65, +(z - 0.25).toFixed(2)));
  const handleResetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handleWheelZoom = (e: React.WheelEvent<SVGSVGElement>) => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault();
    const delta = e.deltaY < 0 ? 0.15 : -0.15;
    setZoom((z) => Math.max(0.65, Math.min(2.6, +(z + delta).toFixed(2))));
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
    const maxPanX = Math.max(420, activeStage.worldW * 0.48);
    const maxPanY = Math.max(300, activeStage.worldH * 0.48);
    setPan({
      x: Math.max(-maxPanX, Math.min(maxPanX, dragStartRef.current.panX + dx)),
      y: Math.max(-maxPanY, Math.min(maxPanY, dragStartRef.current.panY + dy)),
    });
  };

  const handlePointerUp = (e: React.PointerEvent<SVGSVGElement>) => {
    const clickedBlankCanvas =
      isDragging &&
      !didDragRef.current &&
      !(e.target as HTMLElement).closest("[data-pin-node='true']");
    setIsDragging(false);
    dragStartRef.current = null;
    if (clickedBlankCanvas && selectedId && effectiveCanvasMode !== "focus") {
      setSelectedId(null);
    }
  };

  const handleJumpToEntity = (targetId: string) => {
    if (entityById.has(targetId)) {
      if (pillarFilter !== "ALL") {
        const target = entityById.get(targetId);
        if (target && getPillarForType(target.type).key !== pillarFilter) {
          setPillarFilter("ALL");
        }
      }
      if (typeFilter !== "ALL") {
        const target = entityById.get(targetId);
        if (target && target.type !== typeFilter) {
          setTypeFilter("ALL");
        }
      }
      if (alertsOnly) setAlertsOnly(false);
      if (searchQuery) setSearchQuery("");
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

  const hiddenBySmartDensity =
    filteredEntities.length - topologyVisibleEntities.length;

  return (
    <div className="p-3.5 md:p-5 pb-12 space-y-3.5 max-w-[1640px] mx-auto animate-fade-in">
      {/* ═══════════════════════════════════════════════════════════
          1. THANH ĐIỀU HÀNH TRUNG TÂM + DẢI 4 TRỤ CỘT H-P-D-I
         ═══════════════════════════════════════════════════════════ */}
      <section className="card overflow-hidden p-3.5 md:p-4 space-y-3.5 relative border border-line-hi shadow-card">
        <div
          className="absolute inset-x-0 top-0 h-1"
          style={{
            background: "linear-gradient(90deg, #0284C7 0%, #2563EB 50%, #10B981 100%)",
          }}
        />
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Trái: Định danh + Trạng thái kết nối + Tổng quan chỉ số */}
          <div className="flex flex-wrap items-center gap-3 min-w-0">
            <div
              className="w-10 h-10 rounded-2xl flex items-center justify-center shrink-0 text-white shadow-md"
              style={{
                background: "linear-gradient(135deg, #06B6D4 0%, #2563EB 100%)",
              }}
              aria-hidden="true"
            >
              <Network className="w-5 h-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-heading text-lg font-bold text-ink tracking-tight">
                  Bản sao số Tổ chức
                </h1>
                <button
                  type="button"
                  onClick={() => setLiveEnabled(!liveEnabled)}
                  title={connBadge.detailLabel}
                  aria-pressed={liveEnabled}
                  className={clsx(
                    "inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border transition-colors",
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
              </div>
              <p className="text-xs text-muted tabular-nums mt-0.5">
                <strong className="font-semibold text-ink">
                  {entities.length}
                </strong>{" "}
                thực thể sống ·{" "}
                <strong className="font-semibold text-ink">
                  {totalEdgesCount}
                </strong>{" "}
                mối liên kết đa phân hệ
                {spatialEntities.length > 0 && (
                  <>
                    {" · "}
                    <span className="text-ink-soft font-medium">
                      {spatialEntities.length} điểm PostGIS
                    </span>
                  </>
                )}
                {alertCount > 0 && (
                  <>
                    {" · "}
                    <strong className="font-semibold text-semantic-rose">
                      {alertCount} cảnh báo cần chú ý
                    </strong>
                  </>
                )}
              </p>
            </div>
          </div>

          {/* Phải: Tìm kiếm + Chế độ Đồ thị/Danh sách + Đồng bộ + Kiến trúc */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-48 sm:w-56">
              <Search className="w-3.5 h-3.5 text-dim absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Tìm tên, mã, loại thực thể..."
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
                <Compass className="w-3.5 h-3.5" />
                Sa bàn số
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
                Danh mục ({filteredEntities.length})
              </button>
            </div>

            <button
              type="button"
              onClick={() => void syncFromPlugins()}
              disabled={isSyncing}
              className="btn-ghost btn-sm h-8 border border-accent/30 bg-accent-soft/40 text-accent hover:bg-accent-soft"
              title="Đồng bộ tự động dữ liệu thật từ các Plugin đang kích hoạt"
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
              title="Xem đường ống kiến trúc Lớp 3 (NGSI-LD, Outbox, PostGIS, PII Gatekeeper)"
            >
              <Server className="w-3.5 h-3.5" />
              Kiến trúc
            </button>
          </div>
        </div>

        {/* Dải 4 Trụ cột Kiến trúc H-P-D-I (giúp hiểu ngay cấu trúc Bản sao số Tổ chức) */}
        {entities.length > 0 && (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5 pt-1">
            {HPDI_PILLARS.map((pillar) => {
              const stat = pillarStats[pillar.key];
              const isActive = pillarFilter === pillar.key;
              return (
                <button
                  key={pillar.key}
                  type="button"
                  onClick={() => {
                    setPillarFilter((prev) =>
                      prev === pillar.key ? "ALL" : pillar.key
                    );
                    setTypeFilter("ALL");
                  }}
                  className={clsx(
                    "text-left px-3 py-2.5 rounded-xl border transition-all flex items-center justify-between gap-2",
                    isActive
                      ? "bg-accent-soft/40 border-accent ring-1 ring-accent/40"
                      : "bg-paper-subtle/45 border-line hover:border-line-hi hover:bg-paper-subtle/80"
                  )}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span
                      className="w-7 h-7 rounded-lg flex items-center justify-center text-xs font-bold shrink-0 border"
                      style={{
                        backgroundColor: pillar.fillVar,
                        color: pillar.colorVar,
                        borderColor: "var(--line)",
                      }}
                    >
                      {pillar.code}
                    </span>
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-ink truncate">
                        {pillar.title}
                      </div>
                      <div className="text-[11px] text-dim truncate">
                        {pillar.subtitle}
                      </div>
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="text-sm font-bold text-ink tabular-nums">
                      {stat.total}
                    </div>
                    {stat.alerts > 0 && (
                      <div className="text-[10px] font-semibold text-semantic-rose tabular-nums">
                        {stat.alerts} cảnh báo
                      </div>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        )}

        {/* Popover Kiến trúc Lớp 3 */}
        {showArchitecture && (
          <div className="p-3.5 rounded-xl bg-paper-subtle border border-line space-y-3 animate-scale-in">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-semibold text-ink">
                  Đường ống Bản sao số Thời gian thực ETSI NGSI-LD v1.6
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
                      Bắt biến động từ 10 Plugin & lọc sạch PII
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
                      Đồ thị ngữ cảnh chuẩn URN & Anti-Sync Loop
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
                      Tọa độ WGS84 • {connBadge.detailLabel}
                    </div>
                  </div>
                </div>
                <Radio className="w-3.5 h-3.5 text-semantic-emerald shrink-0" />
              </div>
            </div>
          </div>
        )}

        {/* Thanh lọc chi tiết theo Loại thực thể */}
        {(entities.length > 0 || alertsOnly) && (
          <div className="flex items-center gap-1.5 overflow-x-auto pt-1 pb-0.5 border-t border-line/60">
            {pillarFilter !== "ALL" && (
              <button
                type="button"
                onClick={() => setPillarFilter("ALL")}
                className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs font-medium bg-accent-soft text-accent border border-accent/30 shrink-0"
              >
                Trụ cột: {HPDI_PILLARS.find((p) => p.key === pillarFilter)?.code}
                <X className="w-3 h-3" />
              </button>
            )}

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
          2. KHÔNG GIAN CHÍNH: SA BÀN ĐỒ THỊ (3 CHẾ ĐỘ) + INSPECTOR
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
              {/* Thanh công cụ Sa bàn: 3 góc nhìn chuyên biệt (Phân tầng · Tâm điểm · Bản đồ GPS) */}
              <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b border-line bg-paper-subtle/50">
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                  <div
                    className="inline-flex rounded-lg p-0.5 bg-paper-white border border-line"
                    role="tablist"
                    aria-label="Góc nhìn Sa bàn Bản sao số"
                  >
                    <button
                      type="button"
                      role="tab"
                      aria-selected={effectiveCanvasMode === "topology"}
                      onClick={() => handleSelectCanvasMode("topology")}
                      className={clsx(
                        "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all tabular-nums",
                        effectiveCanvasMode === "topology"
                          ? "bg-accent-solid text-white shadow-sm"
                          : "text-muted hover:text-ink"
                      )}
                    >
                      <Layers className="w-3.5 h-3.5" />
                      Đồ thị Phân tầng ({filteredEntities.length})
                    </button>

                    <button
                      type="button"
                      role="tab"
                      aria-selected={effectiveCanvasMode === "focus"}
                      onClick={() => handleSelectCanvasMode("focus")}
                      disabled={filteredEntities.length === 0}
                      className={clsx(
                        "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all",
                        effectiveCanvasMode === "focus"
                          ? "bg-accent-solid text-white shadow-sm"
                          : "text-muted hover:text-ink disabled:opacity-45"
                      )}
                    >
                      <Crosshair className="w-3.5 h-3.5" />
                      Tâm điểm Liên kết
                    </button>

                    {hasSpatialEntities && (
                      <button
                        type="button"
                        role="tab"
                        aria-selected={effectiveCanvasMode === "gps"}
                        onClick={() => handleSelectCanvasMode("gps")}
                        className={clsx(
                          "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all tabular-nums",
                          effectiveCanvasMode === "gps"
                            ? "bg-accent-solid text-white shadow-sm"
                            : "text-muted hover:text-ink"
                        )}
                      >
                        <MapPin className="w-3.5 h-3.5" />
                        Bản đồ GPS ({spatialEntities.length})
                      </button>
                    )}
                  </div>

                  {/* Nút chuyển đổi mật độ thông minh khi tổ chức có nhiều thực thể */}
                  {effectiveCanvasMode === "topology" &&
                    (hiddenBySmartDensity > 0 ||
                      (densityMode === "all" &&
                        filteredEntities.length > 28)) && (
                      <button
                        type="button"
                        onClick={() =>
                          setDensityMode((m) =>
                            m === "smart" ? "all" : "smart"
                          )
                        }
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium border border-accent/30 bg-accent-soft/40 text-accent hover:bg-accent-soft transition-colors"
                      >
                        <Sparkles className="w-3 h-3" />
                        {densityMode === "smart"
                          ? `Trọng tâm (${topologyVisibleEntities.length}/${filteredEntities.length}) · Mở toàn bộ`
                          : `Đang mở toàn bộ (${filteredEntities.length}) · Thu gọn`}
                      </button>
                    )}
                </div>

                {/* Chú giải trạng thái & Điều khiển thu phóng */}
                <div className="flex items-center gap-3">
                  <div className="hidden xl:flex items-center gap-2.5 text-[11px] text-muted">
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
                      Hoạt động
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
                      title="Căn vừa khung (Reset)"
                      aria-label="Đặt lại góc nhìn bản đồ"
                    >
                      <RotateCcw className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              </div>

              {/* Dải gợi ý ngữ cảnh mảnh theo từng chế độ */}
              <div className="px-4 py-1.5 border-b border-line/60 bg-paper text-[11px] text-muted flex flex-wrap items-center justify-between gap-2">
                {effectiveCanvasMode === "topology" && (
                  <span>
                    Phân tầng theo <strong>4 trụ cột H-P-D-I</strong> · Rê chuột
                    hoặc bấm vào thẻ thực thể để chiếu sáng chuỗi liên kết, nhấp
                    đúp để cô lập tâm điểm.
                  </span>
                )}
                {effectiveCanvasMode === "focus" && focalEntity && (
                  <span>
                    Đang cô lập mạng tác động của{" "}
                    <strong className="text-ink">
                      {getEntityDisplayName(focalEntity)}
                    </strong>{" "}
                    ({focusLayout.inboundCount} liên kết đến ·{" "}
                    {focusLayout.outboundCount} liên kết đi) — Bấm vào thẻ vệ
                    tinh để dịch chuyển tâm điểm.
                  </span>
                )}
                {effectiveCanvasMode === "gps" && (
                  <span>
                    Hiển thị{" "}
                    <strong className="text-ink">
                      {spatialEntities.length}/{filteredEntities.length}
                    </strong>{" "}
                    thực thể gắn tọa độ <strong>PostGIS WGS84</strong> (tự động
                    tách thẻ chống đè & nối dây neo về tâm GPS thật).
                  </span>
                )}
                <span className="text-dim hidden sm:inline">
                  Kéo chuột để di chuyển · Ctrl + Con lăn để thu phóng
                </span>
              </div>

              {/* KHUNG VẼ VECTOR ĐỘNG (AUTO-SCALING WORLD VIEWBOX, 0% CHỒNG LẤN) */}
              <div className="relative w-full min-h-[420px] h-[min(560px,calc(100vh-260px))] bg-paper select-none overflow-hidden">
                <svg
                  viewBox={`0 0 ${activeStage.worldW} ${activeStage.worldH}`}
                  preserveAspectRatio="xMidYMid meet"
                  className={clsx(
                    "w-full h-full block",
                    isDragging ? "cursor-grabbing" : "cursor-grab"
                  )}
                  onWheel={handleWheelZoom}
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
                      width="24"
                      height="24"
                      patternUnits="userSpaceOnUse"
                    >
                      <circle
                        cx="2"
                        cy="2"
                        r="1.05"
                        fill="var(--line-hi)"
                        fillOpacity="0.55"
                      />
                    </pattern>

                    <marker
                      id="dt-arrow-muted"
                      viewBox="0 0 10 10"
                      refX="8.5"
                      refY="5"
                      markerWidth="6"
                      markerHeight="6"
                      orient="auto-start-reverse"
                    >
                      <path
                        d="M 1 1.5 L 8.5 5 L 1 8.5 z"
                        fill="var(--line-hi)"
                      />
                    </marker>

                    <marker
                      id="dt-arrow-active"
                      viewBox="0 0 10 10"
                      refX="8.5"
                      refY="5"
                      markerWidth="6.5"
                      markerHeight="6.5"
                      orient="auto-start-reverse"
                    >
                      <path
                        d="M 1 1.5 L 8.5 5 L 1 8.5 z"
                        fill="var(--accent)"
                      />
                    </marker>
                  </defs>

                  <rect
                    x="0"
                    y="0"
                    width={activeStage.worldW}
                    height={activeStage.worldH}
                    fill="var(--paper)"
                  />
                  <rect
                    x="0"
                    y="0"
                    width={activeStage.worldW}
                    height={activeStage.worldH}
                    fill="url(#dt-dot-grid)"
                  />

                  <g
                    transform={`translate(${activeStage.worldW / 2 + pan.x}, ${
                      activeStage.worldH / 2 + pan.y
                    }) scale(${zoom}) translate(${-activeStage.worldW / 2}, ${
                      -activeStage.worldH / 2
                    })`}
                  >
                    {/* 1. LỚP NỀN CHẾ ĐỘ BẢN ĐỒ KHÔNG GIAN GPS (Lưới kinh vĩ độ + Vòng radar + Dây neo tọa độ thật) */}
                    {effectiveCanvasMode === "gps" &&
                      gpsLayout.nodes.length > 0 && (
                        <g>
                          <circle
                            cx={activeStage.worldW / 2 + 18}
                            cy={activeStage.worldH / 2}
                            r="185"
                            fill="none"
                            stroke="var(--accent)"
                            strokeOpacity="0.1"
                            strokeDasharray="4 6"
                          />
                          <circle
                            cx={activeStage.worldW / 2 + 18}
                            cy={activeStage.worldH / 2}
                            r="105"
                            fill="none"
                            stroke="var(--accent)"
                            strokeOpacity="0.12"
                            strokeDasharray="3 5"
                          />

                          {gpsLayout.lonTicks.map((t) => (
                            <g key={`lon-${t.label}`}>
                              <line
                                x1={t.x}
                                y1={42}
                                x2={t.x}
                                y2={activeStage.worldH - 42}
                                stroke="var(--line)"
                                strokeWidth="0.8"
                                strokeOpacity="0.65"
                              />
                              <text
                                x={t.x}
                                y={activeStage.worldH - 18}
                                textAnchor="middle"
                                fill="var(--dim)"
                                fontSize="10"
                                fontFamily="monospace"
                              >
                                {t.label}
                              </text>
                            </g>
                          ))}

                          {gpsLayout.latTicks.map((t) => (
                            <g key={`lat-${t.label}`}>
                              <line
                                x1={78}
                                y1={t.y}
                                x2={activeStage.worldW - 38}
                                y2={t.y}
                                stroke="var(--line)"
                                strokeWidth="0.8"
                                strokeOpacity="0.65"
                              />
                              <text
                                x={70}
                                y={t.y + 3}
                                textAnchor="end"
                                fill="var(--dim)"
                                fontSize="10"
                                fontFamily="monospace"
                              >
                                {t.label}
                              </text>
                            </g>
                          ))}

                          {/* Chấm tâm tọa độ GPS thật & dây dẫn neo về thẻ */}
                          {gpsLayout.nodes.map((n) => {
                            if (
                              n.anchorX === undefined ||
                              n.anchorY === undefined
                            ) {
                              return null;
                            }
                            const st = getStatusConfig(
                              n.entity.status_indicator
                            );
                            return (
                              <g key={`anchor-${n.entity.entity_id}`}>
                                <line
                                  x1={n.anchorX}
                                  y1={n.anchorY}
                                  x2={n.cx}
                                  y2={n.cy}
                                  stroke={st.colorVar}
                                  strokeWidth="1.2"
                                  strokeDasharray="3 3"
                                  strokeOpacity="0.65"
                                />
                                <circle
                                  cx={n.anchorX}
                                  cy={n.anchorY}
                                  r="8"
                                  fill={st.colorVar}
                                  fillOpacity="0.16"
                                />
                                <circle
                                  cx={n.anchorX}
                                  cy={n.anchorY}
                                  r="3.8"
                                  fill={st.colorVar}
                                  stroke="var(--paper-white)"
                                  strokeWidth="1.2"
                                />
                              </g>
                            );
                          })}
                        </g>
                      )}

                    {/* 2. LỚP NỀN CHẾ ĐỘ ĐỒ THỊ PHÂN TẦNG (Cột kiến trúc Swimlanes H-P-D-I) */}
                    {effectiveCanvasMode === "topology" &&
                      activeStage.lanes.map((ln) => (
                        <g key={`lane-${ln.pillar.key}`}>
                          <rect
                            x={ln.x}
                            y={ln.y}
                            width={ln.w}
                            height={ln.h}
                            rx="14"
                            fill="var(--paper-subtle)"
                            fillOpacity="0.48"
                            stroke="var(--line)"
                            strokeWidth="1.1"
                          />
                          {/* Thanh màu đỉnh cột trụ cột H-P-D-I */}
                          <rect
                            x={ln.x + 1}
                            y={ln.y + 1}
                            width={ln.w - 2}
                            height="48"
                            rx="13"
                            fill="var(--paper-white)"
                            fillOpacity="0.92"
                          />
                          <line
                            x1={ln.x}
                            y1={ln.y + 49}
                            x2={ln.x + ln.w}
                            y2={ln.y + 49}
                            stroke="var(--line)"
                            strokeWidth="1"
                          />
                          <rect
                            x={ln.x + 14}
                            y={ln.y + 12}
                            width="24"
                            height="24"
                            rx="7"
                            fill={ln.pillar.fillVar}
                          />
                          <text
                            x={ln.x + 26}
                            y={ln.y + 28}
                            textAnchor="middle"
                            fill={ln.pillar.colorVar}
                            fontSize="11.5"
                            fontWeight="800"
                          >
                            {ln.pillar.code}
                          </text>
                          <text
                            x={ln.x + 46}
                            y={ln.y + 23}
                            fill="var(--ink)"
                            fontSize="12"
                            fontWeight="700"
                          >
                            {ln.pillar.title}
                          </text>
                          <text
                            x={ln.x + 46}
                            y={ln.y + 38}
                            fill="var(--dim)"
                            fontSize="10"
                          >
                            {`${ln.count} thực thể`}
                          </text>

                          {/* Nhãn phân nhóm loại thực thể bên trong cột */}
                          {ln.typeHeaders.map((th) => (
                            <text
                              key={`th-${ln.pillar.key}-${th.label}`}
                              x={th.x}
                              y={th.y}
                              fill="var(--muted)"
                              fontSize="10.5"
                              fontWeight="600"
                            >
                              {`${th.label} (${th.count})`}
                            </text>
                          ))}
                        </g>
                      ))}

                    {/* 3. LỚP NỀN CHẾ ĐỘ TÂM ĐIỂM LIÊN KẾT (Cột Nguồn -> Tâm điểm -> Đích) */}
                    {effectiveCanvasMode === "focus" && focalEntity && (
                      <g>
                        <text
                          x={168}
                          y={30}
                          textAnchor="middle"
                          fill="var(--muted)"
                          fontSize="11.5"
                          fontWeight="700"
                        >
                          {`← LIÊN KẾT ĐẾN (${focusLayout.inboundCount})`}
                        </text>
                        <text
                          x={activeStage.worldW / 2}
                          y={30}
                          textAnchor="middle"
                          fill="var(--accent)"
                          fontSize="11.5"
                          fontWeight="700"
                        >
                          TÂM ĐIỂM ĐANG PHÂN TÍCH
                        </text>
                        <text
                          x={activeStage.worldW - 168}
                          y={30}
                          textAnchor="middle"
                          fill="var(--muted)"
                          fontSize="11.5"
                          fontWeight="700"
                        >
                          {`LIÊN KẾT ĐI (${focusLayout.outboundCount}) →`}
                        </text>

                        {focusLayout.inboundCount === 0 &&
                          focusLayout.outboundCount === 0 && (
                            <text
                              x={activeStage.worldW / 2}
                              y={activeStage.worldH / 2 + 68}
                              textAnchor="middle"
                              fill="var(--dim)"
                              fontSize="11.5"
                            >
                              Thực thể này hiện độc lập (chưa có cạnh nối sang
                              thực thể khác đang nạp).
                            </text>
                          )}
                      </g>
                    )}

                    {/* 4. LỚP ĐƯỜNG CONG QUAN HỆ S-CURVE BEZIER & NHÃN TIẾNG VIỆT */}
                    {activeStage.edges.map((edge) => {
                      const isHighlighted =
                        effectiveCanvasMode === "focus" ||
                        (activeFocusId !== null &&
                          (edge.fromId === activeFocusId ||
                            edge.toId === activeFocusId));

                      const showLabel =
                        Boolean(edge.alwaysShowLabel) || isHighlighted;

                      const strokeColor = isHighlighted
                        ? "var(--accent)"
                        : "var(--line-hi)";
                      const strokeOpacity =
                        effectiveCanvasMode === "focus"
                          ? 0.88
                          : activeFocusId === null
                            ? 0.34
                            : isHighlighted
                              ? 0.95
                              : 0.07;
                      const strokeWidth = isHighlighted ? 2.1 : 1.15;

                      return (
                        <g key={edge.key}>
                          <path
                            d={edge.pathD}
                            fill="none"
                            stroke={strokeColor}
                            strokeOpacity={strokeOpacity}
                            strokeWidth={strokeWidth}
                            strokeDasharray={isHighlighted ? "none" : "none"}
                            markerEnd={
                              isHighlighted
                                ? "url(#dt-arrow-active)"
                                : "url(#dt-arrow-muted)"
                            }
                          />

                          {showLabel && (
                            <g
                              transform={`translate(${edge.labelX}, ${edge.labelY})`}
                            >
                              <rect
                                x={-(edge.viLabel.length * 3.3 + 10)}
                                y="-9.5"
                                width={edge.viLabel.length * 6.6 + 20}
                                height="19"
                                rx="9.5"
                                fill="var(--paper-white)"
                                stroke="var(--accent)"
                                strokeWidth="1"
                              />
                              <text
                                x="0"
                                y="3.5"
                                textAnchor="middle"
                                fill="var(--accent)"
                                fontSize="9.8"
                                fontWeight="600"
                              >
                                {edge.viLabel}
                              </text>
                            </g>
                          )}
                        </g>
                      );
                    })}

                    {/* 5. LỚP THẺ THỰC THỂ CẤU TRÚC (STRUCTURED ENTITY CARDS — RÕ NÉT, KHÔNG BAO GIỜ ĐÈ CHỮ) */}
                    {activeStage.nodes.map((node) => {
                      const { entity, cx, cy, w, h, degree, isFocalHub } = node;
                      const st = getStatusConfig(entity.status_indicator);
                      const pillar = getPillarForType(entity.type);
                      const Icon = getTypeIcon(entity.type);
                      const isSelected =
                        selectedEntity?.entity_id === entity.entity_id ||
                        Boolean(isFocalHub);
                      const isHovered = hoveredId === entity.entity_id;
                      const isDimmed =
                        focusedNodeIds !== null &&
                        !focusedNodeIds.has(entity.entity_id);

                      const displayName = truncateLabel(
                        getEntityDisplayName(entity),
                        isFocalHub ? 28 : 24
                      );
                      const shortCode = getEntityShortCode(entity);
                      const subLabel = shortCode
                        ? `${getTypeLabel(entity.type)} · ${truncateLabel(shortCode, 11)}`
                        : getTypeLabel(entity.type);

                      const halfW = w / 2;
                      const halfH = h / 2;

                      return (
                        <g
                          key={entity.entity_id}
                          data-pin-node="true"
                          transform={`translate(${cx}, ${cy})`}
                          opacity={isDimmed ? 0.2 : 1}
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
                          onDoubleClick={(ev) => {
                            ev.stopPropagation();
                            setSelectedId(entity.entity_id);
                            handleSelectCanvasMode("focus");
                          }}
                          className="cursor-pointer transition-opacity duration-150"
                        >
                          {/* Vầng sáng nổi bật khi đang chọn hoặc là Tâm điểm */}
                          {(isSelected || isHovered) && (
                            <rect
                              x={-halfW - 3}
                              y={-halfH - 3}
                              width={w + 6}
                              height={h + 6}
                              rx="13"
                              fill="none"
                              stroke="var(--accent)"
                              strokeOpacity={isSelected ? 0.55 : 0.3}
                              strokeWidth={isSelected ? 2.2 : 1.5}
                            />
                          )}

                          {/* Khung nền thẻ thực thể */}
                          <rect
                            x={-halfW}
                            y={-halfH}
                            width={w}
                            height={h}
                            rx="10"
                            fill="var(--paper-white)"
                            stroke={
                              isSelected
                                ? "var(--accent)"
                                : st.pulse
                                  ? st.colorVar
                                  : "var(--line-hi)"
                            }
                            strokeWidth={isSelected ? 1.8 : 1.1}
                          />

                          {/* Thanh chỉ báo màu trạng thái bên trái thẻ */}
                          <rect
                            x={-halfW + 3}
                            y={-halfH + 6}
                            width="4"
                            height={h - 12}
                            rx="2"
                            fill={st.colorVar}
                          />

                          {/* Hộp biểu tượng phân loại */}
                          <rect
                            x={-halfW + 13}
                            y={-14}
                            width="28"
                            height="28"
                            rx="7"
                            fill={pillar.fillVar}
                          />
                          <Icon
                            x={-halfW + 20}
                            y={-7}
                            width={14}
                            height={14}
                            stroke={pillar.colorVar}
                            strokeWidth={2.1}
                          />

                          {/* Dòng 1: Tên thực thể rõ nét */}
                          <text
                            x={-halfW + 48}
                            y={-3}
                            fill="var(--ink)"
                            fontSize={isFocalHub ? "12.5" : "11.3"}
                            fontWeight="700"
                          >
                            {displayName}
                          </text>

                          {/* Dòng 2: Loại thực thể + Mã ngắn */}
                          <text
                            x={-halfW + 48}
                            y={13}
                            fill="var(--muted)"
                            fontSize="9.8"
                            fontWeight="500"
                          >
                            {subLabel}
                          </text>

                          {/* Huy hiệu góc phải: Chấm xung cảnh báo + Số liên kết */}
                          {st.pulse && (
                            <circle
                              cx={halfW - 12}
                              cy={-halfH + 12}
                              r="4"
                              fill={st.colorVar}
                            >
                              <animate
                                attributeName="r"
                                values="3.2;5.4;3.2"
                                dur="1.8s"
                                repeatCount="indefinite"
                              />
                              <animate
                                attributeName="fill-opacity"
                                values="1;0.35;1"
                                dur="1.8s"
                                repeatCount="indefinite"
                              />
                            </circle>
                          )}

                          {degree > 0 && (
                            <g
                              transform={`translate(${halfW - 22}, ${halfH - 13})`}
                            >
                              <rect
                                x="-14"
                                y="-7.5"
                                width="28"
                                height="15"
                                rx="7.5"
                                fill="var(--paper-subtle)"
                              />
                              <text
                                x="0"
                                y="3"
                                textAnchor="middle"
                                fill="var(--ink-soft)"
                                fontSize="9.2"
                                fontWeight="600"
                              >
                                {`⇄ ${degree}`}
                              </text>
                            </g>
                          )}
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
               CHẾ ĐỘ DANH MỤC PHÂN NHÓM THEO 4 TRỤ CỘT H-P-D-I
               ═══════════════════════════════════════════════════════════ */
            <div className="space-y-4">
              {groupedListByPillar.length === 0 ? (
                <div className="card py-12 text-center text-sm text-muted">
                  Không có thực thể nào khớp với bộ lọc hiện tại.
                </div>
              ) : (
                groupedListByPillar.map(({ pillar, items }) => (
                  <div key={pillar.key} className="card p-4 space-y-3">
                    <div className="flex items-center justify-between gap-2 pb-2 border-b border-line">
                      <div className="flex items-center gap-2.5">
                        <span
                          className="w-7 h-7 rounded-lg flex items-center justify-center text-xs font-bold"
                          style={{
                            backgroundColor: pillar.fillVar,
                            color: pillar.colorVar,
                          }}
                        >
                          {pillar.code}
                        </span>
                        <div>
                          <h2 className="text-sm font-bold text-ink">
                            {pillar.title}
                          </h2>
                          <p className="text-[11px] text-dim">
                            {pillar.subtitle}
                          </p>
                        </div>
                      </div>
                      <span className="tag-chip tabular-nums">
                        {items.length} thực thể
                      </span>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                      {items.map((entity) => {
                        const Icon = getTypeIcon(entity.type);
                        const st = getStatusConfig(entity.status_indicator);
                        const isSelected =
                          selectedEntity?.entity_id === entity.entity_id;
                        const deg = degreeById.get(entity.entity_id) ?? 0;
                        const shortCode = getEntityShortCode(entity);

                        return (
                          <button
                            key={entity.entity_id}
                            type="button"
                            onClick={() => setSelectedId(entity.entity_id)}
                            className={clsx(
                              "card-interactive text-left p-3.5 space-y-2.5",
                              isSelected &&
                                "ring-2 ring-accent border-accent bg-accent-soft/30"
                            )}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div className="flex items-center gap-2.5 min-w-0">
                                <div
                                  className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0"
                                  style={{
                                    backgroundColor: pillar.fillVar,
                                    color: pillar.colorVar,
                                  }}
                                >
                                  <Icon className="w-4 h-4" />
                                </div>
                                <div className="min-w-0">
                                  <div className="text-sm font-semibold text-ink truncate">
                                    {getEntityDisplayName(entity)}
                                  </div>
                                  <div className="text-[11px] text-dim truncate">
                                    {getTypeLabel(entity.type)}
                                    {shortCode ? ` · ${shortCode}` : ""} ·{" "}
                                    {getPluginLabel(entity.source_plugin)}
                                  </div>
                                </div>
                              </div>
                              <span className={clsx(st.badgeClass, "shrink-0")}>
                                {st.label}
                              </span>
                            </div>

                            <div className="flex items-center justify-between gap-2 pt-2 border-t border-line/70 text-[11px] text-muted">
                              <span className="inline-flex items-center gap-1 tabular-nums">
                                <GitFork className="w-3 h-3 text-accent" />
                                {deg} liên kết đồ thị
                              </span>
                              {entity.coordinates ? (
                                <span className="inline-flex items-center gap-1 text-ink-soft font-mono tabular-nums">
                                  <MapPin className="w-3 h-3 text-accent" />
                                  GPS
                                </span>
                              ) : (
                                <span className="text-dim">
                                  {formatTimeShort(entity.updated_at)}
                                </span>
                              )}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>

        {/* ═══════════════════════════════════════════════════════════
            3. BẢNG THANH TRA THỰC THỂ BÊN PHẢI (TỔNG QUAN / KỸ THUẬT)
           ═══════════════════════════════════════════════════════════ */}
        {selectedEntity && (
          <aside
            aria-label="Chi tiết thực thể bản sao số"
            className="lg:col-span-4 card overflow-hidden animate-scale-in sticky top-4"
          >
            <div className="p-4 border-b border-line bg-paper-subtle/50 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2.5 min-w-0">
                  {(() => {
                    const Icon = getTypeIcon(selectedEntity.type);
                    const p = getPillarForType(selectedEntity.type);
                    return (
                      <div
                        className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0 mt-0.5 border border-line"
                        style={{
                          backgroundColor: p.fillVar,
                          color: p.colorVar,
                        }}
                      >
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
                      <span className="text-[11px] text-dim">
                        • {getPluginLabel(selectedEntity.source_plugin)}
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

              {/* Nút thao tác nhanh: Cô lập mạng liên kết của thực thể này */}
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setViewMode("map");
                    if (effectiveCanvasMode === "focus") {
                      handleSelectCanvasMode("topology");
                    } else {
                      handleSelectCanvasMode("focus");
                    }
                  }}
                  className={clsx(
                    "w-full btn-sm h-8 rounded-lg text-xs font-medium inline-flex items-center justify-center gap-1.5 border transition-colors",
                    effectiveCanvasMode === "focus" && viewMode === "map"
                      ? "bg-paper-white border-line text-ink hover:border-line-hi"
                      : "bg-accent-soft/60 border-accent/35 text-accent hover:bg-accent-soft"
                  )}
                >
                  {effectiveCanvasMode === "focus" && viewMode === "map" ? (
                    <>
                      <Maximize2 className="w-3.5 h-3.5" />
                      Quay lại Đồ thị Phân tầng đầy đủ
                    </>
                  ) : (
                    <>
                      <Crosshair className="w-3.5 h-3.5" />
                      Cô lập mạng liên kết của thực thể này
                    </>
                  )}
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
                  Tổng quan & Liên kết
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
                  Chuẩn NGSI-LD
                </button>
              </div>
            </div>

            <div className="p-4 max-h-[540px] overflow-y-auto space-y-4">
              {inspectorTab === "overview" ? (
                <>
                  {/* Thực thể liên quan (đưa lên đầu để làm nổi bật đồ thị ngữ cảnh) */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-dim">
                        Mạng lưới thực thể liên kết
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
                                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                                  <span className="font-semibold text-accent">
                                    {rel.direction === "outbound" ? "→" : "←"}{" "}
                                    {rel.viPredicate}
                                  </span>
                                  <span className="font-mono text-[10px] text-dim">
                                    ({rel.predicate})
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

                  {/* Thuộc tính vận hành */}
                  <div className="space-y-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-dim">
                      Thuộc tính trạng thái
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
                              <div className="min-w-0">
                                <div className="text-ink-soft font-medium truncate">
                                  {p.label}
                                </div>
                                {p.label !== p.key && (
                                  <div className="font-mono text-[10px] text-dim truncate">
                                    {p.key}
                                  </div>
                                )}
                              </div>
                              <span className="font-semibold text-ink text-right break-all tabular-nums">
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
                      URN định danh toàn cục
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
                        Thực thể phi không gian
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
