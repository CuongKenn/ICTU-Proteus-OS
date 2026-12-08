// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Studio Blueprint Generator & UI Schema Sync
// Sinh đồng bộ UI Schema (KPIs, Tabs, Cột, Trạng thái), manifest.yaml và seed_data.sql (C4 Sandbox Ready).

export type StudioFieldType = "text" | "number" | "date" | "select" | "textarea";
export type StudioBadgeTone = "accent" | "success" | "warning" | "danger" | "muted";

export interface StudioStatusOption {
  value: string;
  label: string;
  tone: StudioBadgeTone;
}

export interface StudioColumn {
  key: string;
  label: string;
  type: StudioFieldType;
  required: boolean;
  placeholder?: string;
}

export interface StudioTab {
  id: string;
  label: string;
  table: string;
  singular: string;
  search_placeholder?: string;
  status_field: string;
  statuses: StudioStatusOption[];
  columns: StudioColumn[];
}

export interface StudioKpi {
  label: string;
  table: string;
  agg: "count" | "count_status" | "sum";
  status?: string;
  field?: string;
  sub?: string;
}

export interface StudioUISchema {
  display_name: string;
  description: string;
  kpis: StudioKpi[];
  tabs: StudioTab[];
}

export interface SynthesizedBlueprint {
  codeName: string;
  displayName: string;
  description: string;
  statusMessage: string;
  sourceMode: "backend_ai" | "offline_instant";
  manifestYaml: string;
  seedSql: string;
  uiSchema: StudioUISchema;
}

const PROTECTED_CODES = new Set([
  "asset-module",
  "crm-module",
  "document-module",
  "finance-module",
  "hr-module",
  "it-helpdesk-module",
  "maturity-assessment",
  "meeting-module",
  "procurement-module",
  "project-module",
  "mfe-gateway",
]);

const FORBIDDEN_SQL_IDENTS = new Set([
  "id",
  "tenant_id",
  "created_at",
  "updated_at",
  "deleted_at",
  "created_by",
  "updated_by",
  "set",
  "do",
  "update",
  "delete",
  "drop",
  "alter",
  "truncate",
  "grant",
  "revoke",
  "show",
  "reset",
  "copy",
  "listen",
  "notify",
  "select",
  "table",
  "user",
  "group",
  "order",
]);

export const DEFAULT_STATUSES: StudioStatusOption[] = [
  { value: "ACTIVE", label: "Hoạt động", tone: "success" },
  { value: "PENDING", label: "Chờ xử lý", tone: "warning" },
  { value: "COMPLETED", label: "Hoàn tất", tone: "accent" },
  { value: "ARCHIVED", label: "Lưu trữ", tone: "muted" },
];

export function slugifyPluginCode(rawName: string): string {
  const normalized = rawName
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "d")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  const nonEmpty = normalized || "custom-ops";
  const alphaStart = /^[a-z]/.test(nonEmpty) ? nonEmpty : `mod-${nonEmpty}`;
  const trimmed = alphaStart.slice(0, 52).replace(/-+$/g, "");
  const candidate = trimmed.endsWith("-module") ? trimmed : `${trimmed}-module`;
  return PROTECTED_CODES.has(candidate) ? `studio-${candidate}` : candidate;
}

export function sanitizeSqlIdentifier(raw: string, fallback = "field_col"): string {
  const ascii = raw
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "d")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  let ident = ascii && /^[a-z]/.test(ascii) ? ascii : fallback;
  if (ident.includes("lo_")) {
    ident = ident.replace(/lo_/g, "loc_");
  }
  if (FORBIDDEN_SQL_IDENTS.has(ident)) {
    ident = `${ident}_col`;
  }
  return ident.slice(0, 42).replace(/_+$/g, "") || fallback;
}

export function prefixFromCode(codeName: string): string {
  const firstSegment = codeName.split("-")[0] || "ops";
  return sanitizeSqlIdentifier(firstSegment, "ops").slice(0, 18).replace(/_+$/g, "") || "ops";
}

function sqlTypeForCol(col: StudioColumn): string {
  if (col.type === "number") {
    if (/(count|qty|quantity|copies|so_luong|age)/.test(col.key)) {
      return "INTEGER NOT NULL DEFAULT 0";
    }
    return "NUMERIC(14,2) NOT NULL DEFAULT 0";
  }
  if (col.type === "date") return "DATE";
  if (col.type === "textarea") return "TEXT";
  if (col.key === "status") return "VARCHAR(40) NOT NULL DEFAULT 'ACTIVE'";
  return "VARCHAR(255)";
}

function sqlLiteral(val: unknown, type: StudioFieldType): string {
  if (val === undefined || val === null || val === "") {
    return type === "number" ? "0" : "NULL";
  }
  if (type === "number") {
    const n = Number(val);
    return Number.isFinite(n) ? String(n) : "0";
  }
  return `'${String(val).replace(/'/g, "''")}'`;
}

function deterministicUuid(seedText: string): string {
  let h1 = 0x811c9dc5;
  let h2 = 0x9e3779b9;
  for (let i = 0; i < seedText.length; i += 1) {
    const ch = seedText.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 0x01000193) >>> 0;
    h2 = Math.imul(h2 ^ (ch + i), 0x85ebca6b) >>> 0;
  }
  const hex1 = h1.toString(16).padStart(8, "0");
  const hex2 = h2.toString(16).padStart(8, "0");
  return `${hex1}-${hex2.slice(0, 4)}-4${hex2.slice(4, 7)}-8${hex1.slice(0, 3)}-${hex1}${hex2.slice(0, 4)}`;
}

function deriveEntityType(codeName: string): string {
  const words = codeName.split("-").filter((w) => Boolean(w) && w !== "module");
  const effective = words.length > 0 ? words : ["Custom"];
  return effective.map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join("") + "Item";
}

export function rebuildArtifactsFromUiSchema(
  codeName: string,
  uiSchema: StudioUISchema,
  seedRowsByTable?: Record<string, Array<Record<string, unknown>>>,
  reviewed = false
): { manifestYaml: string; seedSql: string } {
  const displayName = uiSchema.display_name.trim() || "Phân hệ Tùy chỉnh";
  const description =
    uiSchema.description.trim() ||
    `Phân hệ ${displayName} đồng bộ dữ liệu theo chuẩn Proteus OS.`;
  const safeYamlDisplayName = displayName.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
  const prefix = prefixFromCode(codeName);
  const entityType = deriveEntityType(codeName);

  const tableCols = new Map<string, StudioColumn[]>();
  for (const tab of uiSchema.tabs) {
    const tbl = sanitizeSqlIdentifier(tab.table, `${prefix}_items`);
    const existing = tableCols.get(tbl) ?? [];
    const seen = new Set(existing.map((c) => c.key));
    for (const col of tab.columns) {
      const cleanKey = sanitizeSqlIdentifier(col.key, "field_col");
      if (!seen.has(cleanKey)) {
        seen.add(cleanKey);
        existing.push({ ...col, key: cleanKey });
      }
    }
    tableCols.set(tbl, existing);
  }

  const tables = Array.from(tableCols.keys());
  const primaryTable = tables[0] || `${prefix}_items`;
  const primaryCols = tableCols.get(primaryTable) || [];

  const ngsiAttributesYaml = primaryCols
    .slice(0, 5)
    .map(
      (c) => `        - column: "${c.key}"
          target: "${c.key}"
          type: "Property"`
    )
    .join("\n");

  const manifestYaml = `# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
# Sinh tự động bởi Proteus AI Plugin Studio (Trạng thái: ${reviewed ? "reviewed" : "pending_review"} #689)

name: "${codeName}"
display_name: "${safeYamlDisplayName}"
version: "1.0.0"
description: |
  ${description.replace(/\n/g, "\n  ")}
author: "Proteus AI Studio"
license: "AGPL-3.0-or-later"
category: "Operations"
is_official: false
synthesized: true
reviewed: ${reviewed ? "true" : "false"}
tags:
  - "${prefix}"
  - "proteus-sdk"
  - "ai-synthesized"
credentials_schema: []

compatibility:
  proteus_os_min_version: "1.0.0"
  dsl_spec_version: "1.0"

database:
  tables:
${tables.map((t) => `    - "${t}"`).join("\n")}
  seed_file: "db/seed_data.sql"
  default_config:
    require_hitl_approval: true

workflows:
  - id: "wf_${prefix}_items_sync"
    file: "workflows/sample_webhook.json"
    name: "${safeYamlDisplayName} Sync Webhook"
    description: "Luồng xử lý đồng bộ bản ghi qua n8n webhook"
    trigger: "webhook"
    webhook_path: "${codeName}-items-sync"

ui:
  external_url: "\${PLUGINS_MFE_URL}/${codeName}"

roles:
  - name: "${prefix}_manager"
    display_name: "${safeYamlDisplayName} Manager"
    description: "Quản trị viên phân hệ ${safeYamlDisplayName}"
    permissions:
      - "${prefix}:*:read"
      - "${prefix}:*:write"
      - "${prefix}:*:approve"
  - name: "${prefix}_viewer"
    display_name: "${safeYamlDisplayName} Viewer"
    description: "Quyền tra cứu chỉ đọc trên phân hệ ${safeYamlDisplayName}"
    permissions:
      - "${prefix}:*:read"

ngsi:
  entities:
    - table: "${primaryTable}"
      type: "${entityType}"
      id_pattern: "urn:ngsi-ld:${entityType}:{tenant}:{id}"
      attributes:
${ngsiAttributesYaml}
      relationships: []
`;

  const sqlChunks: string[] = [
    `-- Copyright (c) 2026 CuongKenn & ICTU Team\n-- SPDX-License-Identifier: AGPL-3.0-or-later\n-- PostgreSQL Multi-Tenant Schema cho ${codeName} (C4 Sandbox Ready)`,
  ];

  for (const tbl of tables) {
    const cols = tableCols.get(tbl) ?? [];
    const colLines = ["    id UUID PRIMARY KEY DEFAULT gen_random_uuid()"];
    for (const col of cols) {
      colLines.push(`    ${col.key} ${sqlTypeForCol(col)}`);
    }
    colLines.push("    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()");
    colLines.push("    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()");
    sqlChunks.push(`CREATE TABLE IF NOT EXISTS ${tbl} (\n${colLines.join(",\n")}\n);`);

    let rows = seedRowsByTable?.[tbl] ?? [];
    if (rows.length === 0) {
      const matchingTab = uiSchema.tabs.find((t) => sanitizeSqlIdentifier(t.table) === tbl);
      const firstStatus = matchingTab?.statuses[0]?.value || "ACTIVE";
      const sampleRow: Record<string, unknown> = {};
      for (const col of cols) {
        if (col.key === "status") sampleRow[col.key] = firstStatus;
        else if (col.type === "number") sampleRow[col.key] = 10;
        else if (col.type === "date") sampleRow[col.key] = "2026-12-08";
        else if (col.key === "name") sampleRow[col.key] = `Hồ sơ khởi tạo — ${displayName}`;
        else sampleRow[col.key] = `Mẫu ${col.label}`;
      }
      rows = [sampleRow];
    }

    const colKeys = ["id", ...cols.map((c) => c.key)];
    rows.slice(0, 5).forEach((row, idx) => {
      const uuidVal = deterministicUuid(`${codeName}:${tbl}:${idx}`);
      const vals = [
        `'${uuidVal}'`,
        ...cols.map((col) => sqlLiteral(row[col.key], col.type)),
      ];
      sqlChunks.push(
        `INSERT INTO ${tbl} (${colKeys.join(", ")})\nVALUES (${vals.join(", ")})\nON CONFLICT (id) DO NOTHING;`
      );
    });
  }

  return {
    manifestYaml,
    seedSql: `${sqlChunks.join("\n\n")}\n`,
  };
}

function domainPreset(
  displayName: string,
  description: string,
  codeName: string
): { uiSchema: StudioUISchema; seedRows: Record<string, Array<Record<string, unknown>>> } {
  const prefix = prefixFromCode(codeName);
  const text = `${displayName} ${description}`.toLowerCase();

  if (/(phòng khám|bệnh viện|bệnh nhân|y tế|đơn thuốc)/.test(text)) {
    const tPatients = sanitizeSqlIdentifier(`${prefix}_patients`, "clinic_patients");
    const tAppts = sanitizeSqlIdentifier(`${prefix}_appointments`, "clinic_appointments");
    const tRx = sanitizeSqlIdentifier(`${prefix}_prescriptions`, "clinic_prescriptions");
    return {
      uiSchema: {
        display_name: displayName,
        description,
        kpis: [
          { label: "Tổng hồ sơ bệnh nhân", table: tPatients, agg: "count", sub: "Đang theo dõi" },
          { label: "Đang điều trị", table: tPatients, agg: "count_status", status: "ACTIVE", sub: "Hồ sơ mở" },
          { label: "Lịch khám chờ tiếp nhận", table: tAppts, agg: "count_status", status: "PENDING", sub: "Trong tuần" },
          { label: "Đơn thuốc đã cấp", table: tRx, agg: "count", sub: "Đã đồng bộ" },
        ],
        tabs: [
          {
            id: "patients",
            label: "Hồ sơ bệnh nhân",
            table: tPatients,
            singular: "Bệnh nhân",
            search_placeholder: "Tìm theo mã BN, họ tên, SĐT...",
            status_field: "status",
            statuses: [
              { value: "ACTIVE", label: "Đang theo dõi", tone: "success" },
              { value: "PENDING", label: "Chờ khám", tone: "warning" },
              { value: "COMPLETED", label: "Đã xuất viện", tone: "accent" },
            ],
            columns: [
              { key: "patient_code", label: "Mã BN", type: "text", required: true, placeholder: "VD: BN-001" },
              { key: "name", label: "Họ và tên", type: "text", required: true, placeholder: "Nguyễn Văn An" },
              { key: "phone", label: "Số điện thoại", type: "text", required: false },
              { key: "diagnosis", label: "Chẩn đoán ban đầu", type: "textarea", required: false },
              { key: "visit_date", label: "Ngày tiếp nhận", type: "date", required: false },
              { key: "status", label: "Trạng thái", type: "select", required: true },
            ],
          },
          {
            id: "appointments",
            label: "Lịch khám bác sĩ",
            table: tAppts,
            singular: "Lịch khám",
            search_placeholder: "Tìm theo bệnh nhân, bác sĩ, phòng...",
            status_field: "status",
            statuses: [
              { value: "PENDING", label: "Chờ khám", tone: "warning" },
              { value: "ACTIVE", label: "Đang khám", tone: "accent" },
              { value: "COMPLETED", label: "Hoàn tất", tone: "success" },
            ],
            columns: [
              { key: "name", label: "Bệnh nhân", type: "text", required: true },
              { key: "doctor_name", label: "Bác sĩ phụ trách", type: "text", required: true },
              { key: "room_name", label: "Phòng khám", type: "text", required: false },
              { key: "appt_date", label: "Ngày khám", type: "date", required: true },
              { key: "status", label: "Trạng thái", type: "select", required: true },
            ],
          },
          {
            id: "prescriptions",
            label: "Đơn thuốc",
            table: tRx,
            singular: "Đơn thuốc",
            search_placeholder: "Tìm theo mã đơn, tên bệnh nhân...",
            status_field: "status",
            statuses: [
              { value: "PENDING", label: "Chờ cấp phát", tone: "warning" },
              { value: "COMPLETED", label: "Đã cấp thuốc", tone: "success" },
            ],
            columns: [
              { key: "rx_code", label: "Mã đơn", type: "text", required: true },
              { key: "name", label: "Bệnh nhân", type: "text", required: true },
              { key: "medicine_list", label: "Danh mục thuốc", type: "textarea", required: true },
              { key: "total_cost", label: "Tổng chi phí (VND)", type: "number", required: false },
              { key: "status", label: "Trạng thái", type: "select", required: true },
            ],
          },
        ],
      },
      seedRows: {
        [tPatients]: [
          { patient_code: "BN-001", name: "Nguyễn Thị Lan", phone: "0912345671", diagnosis: "Khám tổng quát định kỳ", visit_date: "2026-12-08", status: "ACTIVE" },
          { patient_code: "BN-002", name: "Trần Minh Khoa", phone: "0987654321", diagnosis: "Viêm họng cấp nhẹ", visit_date: "2026-12-08", status: "PENDING" },
        ],
        [tAppts]: [
          { name: "Nguyễn Thị Lan", doctor_name: "BS. Phạm Quốc Huy", room_name: "Phòng Nội 101", appt_date: "2026-12-08", status: "ACTIVE" },
        ],
        [tRx]: [
          { rx_code: "DT-2026-01", name: "Trần Minh Khoa", medicine_list: "Paracetamol 500mg (10 viên), Vitamin C", total_cost: 145000, status: "PENDING" },
        ],
      },
    };
  }

  if (/(thư viện|sách|bạn đọc|mượn trả)/.test(text)) {
    const tBooks = sanitizeSqlIdentifier(`${prefix}_books`, "lib_books");
    const tReaders = sanitizeSqlIdentifier(`${prefix}_readers`, "lib_readers");
    const tLoans = sanitizeSqlIdentifier(`${prefix}_loans`, "lib_loans");
    return {
      uiSchema: {
        display_name: displayName,
        description,
        kpis: [
          { label: "Tổng đầu sách", table: tBooks, agg: "count", sub: "Trong thư viện" },
          { label: "Tổng bản sao", table: tBooks, agg: "sum", field: "copies", sub: "Sẵn sàng phục vụ" },
          { label: "Bạn đọc hoạt động", table: tReaders, agg: "count_status", status: "ACTIVE", sub: "Sinh viên & GV" },
          { label: "Phiếu mượn đang mở", table: tLoans, agg: "count_status", status: "PENDING", sub: "Theo dõi hạn trả" },
        ],
        tabs: [
          {
            id: "books",
            label: "Danh mục sách",
            table: tBooks,
            singular: "Đầu sách",
            search_placeholder: "Tìm theo mã ISBN, tên sách, tác giả...",
            status_field: "status",
            statuses: [
              { value: "ACTIVE", label: "Còn sách", tone: "success" },
              { value: "PENDING", label: "Sắp hết", tone: "warning" },
              { value: "ARCHIVED", label: "Ngừng lưu hành", tone: "muted" },
            ],
            columns: [
              { key: "isbn", label: "Mã ISBN", type: "text", required: true },
              { key: "name", label: "Nhan đề tài liệu", type: "text", required: true },
              { key: "author_name", label: "Tác giả", type: "text", required: false },
              { key: "copies", label: "Số lượng bản", type: "number", required: true },
              { key: "status", label: "Trạng thái", type: "select", required: true },
            ],
          },
          {
            id: "readers",
            label: "Thẻ bạn đọc",
            table: tReaders,
            singular: "Bạn đọc",
            search_placeholder: "Tìm theo mã thẻ, họ tên, khoa...",
            status_field: "status",
            statuses: [
              { value: "ACTIVE", label: "Đang hoạt động", tone: "success" },
              { value: "ARCHIVED", label: "Hết hạn", tone: "muted" },
            ],
            columns: [
              { key: "card_code", label: "Mã thẻ", type: "text", required: true },
              { key: "name", label: "Họ và tên", type: "text", required: true },
              { key: "faculty", label: "Đơn vị / Khoa", type: "text", required: false },
              { key: "status", label: "Trạng thái", type: "select", required: true },
            ],
          },
          {
            id: "loans",
            label: "Phiếu mượn trả",
            table: tLoans,
            singular: "Phiếu mượn",
            search_placeholder: "Tìm theo người mượn, tên sách...",
            status_field: "status",
            statuses: [
              { value: "PENDING", label: "Đang mượn", tone: "warning" },
              { value: "COMPLETED", label: "Đã trả", tone: "success" },
            ],
            columns: [
              { key: "name", label: "Người mượn", type: "text", required: true },
              { key: "book_title", label: "Tên sách", type: "text", required: true },
              { key: "due_date", label: "Hạn trả", type: "date", required: true },
              { key: "status", label: "Trạng thái", type: "select", required: true },
            ],
          },
        ],
      },
      seedRows: {
        [tBooks]: [
          { isbn: "ICTU-CS-01", name: "Kiến trúc Phần mềm Nguồn mở", author_name: "PGS. Nguyễn Minh Tuấn", copies: 24, status: "ACTIVE" },
          { isbn: "ICTU-DB-02", name: "PostgreSQL & Bảo mật Đa thuê bao", author_name: "ThS. Lê Hoàng Nam", copies: 3, status: "PENDING" },
        ],
        [tReaders]: [
          { card_code: "TV-2026-01", name: "Phạm Hoàng Long", faculty: "Khoa CNTT", status: "ACTIVE" },
        ],
        [tLoans]: [
          { name: "Phạm Hoàng Long", book_title: "Kiến trúc Phần mềm Nguồn mở", due_date: "2026-12-20", status: "PENDING" },
        ],
      },
    };
  }

  const tItems = sanitizeSqlIdentifier(`${prefix}_items`, "mod_items");
  const tRequests = sanitizeSqlIdentifier(`${prefix}_requests`, "mod_requests");
  return {
    uiSchema: {
      display_name: displayName,
      description,
      kpis: [
        { label: `Tổng ${displayName}`, table: tItems, agg: "count", sub: "Bản ghi hệ thống" },
        { label: "Đang hoạt động", table: tItems, agg: "count_status", status: "ACTIVE", sub: "Sẵn sàng" },
        { label: "Đề xuất chờ duyệt", table: tRequests, agg: "count_status", status: "PENDING", sub: "HITL Workflow" },
        { label: "Đã hoàn tất", table: tRequests, agg: "count_status", status: "COMPLETED", sub: "Đã xử lý" },
      ],
      tabs: [
        {
          id: "records",
          label: "Danh mục chính",
          table: tItems,
          singular: "Bản ghi",
          search_placeholder: "Tìm theo mã, tên, mô tả...",
          status_field: "status",
          statuses: [...DEFAULT_STATUSES],
          columns: [
            { key: "item_code", label: "Mã hồ sơ", type: "text", required: true, placeholder: "VD: HS-001" },
            { key: "name", label: "Tên gọi", type: "text", required: true },
            { key: "description", label: "Mô tả chi tiết", type: "textarea", required: false },
            { key: "record_date", label: "Ngày hiệu lực", type: "date", required: false },
            { key: "status", label: "Trạng thái", type: "select", required: true },
          ],
        },
        {
          id: "requests",
          label: "Yêu cầu & Phê duyệt",
          table: tRequests,
          singular: "Yêu cầu",
          search_placeholder: "Tìm theo tiêu đề yêu cầu...",
          status_field: "status",
          statuses: [
            { value: "PENDING", label: "Chờ duyệt", tone: "warning" },
            { value: "COMPLETED", label: "Đã duyệt", tone: "success" },
            { value: "ARCHIVED", label: "Từ chối", tone: "danger" },
          ],
          columns: [
            { key: "name", label: "Tiêu đề yêu cầu", type: "text", required: true },
            { key: "assignee", label: "Người phụ trách", type: "text", required: false },
            { key: "due_date", label: "Hạn xử lý", type: "date", required: false },
            { key: "status", label: "Trạng thái", type: "select", required: true },
          ],
        },
      ],
    },
    seedRows: {
      [tItems]: [
        { item_code: "HS-001", name: `Hồ sơ mẫu 1 — ${displayName}`, description: description.slice(0, 120), record_date: "2026-12-08", status: "ACTIVE" },
        { item_code: "HS-002", name: `Hồ sơ mẫu 2 — ${displayName}`, description: "Chờ quản trị viên rà soát và phê duyệt.", record_date: "2026-12-08", status: "PENDING" },
      ],
      [tRequests]: [
        { name: `Kiểm định quy trình ${displayName}`, assignee: "Quản trị viên", due_date: "2026-12-10", status: "PENDING" },
      ],
    },
  };
}

export function buildDeterministicBlueprint(
  pluginTitle: string,
  businessDesc: string,
  overrideCodeName?: string,
  customMessage?: string,
  sourceMode: "backend_ai" | "offline_instant" = "offline_instant",
  overrideUiSchema?: StudioUISchema
): SynthesizedBlueprint {
  const displayName = pluginTitle.trim() || "Quản lý Thiết bị Phòng Lab";
  const codeName = overrideCodeName || slugifyPluginCode(displayName);
  const cleanDesc =
    businessDesc.trim() ||
    `Phân hệ ${displayName} quản lý danh mục, trạng thái vận hành và luồng phê duyệt tự động.`;

  const preset = domainPreset(displayName, cleanDesc, codeName);
  const uiSchema = overrideUiSchema || preset.uiSchema;
  const { manifestYaml, seedSql } = rebuildArtifactsFromUiSchema(
    codeName,
    uiSchema,
    preset.seedRows,
    false
  );

  return {
    codeName,
    displayName,
    description: cleanDesc,
    statusMessage:
      customMessage ||
      `Đã tổng hợp Blueprint '${codeName}' (${uiSchema.tabs.length} tab). Tinh chỉnh giao diện hoặc xác nhận kiểm duyệt (#689) để xuất bản.`,
    sourceMode,
    manifestYaml,
    seedSql,
    uiSchema,
  };
}
