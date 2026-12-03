// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * Tiện ích Poka-Yoke Interactive UX cho Frontend:
 * - Lọc chỉ các trạng thái đích hợp lệ từ trạng thái hiện tại
 * - Tổng hợp trường bắt buộc (*) và ràng buộc liên bảng (no_open_children)
 */

export interface ChildGuardSpec {
  table: string;
  foreign_key: string;
  status_field?: string;
  closed_states: string[];
}

export interface ProcessTransitionGuardSpec {
  required_fields?: string[];
  non_empty_fields?: string[];
  allowed_roles?: string[];
  no_open_children?: ChildGuardSpec[];
  error_message?: string | null;
}

export interface ProcessTransitionSpec {
  from: string;
  to: string;
  action?: string | null;
  required_fields?: string[];
  guard?: ProcessTransitionGuardSpec | null;
}

export interface ProcessEntitySpec {
  table: string;
  status_field?: string;
  states: string[];
  initial_state?: string | null;
  transitions: ProcessTransitionSpec[];
}

export interface SLARuleSpec {
  table?: string | null;
  priority?: string | null;
  response_hours?: number | null;
  resolve_hours: number;
  escalate_to_role?: string | null;
  warning_threshold_pct?: number;
}

export interface PluginProcessResponse {
  plugin: string;
  version: string;
  process: {
    entities: ProcessEntitySpec[];
  } | null;
  sla: {
    business_hours_only?: boolean;
    rules: SLARuleSpec[];
  } | null;
}

export interface OpenChildrenViolation {
  table: string;
  openCount: number;
  closedStates: string[];
}

export interface TransitionEvaluation {
  valid: boolean;
  transitionAllowed: boolean;
  requiredFields: string[];
  missingFields: string[];
  allowedRoles: string[];
  openChildrenViolations: OpenChildrenViolation[];
  errorMessage: string | null;
}

function isBlankValue(value: unknown): boolean {
  if (value === null || value === undefined) return true;
  if (typeof value === "string") return value.trim() === "";
  if (Array.isArray(value)) return value.length === 0;
  return false;
}

/** Trả danh sách trạng thái đích hợp lệ khi đang đứng ở `currentState`. */
export function getValidTargetStates(
  entity: ProcessEntitySpec | null | undefined,
  currentState: string | null | undefined
): string[] {
  if (!entity) return [];
  const curr = (currentState || entity.initial_state || "").trim();
  const seen = new Set<string>();
  const targets: string[] = [];
  for (const tr of entity.transitions || []) {
    if (tr.from === "*" || (curr && tr.from === curr)) {
      if (!seen.has(tr.to)) {
        seen.add(tr.to);
        targets.push(tr.to);
      }
    }
  }
  return targets;
}

/** Tìm luật transition phù hợp nhất (ưu tiên khớp `from` chính xác trước `*`). */
export function findTransition(
  entity: ProcessEntitySpec | null | undefined,
  currentState: string | null | undefined,
  targetState: string | null | undefined
): ProcessTransitionSpec | null {
  if (!entity || !targetState) return null;
  const curr = (currentState || entity.initial_state || "").trim();
  const target = targetState.trim();
  const candidates = (entity.transitions || []).filter((t) => t.to === target);
  if (curr) {
    const exact = candidates.find((t) => t.from === curr);
    if (exact) return exact;
  }
  return candidates.find((t) => t.from === "*") || null;
}

/** Tổng hợp đầy đủ các trường bắt buộc (*) khi thực hiện transition. */
export function getTransitionRequiredFields(
  transition: ProcessTransitionSpec | null | undefined
): string[] {
  if (!transition) return [];
  const all = [
    ...(transition.required_fields || []),
    ...(transition.guard?.required_fields || []),
    ...(transition.guard?.non_empty_fields || []),
  ];
  return Array.from(new Set(all.filter(Boolean)));
}

/** Đánh giá form trực tiếp trên trình duyệt trước khi cho phép nhấn Lưu. */
export function evaluateTransitionForm(
  entity: ProcessEntitySpec | null | undefined,
  currentState: string | null | undefined,
  targetState: string | null | undefined,
  recordValues: Record<string, unknown>,
  openChildrenCounts: Record<string, number> = {}
): TransitionEvaluation {
  if (!entity || !targetState || currentState === targetState) {
    return {
      valid: true,
      transitionAllowed: true,
      requiredFields: [],
      missingFields: [],
      allowedRoles: [],
      openChildrenViolations: [],
      errorMessage: null,
    };
  }

  const transition = findTransition(entity, currentState, targetState);
  if (!transition) {
    return {
      valid: false,
      transitionAllowed: false,
      requiredFields: [],
      missingFields: [],
      allowedRoles: [],
      openChildrenViolations: [],
      errorMessage: `Không thể chuyển từ '${currentState || "UNKNOWN"}' sang '${targetState}'.`,
    };
  }

  const requiredFields = getTransitionRequiredFields(transition);
  const missingFields = requiredFields.filter((f) => isBlankValue(recordValues[f]));
  const openChildrenViolations: OpenChildrenViolation[] = [];
  for (const cg of transition.guard?.no_open_children || []) {
    const cnt = Number(openChildrenCounts[cg.table] ?? 0);
    if (cnt > 0) {
      openChildrenViolations.push({
        table: cg.table,
        openCount: cnt,
        closedStates: cg.closed_states || [],
      });
    }
  }

  const valid = missingFields.length === 0 && openChildrenViolations.length === 0;
  return {
    valid,
    transitionAllowed: true,
    requiredFields,
    missingFields,
    allowedRoles: transition.guard?.allowed_roles || [],
    openChildrenViolations,
    errorMessage: !valid ? transition.guard?.error_message || null : null,
  };
}
