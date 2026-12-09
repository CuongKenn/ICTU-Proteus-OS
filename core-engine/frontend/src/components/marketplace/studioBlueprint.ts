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

export interface StudioWorkflowSummary {
  id: string;
  file: string;
  name: string;
  description: string;
  trigger: "webhook" | "cron";
  webhook_path?: string;
  cron_expression?: string;
  nodeCount: number;
  nodeFlow: string[];
  jsonContent: string;
}

export interface SynthesizedBlueprint {
  codeName: string;
  displayName: string;
  description: string;
  category?: string;
  statusMessage: string;
  sourceMode: "backend_ai" | "offline_instant";
  manifestYaml: string;
  seedSql: string;
  seedRows?: Record<string, Array<Record<string, unknown>>>;
  uiSchema: StudioUISchema;
  workflows: StudioWorkflowSummary[];
}

export const STUDIO_CATEGORIES = [
  "Operations",
  "HR",
  "Finance",
  "CRM",
  "IT",
  "Utilities",
  "Analytics",
] as const;

export interface StudioStarterPreset {
  id: string;
  title: string;
  category: (typeof STUDIO_CATEGORIES)[number];
  prompt: string;
}

export const STUDIO_ENTERPRISE_PRESETS: StudioStarterPreset[] = [
  {
    id: "training",
    title: "Đào tạo Nội bộ",
    category: "HR",
    prompt:
      "Quản lý khóa học nội bộ, danh sách đăng ký học viên theo phòng ban, điểm danh và cấp chứng nhận hoàn thành.",
  },
  {
    id: "warehouse",
    title: "Quản lý Kho Vật tư",
    category: "Operations",
    prompt:
      "Quản lý danh mục vật tư tồn kho, phiếu nhập xuất kho, định mức tồn tối thiểu và cảnh báo bổ sung hàng.",
  },
  {
    id: "expense",
    title: "Công tác phí & Tạm ứng",
    category: "Finance",
    prompt:
      "Theo dõi đề nghị tạm ứng công tác phí, chứng từ quyết toán chi phí, hạn mức duyệt và đồng bộ trạng thái chi trả.",
  },
  {
    id: "maintenance",
    title: "Bảo trì Thiết bị",
    category: "Operations",
    prompt:
      "Lập lịch bảo trì định kỳ, tiếp nhận sự cố hỏng hóc thiết bị, phân công kỹ thuật viên và nhật ký nghiệm thu.",
  },
  {
    id: "fleet",
    title: "Điều phối Xe công tác",
    category: "Operations",
    prompt:
      "Quản lý đội xe công ty, lịch đặt xe theo chuyến công tác, phân công tài xế và theo dõi nhiên liệu/bảo dưỡng.",
  },
  {
    id: "contracts",
    title: "Quản lý Hợp đồng",
    category: "CRM",
    prompt:
      "Theo dõi hợp đồng khách hàng và nhà cung cấp, giá trị thanh toán theo đợt, ngày hết hạn và cảnh báo gia hạn.",
  },
];

export function isProtectedPluginCode(codeName: string): boolean {
  return PROTECTED_CODES.has(codeName.trim());
}

export function validateStudioBlueprint(bp: SynthesizedBlueprint): string[] {
  const errors: string[] = [];
  if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(bp.codeName) || bp.codeName.length > 64) {
    errors.push("Mã code_name phải dùng chữ thường kebab-case (VD: quan-ly-kho-module).");
  }
  if (isProtectedPluginCode(bp.codeName)) {
    errors.push(`Mã '${bp.codeName}' trùng với phân hệ chính thức, không được ghi đè.`);
  }
  if (!bp.uiSchema.tabs.length) {
    errors.push("Cần ít nhất 1 tab nghiệp vụ trong Giao diện.");
  }
  const requiredPrefix = `${prefixFromCode(bp.codeName)}_`;
  bp.uiSchema.tabs.forEach((tab, idx) => {
    if (!tab.label.trim()) {
      errors.push(`Tab #${idx + 1} chưa có tên hiển thị.`);
    }
    if (!tab.table.startsWith(requiredPrefix)) {
      errors.push(
        `Bảng '${tab.table}' của tab "${tab.label || idx + 1}" phải bắt đầu bằng '${requiredPrefix}'.`
      );
    }
    if (!tab.columns.some((c) => c.key === "name")) {
      errors.push(`Tab "${tab.label || idx + 1}" bắt buộc có cột khóa 'name'.`);
    }
    const keys = tab.columns.map((c) => c.key.trim()).filter(Boolean);
    if (new Set(keys).size !== keys.length) {
      errors.push(`Tab "${tab.label || idx + 1}" có hai cột bị trùng mã SQL.`);
    }
  });
  return errors;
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

const PROHIBITED_NGSI_COLUMNS = new Set([
  "cccd",
  "cmnd",
  "citizen_id",
  "national_id",
  "identity_card",
  "id_card_number",
  "ssn",
  "salary",
  "base_salary",
  "net_salary",
  "gross_salary",
  "bonus",
  "allowance",
  "deduction",
  "tax",
  "tax_id",
  "tax_code",
  "bank_account",
  "bank_name",
  "bank_number",
  "iban",
  "credit_card",
  "credit_card_info",
  "password",
  "password_hash",
  "hashed_password",
  "secret",
  "token",
  "api_key",
  "private_key",
  "access_pin_code",
  "dob",
  "date_of_birth",
  "phone",
  "personal_email",
  "address_detail",
  "medical_record",
  "fingerprint",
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

export function ensureTablePrefix(
  rawTable: string,
  codeName: string,
  fallbackSuffix = "items"
): string {
  const prefix = prefixFromCode(codeName);
  const requiredPrefix = `${prefix}_`;
  const ident = sanitizeSqlIdentifier(rawTable, `${requiredPrefix}${fallbackSuffix}`);
  if (ident.startsWith(requiredPrefix)) {
    return ident;
  }
  let stripped = ident;
  const underscoreIdx = ident.indexOf("_");
  if (underscoreIdx > 0 && underscoreIdx < ident.length - 1) {
    const head = ident.slice(0, underscoreIdx);
    const tail = ident.slice(underscoreIdx + 1);
    if (head.length <= 4 || head === prefix) {
      stripped = tail;
    }
  }
  const prefixed = sanitizeSqlIdentifier(
    `${requiredPrefix}${stripped}`,
    `${requiredPrefix}${fallbackSuffix}`
  );
  if (prefixed.startsWith(requiredPrefix)) {
    return prefixed;
  }
  return `${requiredPrefix}${fallbackSuffix}`.slice(0, 42).replace(/_+$/g, "");
}

export function normalizeUiSchemaTables(
  codeName: string,
  uiSchema: StudioUISchema,
  seedRowsByTable?: Record<string, Array<Record<string, unknown>>>
): {
  uiSchema: StudioUISchema;
  seedRowsByTable?: Record<string, Array<Record<string, unknown>>>;
} {
  const renameMap = new Map<string, string>();
  const seenTables = new Set<string>();
  const normalizedTabs = uiSchema.tabs.map((tab, idx) => {
    const suffix = sanitizeSqlIdentifier(tab.id || `tbl_${idx + 1}`, `tbl_${idx + 1}`);
    let cleanTable = ensureTablePrefix(tab.table, codeName, suffix);
    if (seenTables.has(cleanTable)) {
      cleanTable = ensureTablePrefix(`${cleanTable}_${idx + 1}`, codeName, `tbl_${idx + 1}`);
    }
    seenTables.add(cleanTable);
    if (tab.table) {
      renameMap.set(tab.table, cleanTable);
      renameMap.set(sanitizeSqlIdentifier(tab.table, cleanTable), cleanTable);
    }
    return { ...tab, table: cleanTable };
  });

  const tabTables = normalizedTabs.map((t) => t.table);
  const primaryTable = tabTables[0] || `${prefixFromCode(codeName)}_items`;
  const normalizedKpis = uiSchema.kpis.map((kpi) => {
    const mapped = renameMap.get(kpi.table) || renameMap.get(sanitizeSqlIdentifier(kpi.table, primaryTable));
    const table = mapped && tabTables.includes(mapped)
      ? mapped
      : tabTables.includes(kpi.table)
      ? kpi.table
      : primaryTable;
    return { ...kpi, table };
  });

  let nextSeedRows = seedRowsByTable;
  if (seedRowsByTable) {
    const remappedSeed: Record<string, Array<Record<string, unknown>>> = {};
    for (const [rawTbl, rows] of Object.entries(seedRowsByTable)) {
      const targetTbl =
        renameMap.get(rawTbl) ||
        renameMap.get(sanitizeSqlIdentifier(rawTbl, primaryTable)) ||
        ensureTablePrefix(rawTbl, codeName, "items");
      remappedSeed[targetTbl] = rows;
    }
    nextSeedRows = remappedSeed;
  }

  return {
    uiSchema: { ...uiSchema, tabs: normalizedTabs, kpis: normalizedKpis },
    seedRowsByTable: nextSeedRows,
  };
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

function normalizeSqlDate(val: unknown): string | null {
  const raw = String(val ?? "").trim();
  if (!raw) return null;

  const isValidCalendarDate = (year: number, month: number, day: number): string | null => {
    if (month < 1 || month > 12 || day < 1 || day > 31) return null;
    const dt = new Date(Date.UTC(year, month - 1, day));
    if (
      dt.getUTCFullYear() !== year ||
      dt.getUTCMonth() + 1 !== month ||
      dt.getUTCDate() !== day
    ) {
      return null;
    }
    const mm = String(month).padStart(2, "0");
    const dd = String(day).padStart(2, "0");
    return `${String(year).padStart(4, "0")}-${mm}-${dd}`;
  };

  const isoMatch = raw.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T\s].*)?$/);
  if (isoMatch) {
    return isValidCalendarDate(Number(isoMatch[1]), Number(isoMatch[2]), Number(isoMatch[3]));
  }

  const dmyMatch = raw.match(/^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$/);
  if (dmyMatch) {
    return isValidCalendarDate(Number(dmyMatch[3]), Number(dmyMatch[2]), Number(dmyMatch[1]));
  }

  return null;
}

function sqlLiteral(val: unknown, type: StudioFieldType): string {
  if (val === undefined || val === null || val === "") {
    return type === "number" ? "0" : "NULL";
  }
  if (type === "number") {
    const n = Number(val);
    return Number.isFinite(n) ? String(n) : "0";
  }
  if (type === "date") {
    const iso = normalizeSqlDate(val);
    return iso ? `'${iso}'` : "NULL";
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

function escapeYamlDoubleQuoted(val: string): string {
  return val.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
}

function buildProcessAndSlaYaml(codeName: string, uiSchema: StudioUISchema): string {
  const prefix = prefixFromCode(codeName);
  const managerRole = `${prefix}_manager`;
  const pendingBucket = new Set(["PENDING", "PENDING_APPROVAL", "DRAFT", "NEW", "QUEUED"]);
  const doneBucket = new Set([
    "COMPLETED",
    "APPROVED",
    "DONE",
    "RESOLVED",
    "CLOSED",
    "PAID",
    "RETURNED",
  ]);
  const archiveBucket = new Set([
    "ARCHIVED",
    "REJECTED",
    "CANCELLED",
    "CANCELED",
    "INACTIVE",
    "EXPIRED",
    "SUSPENDED",
  ]);

  const seenTables = new Set<string>();
  const pendingTables: string[] = [];
  const entityLines: string[] = [];
  const entityTables: string[] = [];

  uiSchema.tabs.forEach((tab, idx) => {
    const tbl = ensureTablePrefix(tab.table, codeName, `tbl_${idx + 1}`);
    if (seenTables.has(tbl)) return;
    seenTables.add(tbl);
    entityTables.push(tbl);

    const statusField = sanitizeSqlIdentifier(tab.status_field || "status", "status");
    const statusLabels = new Map<string, string>();
    const states: string[] = [];
    for (const st of tab.statuses || DEFAULT_STATUSES) {
      const val = String(st.value || "").trim();
      if (!val || statusLabels.has(val)) continue;
      states.push(val);
      statusLabels.set(val, String(st.label || val).trim() || val);
    }
    if (states.length === 0) {
      for (const st of DEFAULT_STATUSES) {
        states.push(st.value);
        statusLabels.set(st.value, st.label);
      }
    }

    const initialState = states.includes("PENDING") ? "PENDING" : states[0];

    const requiredFields: string[] = [];
    const colLabels = new Map<string, string>();
    const allColKeys: string[] = [];
    for (const col of tab.columns || []) {
      const key = sanitizeSqlIdentifier(col.key, "field_col");
      if (!key || key === statusField) continue;
      allColKeys.push(key);
      colLabels.set(key, String(col.label || key).trim() || key);
      if (col.required && !requiredFields.includes(key)) {
        requiredFields.push(key);
      }
    }
    if (requiredFields.length === 0 && allColKeys.includes("name")) {
      requiredFields.push("name");
    }
    const reqLabelText = requiredFields.map((k) => colLabels.get(k) || k).join(", ");

    const pendingStates = states.filter((s) => pendingBucket.has(s.toUpperCase()));
    const doneStates = states.filter((s) => doneBucket.has(s.toUpperCase()));
    const archiveStates = states.filter((s) => archiveBucket.has(s.toUpperCase()));
    const activeStates = states.filter(
      (s) => !pendingStates.includes(s) && !doneStates.includes(s) && !archiveStates.includes(s)
    );

    if (pendingStates.length > 0) {
      pendingTables.push(tbl);
    }

    interface TransitionSpec {
      from: string;
      to: string;
      requiredFields: string[];
      allowedRoles: string[];
      errorMessage: string | null;
    }
    const trMap = new Map<string, TransitionSpec>();
    const addTransition = (
      fromSt: string,
      toSt: string,
      enforceRequired: boolean,
      allowedRoles: string[] = []
    ) => {
      if (!fromSt || !toSt || fromSt === toSt) return;
      const mapKey = `${fromSt}->${toSt}`;
      if (trMap.has(mapKey)) return;
      const reqList = enforceRequired ? [...requiredFields] : [];
      const toLabel = statusLabels.get(toSt) || toSt;
      let errMsg: string | null = null;
      if (reqList.length > 0) {
        errMsg = `Vui lòng điền đầy đủ thông tin bắt buộc (${reqLabelText}) trước khi chuyển sang trạng thái '${toLabel}'.`;
      } else if (allowedRoles.length > 0) {
        errMsg = `Chỉ quản trị viên phân hệ (${allowedRoles.join(", ")}) mới được phép chuyển sang trạng thái '${toLabel}'.`;
      }
      trMap.set(mapKey, {
        from: fromSt,
        to: toSt,
        requiredFields: reqList,
        allowedRoles: [...allowedRoles],
        errorMessage: errMsg,
      });
    };

    for (const pSt of pendingStates) {
      for (const aSt of activeStates) addTransition(pSt, aSt, true);
      for (const dSt of doneStates) addTransition(pSt, dSt, true, [managerRole]);
      for (const arSt of archiveStates) addTransition(pSt, arSt, false, [managerRole]);
    }
    for (const aSt of activeStates) {
      for (const dSt of doneStates) addTransition(aSt, dSt, true);
      for (const pSt of pendingStates) addTransition(aSt, pSt, false);
      for (const arSt of archiveStates) addTransition(aSt, arSt, true, [managerRole]);
    }
    for (const dSt of doneStates) {
      for (const arSt of archiveStates) addTransition(dSt, arSt, false, [managerRole]);
    }
    const reopenTarget = activeStates[0] || pendingStates[0] || states[0];
    for (const arSt of archiveStates) {
      addTransition(arSt, reopenTarget, true, [managerRole]);
    }
    if (archiveStates.length === 0) {
      for (const dSt of doneStates) {
        addTransition(dSt, reopenTarget, true, [managerRole]);
      }
    }
    if (trMap.size === 0 && states.length >= 2) {
      for (let i = 0; i < states.length - 1; i += 1) {
        addTransition(states[i], states[i + 1], true);
      }
      addTransition(states[states.length - 1], states[0], true, [managerRole]);
    }

    entityLines.push(`    - table: "${tbl}"`);
    entityLines.push(`      status_field: "${statusField}"`);
    entityLines.push(`      initial_state: "${initialState}"`);
    entityLines.push(`      states:`);
    for (const s of states) {
      entityLines.push(`        - "${escapeYamlDoubleQuoted(s)}"`);
    }
    entityLines.push(`      transitions:`);
    for (const tr of Array.from(trMap.values())) {
      entityLines.push(`        - from: "${escapeYamlDoubleQuoted(tr.from)}"`);
      entityLines.push(`          to: "${escapeYamlDoubleQuoted(tr.to)}"`);
      if (tr.requiredFields.length > 0) {
        entityLines.push(`          required_fields:`);
        for (const f of tr.requiredFields) {
          entityLines.push(`            - "${escapeYamlDoubleQuoted(f)}"`);
        }
      }
      if (tr.requiredFields.length > 0 || tr.allowedRoles.length > 0) {
        entityLines.push(`          guard:`);
        if (tr.requiredFields.length > 0) {
          entityLines.push(`            required_fields:`);
          for (const f of tr.requiredFields) {
            entityLines.push(`              - "${escapeYamlDoubleQuoted(f)}"`);
          }
        }
        if (tr.allowedRoles.length > 0) {
          entityLines.push(`            allowed_roles:`);
          for (const r of tr.allowedRoles) {
            entityLines.push(`              - "${escapeYamlDoubleQuoted(r)}"`);
          }
        }
        if (tr.errorMessage) {
          entityLines.push(`            error_message: "${escapeYamlDoubleQuoted(tr.errorMessage)}"`);
        }
      }
    }
  });

  const slaLines: string[] = ["sla:", "  business_hours_only: true", "  rules:"];
  if (entityTables.length > 0) {
    const primaryTbl = entityTables[0];
    slaLines.push(`    - table: "${primaryTbl}"`);
    slaLines.push(`      response_hours: 4`);
    slaLines.push(`      resolve_hours: 24`);
    slaLines.push(`      escalate_to_role: "${managerRole}"`);
    slaLines.push(`      warning_threshold_pct: 80`);
    const secondaryPending = pendingTables.find((t) => t !== primaryTbl);
    if (secondaryPending) {
      slaLines.push(`    - table: "${secondaryPending}"`);
      slaLines.push(`      response_hours: 4`);
      slaLines.push(`      resolve_hours: 24`);
      slaLines.push(`      escalate_to_role: "${managerRole}"`);
      slaLines.push(`      warning_threshold_pct: 80`);
    }
  }

  return `process:\n  entities:\n${entityLines.join("\n")}\n\n${slaLines.join("\n")}`;
}

export function buildStudioWorkflowsPreview(
  codeName: string,
  displayName: string,
  uiSchema: StudioUISchema
): StudioWorkflowSummary[] {
  const prefix = prefixFromCode(codeName);
  const workflows: StudioWorkflowSummary[] = [];
  const usedSlugs = new Set<string>();
  const license =
    "Copyright (c) 2026 CuongKenn & ICTU Team | SPDX-License-Identifier: AGPL-3.0-or-later";

  uiSchema.tabs.forEach((tab, idx) => {
    let tabSlug = (tab.id || `tab_${idx + 1}`).toLowerCase().replace(/[^a-z0-9_]+/g, "_").replace(/^_+|_+$/g, "") || `tab_${idx + 1}`;
    if (usedSlugs.has(tabSlug)) {
      tabSlug = `${tabSlug}_${idx + 1}`;
    }
    usedSlugs.add(tabSlug);

    const table = sanitizeSqlIdentifier(tab.table, `${prefix}_items`);
    const singular = tab.singular || tab.label;
    const cols = tab.columns.map((c) => sanitizeSqlIdentifier(c.key, "name"));
    const readHook = `${codeName}-${tabSlug.replace(/_/g, "-")}-read`;
    const createHook =
      idx === 0 && table.endsWith("_items")
        ? `${codeName}-items-sync`
        : `${codeName}-${tabSlug.replace(/_/g, "-")}-create`;

    const readJson = {
      _license: license,
      name: `${displayName} - Tra cứu ${tab.label}`,
      nodes: [
        { name: "Webhook", type: "n8n-nodes-base.webhook", parameters: { httpMethod: "POST", path: readHook, responseMode: "lastNode" } },
        { name: "Query Records", type: "n8n-nodes-base.postgres", parameters: { operation: "executeQuery", query: `SELECT id, ${cols.join(", ")}, created_at FROM {{TENANT_SCHEMA}}.${table} ORDER BY created_at DESC LIMIT 50;` } },
        { name: "Format Markdown", type: "n8n-nodes-base.code" },
      ],
      connections: {
        Webhook: { main: [[{ node: "Query Records", type: "main", index: 0 }]] },
        "Query Records": { main: [[{ node: "Format Markdown", type: "main", index: 0 }]] },
      },
    };
    workflows.push({
      id: `wf_${prefix}_${tabSlug}_read`,
      file: `workflows/${tabSlug}_read.json`,
      name: `${displayName} - Tra cứu ${tab.label}`,
      description: `Đọc, tìm kiếm và liệt kê danh sách ${tab.label} từ bảng ${table}.`,
      trigger: "webhook",
      webhook_path: readHook,
      nodeCount: 3,
      nodeFlow: ["Webhook POST", `Postgres SELECT (${table})`, "Code Markdown"],
      jsonContent: JSON.stringify(readJson, null, 2),
    });

    const createJson = {
      _license: license,
      name: `${displayName} - Tạo mới ${tab.label}`,
      nodes: [
        { name: "Webhook", type: "n8n-nodes-base.webhook", parameters: { httpMethod: "POST", path: createHook, responseMode: "lastNode" } },
        { name: "Insert Record", type: "n8n-nodes-base.postgres", parameters: { operation: "executeQuery", query: `INSERT INTO {{TENANT_SCHEMA}}.${table} (...) VALUES (...) RETURNING *;` } },
        { name: "Notify Mattermost", type: "n8n-nodes-base.mattermost", continueOnFail: true },
        { name: "Respond Result", type: "n8n-nodes-base.code" },
      ],
      connections: {
        Webhook: { main: [[{ node: "Insert Record", type: "main", index: 0 }]] },
        "Insert Record": { main: [[{ node: "Notify Mattermost", type: "main", index: 0 }]] },
        "Notify Mattermost": { main: [[{ node: "Respond Result", type: "main", index: 0 }]] },
      },
    };
    workflows.push({
      id: `wf_${prefix}_${tabSlug}_create`,
      file: `workflows/${tabSlug}_create.json`,
      name: `${displayName} - Tạo mới ${tab.label}`,
      description: `Thêm mới một bản ghi ${singular} vào bảng ${table} và gửi thông báo Mattermost.`,
      trigger: "webhook",
      webhook_path: createHook,
      nodeCount: 4,
      nodeFlow: ["Webhook POST", `Postgres INSERT (${table})`, "Mattermost Alert", "Code JSON"],
      jsonContent: JSON.stringify(createJson, null, 2),
    });
  });

  const primaryTab = uiSchema.tabs[0];
  if (primaryTab) {
    const table = sanitizeSqlIdentifier(primaryTab.table, `${prefix}_items`);
    const statusField = primaryTab.status_field || "status";
    const statusHook = `${codeName}-status-update`;
    const statusJson = {
      _license: license,
      name: `${displayName} - Phê duyệt & Cập nhật trạng thái`,
      nodes: [
        { name: "Webhook", type: "n8n-nodes-base.webhook", parameters: { httpMethod: "POST", path: statusHook } },
        { name: "Update Status", type: "n8n-nodes-base.postgres", parameters: { operation: "executeQuery", query: `UPDATE {{TENANT_SCHEMA}}.${table} SET ${statusField} = $2 WHERE ... RETURNING *;` } },
        { name: "Record Found?", type: "n8n-nodes-base.if" },
        { name: "Notify Mattermost", type: "n8n-nodes-base.mattermost", continueOnFail: true },
        { name: "Respond Updated", type: "n8n-nodes-base.code" },
        { name: "Respond Not Found", type: "n8n-nodes-base.code" },
      ],
    };
    workflows.push({
      id: `wf_${prefix}_status_update`,
      file: "workflows/status_update.json",
      name: `${displayName} - Phê duyệt & Cập nhật trạng thái`,
      description: `Phê duyệt hoặc chuyển trạng thái bản ghi trong bảng ${table}.`,
      trigger: "webhook",
      webhook_path: statusHook,
      nodeCount: 6,
      nodeFlow: ["Webhook POST", "Postgres UPDATE", "IF Found?", "Mattermost", "Code Respond"],
      jsonContent: JSON.stringify(statusJson, null, 2),
    });

    const cronJson = {
      _license: license,
      name: `${displayName} - Cảnh báo tồn đọng định kỳ`,
      nodes: [
        { name: "Schedule - Daily 08:00", type: "n8n-nodes-base.scheduleTrigger", parameters: { rule: { interval: [{ field: "cronExpression", expression: "0 8 * * 1-5" }] } } },
        { name: "Query Pending Records", type: "n8n-nodes-base.postgres", parameters: { operation: "executeQuery", query: `SELECT id, name FROM {{TENANT_SCHEMA}}.${table} WHERE ${statusField} = 'PENDING' LIMIT 20;` } },
        { name: "Has Pending?", type: "n8n-nodes-base.if" },
        { name: "Alert Mattermost", type: "n8n-nodes-base.mattermost", continueOnFail: true },
      ],
    };
    workflows.push({
      id: `wf_${prefix}_pending_alert`,
      file: "workflows/pending_alert.json",
      name: `${displayName} - Cảnh báo tồn đọng định kỳ`,
      description: `Tự động kiểm tra mục PENDING trong ${primaryTab.label} lúc 08:00 ngày làm việc.`,
      trigger: "cron",
      cron_expression: "0 8 * * 1-5",
      nodeCount: 4,
      nodeFlow: ["Schedule 08:00", "Postgres SELECT PENDING", "IF > 0", "Mattermost Alert"],
      jsonContent: JSON.stringify(cronJson, null, 2),
    });
  }

  return workflows;
}

export function rebuildArtifactsFromUiSchema(
  codeName: string,
  uiSchema: StudioUISchema,
  seedRowsByTable?: Record<string, Array<Record<string, unknown>>>,
  reviewed = false,
  category = "Operations"
): { manifestYaml: string; seedSql: string; workflows: StudioWorkflowSummary[] } {
  const normalizedInput = normalizeUiSchemaTables(codeName, uiSchema, seedRowsByTable);
  const effectiveUi = normalizedInput.uiSchema;
  const effectiveSeed = normalizedInput.seedRowsByTable;

  const displayName = effectiveUi.display_name.trim() || "Phân hệ Tùy chỉnh";
  const safeCategory = category.trim() || "Operations";
  const description =
    effectiveUi.description.trim() ||
    `Phân hệ ${displayName} đồng bộ dữ liệu theo chuẩn Proteus OS.`;
  const safeYamlDisplayName = displayName.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
  const prefix = prefixFromCode(codeName);
  const entityType = deriveEntityType(codeName);

  const tableCols = new Map<string, StudioColumn[]>();
  for (const tab of effectiveUi.tabs) {
    const tbl = ensureTablePrefix(tab.table, codeName, "items");
    const existing = tableCols.get(tbl) ?? [];
    const seen = new Set(existing.map((c) => c.key));
    for (const col of tab.columns) {
      let cleanKey = sanitizeSqlIdentifier(col.key, "field_col");
      if (seen.has(cleanKey)) {
        if (cleanKey === "name" || cleanKey === "status") {
          continue;
        }
        let suffix = 2;
        while (seen.has(`${cleanKey}_${suffix}`)) {
          suffix += 1;
        }
        cleanKey = sanitizeSqlIdentifier(`${cleanKey}_${suffix}`, `${cleanKey}_${suffix}`);
      }
      seen.add(cleanKey);
      existing.push({ ...col, key: cleanKey });
    }
    tableCols.set(tbl, existing);
  }

  const tables = Array.from(tableCols.keys());
  const primaryTable = tables[0] || `${prefix}_items`;
  const primaryCols = tableCols.get(primaryTable) || [];

  const safeNgsiCols = primaryCols.filter(
    (c) => !PROHIBITED_NGSI_COLUMNS.has(c.key)
  );
  const ngsiAttributesList =
    safeNgsiCols.length > 0
      ? safeNgsiCols.slice(0, 5)
      : [{ key: "name", label: "Tên gọi", type: "text" as const, required: true }];
  const ngsiAttributesYaml = ngsiAttributesList
    .map(
      (c) => `        - column: "${c.key}"
          target: "${c.key}"
          type: "Property"`
    )
    .join("\n");

  const workflows = buildStudioWorkflowsPreview(codeName, displayName, effectiveUi);
  const workflowsYaml = workflows
    .map((wf) => {
      const safeWfName = wf.name.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
      const safeWfDesc = wf.description.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
      const extraLine =
        wf.trigger === "cron"
          ? `    cron_expression: "${wf.cron_expression || "0 8 * * 1-5"}"`
          : `    webhook_path: "${wf.webhook_path || `${codeName}-items-sync`}"`;
      return `  - id: "${wf.id}"
    file: "${wf.file}"
    name: "${safeWfName}"
    description: "${safeWfDesc}"
    trigger: "${wf.trigger}"
${extraLine}`;
    })
    .join("\n");

  const processAndSlaYaml = buildProcessAndSlaYaml(codeName, effectiveUi);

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
category: "${safeCategory}"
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
${workflowsYaml}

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

${processAndSlaYaml}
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

    let rows = effectiveSeed?.[tbl] ?? [];
    if (rows.length === 0) {
      const matchingTab = effectiveUi.tabs.find((t) => ensureTablePrefix(t.table, codeName, "items") === tbl);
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
    workflows,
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
  overrideUiSchema?: StudioUISchema,
  category = "Operations",
  overrideSeedRows?: Record<string, Array<Record<string, unknown>>>
): SynthesizedBlueprint {
  const displayName = pluginTitle.trim() || "Quản lý Thiết bị Phòng Lab";
  const codeName = overrideCodeName || slugifyPluginCode(displayName);
  const cleanDesc =
    businessDesc.trim() ||
    `Phân hệ ${displayName} quản lý danh mục, trạng thái vận hành và luồng phê duyệt tự động.`;

  const preset = domainPreset(displayName, cleanDesc, codeName);
  const normalized = normalizeUiSchemaTables(
    codeName,
    overrideUiSchema || preset.uiSchema,
    overrideSeedRows || preset.seedRows
  );
  const uiSchema = normalized.uiSchema;
  const effectiveSeedRows = normalized.seedRowsByTable;
  const { manifestYaml, seedSql, workflows } = rebuildArtifactsFromUiSchema(
    codeName,
    uiSchema,
    effectiveSeedRows,
    false,
    category
  );

  return {
    codeName,
    displayName,
    description: cleanDesc,
    category,
    statusMessage:
      customMessage ||
      `Đã tổng hợp Blueprint '${codeName}' (${uiSchema.tabs.length} tab & ${workflows.length} n8n workflows). Tinh chỉnh giao diện hoặc xác nhận kiểm duyệt (#689) để xuất bản.`,
    sourceMode,
    manifestYaml,
    seedSql,
    seedRows: effectiveSeedRows,
    uiSchema,
    workflows,
  };
}
