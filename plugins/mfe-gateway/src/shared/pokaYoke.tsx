// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Shared Poka-Yoke Interactive UX library cho toàn bộ 9/9 MFE Plugins (#939):
// - Tự fetch đặc tả `process` từ GET /v1/plugins/{code}/process (fallback offline/DEMO)
// - Lọc chỉ các trạng thái đích hợp lệ từ trạng thái hiện tại
// - Gắn dấu (*) cho trường bắt buộc của transition đang chọn
// - Gọi live guard-preview khi có recordId + mode='live'
// - Hiển thị PokaYokeAlert và khóa nút Xác nhận cho tới khi đủ điều kiện

import React, { useEffect, useMemo, useState } from 'react';

export interface ChildGuardSpec {
  table: string;
  foreign_key?: string;
  status_field?: string;
  closed_states: string[];
}

export interface ProcessTransitionGuard {
  required_fields?: string[];
  non_empty_fields?: string[];
  allowed_roles?: string[];
  no_open_children?: ChildGuardSpec[];
  error_message?: string | null;
}

export interface ProcessTransitionRule {
  from: string;
  to: string;
  action?: string | null;
  required_fields?: string[];
  guard?: ProcessTransitionGuard | null;
}

export interface FieldConfig {
  label: string;
  placeholder?: string;
  type?: 'text' | 'number' | 'date' | 'datetime-local';
  readOnly?: boolean;
}

export interface PokaYokeEvaluation {
  valid: boolean;
  transitionAllowed: boolean;
  requiredFields: string[];
  missingFields: string[];
  errorMessage: string | null;
}

const processCache = new Map<string, ProcessTransitionRule[]>();

export function usePokaYokeProcess(
  pluginCode: string,
  table: string,
  fallbackTransitions: ProcessTransitionRule[],
  bffBaseUrl = '/api/proxy',
): ProcessTransitionRule[] {
  const cacheKey = `${pluginCode}:${table}`;
  const [transitions, setTransitions] = useState<ProcessTransitionRule[]>(
    () => processCache.get(cacheKey) ?? fallbackTransitions,
  );

  useEffect(() => {
    if (processCache.has(cacheKey)) {
      setTransitions(processCache.get(cacheKey)!);
      return;
    }
    let active = true;
    fetch(`${bffBaseUrl}/v1/plugins/${pluginCode}/process`, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!active || !data?.process?.entities) return;
        const ent = data.process.entities.find((e: { table: string }) => e.table === table);
        if (ent?.transitions?.length) {
          processCache.set(cacheKey, ent.transitions);
          setTransitions(ent.transitions);
        }
      })
      .catch(() => {
        /* fallback dùng fallbackTransitions khi DEMO/offline */
      });
    return () => {
      active = false;
    };
  }, [cacheKey, pluginCode, table, bffBaseUrl]);

  return transitions;
}

export function getValidTargetStates(
  transitions: ProcessTransitionRule[],
  currentState: string,
): string[] {
  const seen = new Set<string>();
  const targets: string[] = [];
  for (const tr of transitions) {
    if (tr.to === currentState) continue;
    if (tr.from === '*' || tr.from === currentState) {
      if (!seen.has(tr.to)) {
        seen.add(tr.to);
        targets.push(tr.to);
      }
    }
  }
  return targets;
}

export function findActiveTransition(
  transitions: ProcessTransitionRule[],
  currentState: string,
  targetState: string,
): ProcessTransitionRule | undefined {
  return (
    transitions.find((t) => t.from === currentState && t.to === targetState) ||
    transitions.find((t) => t.from === '*' && t.to === targetState)
  );
}

function isBlankValue(val: unknown): boolean {
  if (val === null || val === undefined) return true;
  if (typeof val === 'number') return Number.isNaN(val) || val <= 0;
  if (typeof val === 'string') return val.trim() === '';
  if (Array.isArray(val)) return val.length === 0;
  return false;
}

export function evaluatePokaYoke(
  transitions: ProcessTransitionRule[],
  currentState: string,
  targetState: string,
  values: Record<string, unknown>,
): PokaYokeEvaluation {
  if (!targetState || targetState === currentState) {
    return {
      valid: true,
      transitionAllowed: true,
      requiredFields: [],
      missingFields: [],
      errorMessage: null,
    };
  }

  const tr = findActiveTransition(transitions, currentState, targetState);
  if (!tr) {
    return {
      valid: false,
      transitionAllowed: false,
      requiredFields: [],
      missingFields: [],
      errorMessage: `Chuyển trạng thái '${currentState}' → '${targetState}' không được phép.`,
    };
  }

  const requiredFields = Array.from(
    new Set([
      ...(tr.required_fields ?? []),
      ...(tr.guard?.required_fields ?? []),
      ...(tr.guard?.non_empty_fields ?? []),
    ]),
  );

  const missingFields = requiredFields.filter((f) => isBlankValue(values[f]));
  return {
    valid: missingFields.length === 0,
    transitionAllowed: true,
    requiredFields,
    missingFields,
    errorMessage: missingFields.length > 0 ? tr.guard?.error_message ?? null : null,
  };
}

export function RequiredMark({ required }: { required?: boolean }) {
  if (!required) return null;
  return <span style={{ color: 'var(--mfe-danger)' }}> *</span>;
}

export function PokaYokeAlert({
  missingFields,
  fieldLabels,
  errorMessage,
  openChildrenWarning,
}: {
  missingFields: string[];
  fieldLabels?: Record<string, string>;
  errorMessage?: string | null;
  openChildrenWarning?: string | null;
}) {
  if (missingFields.length === 0 && !openChildrenWarning && !errorMessage) return null;
  const readableMissing = missingFields.map((f) => fieldLabels?.[f] ?? f);
  return (
    <div
      role="alert"
      style={{
        background: 'rgba(239, 68, 68, 0.08)',
        border: '1px solid var(--mfe-danger)',
        color: 'var(--mfe-danger)',
        borderRadius: 8,
        padding: '.6rem .75rem',
        fontSize: '.8rem',
        lineHeight: 1.45,
      }}
    >
      <strong>Rào chắn Poka-Yoke:</strong>
      {openChildrenWarning && <div>{openChildrenWarning}</div>}
      {readableMissing.length > 0 && (
        <div>Thiếu trường bắt buộc: {readableMissing.join(', ')}.</div>
      )}
      {errorMessage && <div style={{ marginTop: '.2rem', opacity: 0.92 }}>{errorMessage}</div>}
    </div>
  );
}

export function PokaYokeTransitionModal(props: {
  title: string;
  pluginCode: string;
  table: string;
  recordId?: string;
  mode?: 'live' | 'demo' | null;
  bffBaseUrl?: string;
  currentState: string;
  initialTargetState?: string;
  transitions: ProcessTransitionRule[];
  stateLabels?: Record<string, string>;
  initialValues?: Record<string, unknown>;
  fieldConfigs: Record<string, FieldConfig>;
  openChildrenCount?: number;
  confirmLabel?: string;
  onClose: () => void;
  onConfirm: (targetState: string, values: Record<string, string>) => Promise<void> | void;
}) {
  const validTargets = useMemo(
    () => getValidTargetStates(props.transitions, props.currentState),
    [props.transitions, props.currentState],
  );

  const defaultTarget =
    props.initialTargetState && validTargets.includes(props.initialTargetState)
      ? props.initialTargetState
      : validTargets[0] ?? props.currentState;

  const [targetState, setTargetState] = useState<string>(defaultTarget);
  const [values, setValues] = useState<Record<string, string>>(() => {
    const out: Record<string, string> = {};
    for (const key of Object.keys(props.fieldConfigs)) {
      const raw = props.initialValues?.[key];
      out[key] = raw === null || raw === undefined ? '' : String(raw);
    }
    return out;
  });
  const [saving, setSaving] = useState(false);
  const [serverBlockedReason, setServerBlockedReason] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') props.onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [props]);

  useEffect(() => {
    if (
      props.mode !== 'live' ||
      !props.recordId ||
      !targetState ||
      targetState === props.currentState
    ) {
      setServerBlockedReason(null);
      return;
    }
    let active = true;
    const base = props.bffBaseUrl ?? '/api/proxy';
    fetch(
      `${base}/v1/plugins/${props.pluginCode}/records/${props.table}/${props.recordId}/guard-preview?target_state=${encodeURIComponent(targetState)}`,
      { credentials: 'include' },
    )
      .then((r) => (r.ok ? r.json() : null))
      .then((preview) => {
        if (!active || !preview) return;
        const childrenList = Array.isArray(preview.open_children)
          ? preview.open_children
          : Array.isArray(preview.open_children_violations)
            ? preview.open_children_violations
            : [];
        const openChild = childrenList.find(
          (c: { open_count?: number }) => Number(c?.open_count ?? 0) > 0,
        );
        if (preview.transition_allowed === false) {
          setServerBlockedReason(
            preview.error_message ||
              `Không cho phép chuyển trạng thái sang '${targetState}'.`,
          );
        } else if (preview.role_allowed === false) {
          const allowedRoles =
            Array.isArray(preview.allowed_roles) && preview.allowed_roles.length > 0
              ? ` (${preview.allowed_roles.join(', ')})`
              : '';
          setServerBlockedReason(
            preview.error_message ||
              `Bạn không có quyền thực hiện chuyển trạng thái này${allowedRoles}.`,
          );
        } else if (openChild && openChild.open_count > 0) {
          setServerBlockedReason(
            `Còn ${openChild.open_count} bản ghi con trong '${openChild.table}' chưa đóng.`,
          );
        } else {
          setServerBlockedReason(null);
        }
      })
      .catch(() => {
        if (active) setServerBlockedReason(null);
      });
    return () => {
      active = false;
    };
  }, [
    props.mode,
    props.recordId,
    props.pluginCode,
    props.table,
    props.currentState,
    props.bffBaseUrl,
    targetState,
  ]);

  const evalRes = useMemo(() => {
    const typedValues: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(values)) {
      if (props.fieldConfigs[k]?.type === 'number') {
        typedValues[k] = Number(v);
      } else {
        typedValues[k] = v;
      }
    }
    return evaluatePokaYoke(
      props.transitions,
      props.currentState,
      targetState,
      typedValues,
    );
  }, [props.transitions, props.currentState, targetState, values, props.fieldConfigs]);

  const activeTr = findActiveTransition(
    props.transitions,
    props.currentState,
    targetState,
  );
  const openChildrenWarning =
    serverBlockedReason ||
    ((activeTr?.guard?.no_open_children?.length ?? 0) > 0 &&
    (props.openChildrenCount ?? 0) > 0
      ? `Còn ${props.openChildrenCount} mục con chưa hoàn tất.`
      : null);

  const blocked =
    !evalRes.valid ||
    Boolean(openChildrenWarning) ||
    targetState === props.currentState ||
    saving;

  const fieldLabels = useMemo(() => {
    const map: Record<string, string> = {};
    for (const [k, cfg] of Object.entries(props.fieldConfigs)) {
      map[k] = cfg.label;
    }
    return map;
  }, [props.fieldConfigs]);

  const visibleFields = useMemo(() => {
    const keys = evalRes.requiredFields.filter((f) => f in props.fieldConfigs);
    if (keys.length > 0) return keys;
    return [] as string[];
  }, [evalRes.requiredFields, props.fieldConfigs]);

  const handleConfirm = async () => {
    if (blocked) return;
    setSaving(true);
    setSubmitError(null);
    try {
      await props.onConfirm(targetState, values);
    } catch (e) {
      const msg =
        e instanceof Error
          ? e.message
          : typeof e === 'string'
            ? e
            : 'Không thể cập nhật trạng thái.';
      setSubmitError(msg || 'Không thể cập nhật trạng thái.');
    } finally {
      setSaving(false);
    }
  };

  const labelOf = (st: string) =>
    props.stateLabels?.[st] ? `${props.stateLabels[st]} (${st})` : st;

  return (
    <div
      onClick={props.onClose}
      className="mfe-modal-overlay"
      role="dialog"
      aria-modal="true"
      aria-label={props.title}
    >
      <div onClick={(e) => e.stopPropagation()} className="mfe-modal">
        <div className="mfe-modal-header">
          <h3 className="mfe-modal-title">{props.title}</h3>
          <button
            type="button"
            onClick={props.onClose}
            className="mfe-modal-close"
            aria-label="Đóng"
          >
            ✕
          </button>
        </div>

        <div className="mfe-modal-body" style={{ display: 'grid', gap: '.7rem' }}>
          <div style={{ fontSize: '.82rem', color: 'var(--mfe-muted)' }}>
            Trạng thái hiện tại:{' '}
            <strong style={{ color: 'var(--mfe-text)' }}>
              {labelOf(props.currentState)}
            </strong>
          </div>

          <label style={{ color: 'var(--mfe-muted)', fontSize: '.8rem', display: 'grid', gap: '.25rem' }}>
            <span>
              Trạng thái đích (đã lọc theo Poka-Yoke)
              <RequiredMark required />
            </span>
            <select
              className="mfe-select"
              value={targetState}
              onChange={(e) => {
                setTargetState(e.target.value);
                setSubmitError(null);
              }}
            >
              {validTargets.length === 0 ? (
                <option value={props.currentState}>
                  Không có bước chuyển tiếp hợp lệ
                </option>
              ) : (
                validTargets.map((st) => (
                  <option key={st} value={st}>
                    {labelOf(st)}
                  </option>
                ))
              )}
            </select>
          </label>

          {visibleFields.map((fieldKey) => {
            const cfg = props.fieldConfigs[fieldKey];
            const isReq = evalRes.requiredFields.includes(fieldKey);
            return (
              <label
                key={fieldKey}
                style={{
                  color: 'var(--mfe-muted)',
                  fontSize: '.8rem',
                  display: 'grid',
                  gap: '.25rem',
                }}
              >
                <span>
                  {cfg.label}
                  <RequiredMark required={isReq} />
                </span>
                <input
                  className="mfe-input"
                  type={cfg.type ?? 'text'}
                  readOnly={cfg.readOnly}
                  placeholder={cfg.placeholder ?? `Nhập ${cfg.label.toLowerCase()}...`}
                  value={values[fieldKey] ?? ''}
                  onChange={(e) => {
                    setValues((prev) => ({ ...prev, [fieldKey]: e.target.value }));
                    setSubmitError(null);
                  }}
                />
              </label>
            );
          })}

          {(!evalRes.valid || openChildrenWarning) && (
            <PokaYokeAlert
              missingFields={evalRes.missingFields}
              fieldLabels={fieldLabels}
              errorMessage={evalRes.errorMessage}
              openChildrenWarning={openChildrenWarning}
            />
          )}

          {submitError && (
            <div
              role="alert"
              style={{
                background: 'rgba(239, 68, 68, 0.08)',
                border: '1px solid var(--mfe-danger)',
                color: 'var(--mfe-danger)',
                borderRadius: 8,
                padding: '.55rem .75rem',
                fontSize: '.8rem',
                lineHeight: 1.45,
              }}
            >
              <strong>Lỗi cập nhật:</strong> {submitError}
            </div>
          )}

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '.5rem', marginTop: '.25rem' }}>
            <button type="button" className="mfe-btn" onClick={props.onClose}>
              Hủy
            </button>
            <button
              type="button"
              className="mfe-btn mfe-btn--primary"
              disabled={blocked}
              onClick={() => void handleConfirm()}
            >
              {saving ? 'Đang lưu...' : props.confirmLabel ?? 'Xác nhận chuyển trạng thái'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
