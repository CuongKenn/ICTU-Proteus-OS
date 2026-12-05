// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useState } from "react";
import { ShieldCheck, ChevronDown, ChevronUp, AlertTriangle, Clock } from "lucide-react";
import api from "@/lib/api";
import {
  getTransitionRequiredFields,
  getValidTargetStates,
  type PluginProcessResponse,
  type ProcessEntitySpec,
} from "@/lib/pokaYoke";
import { getPluginDisplayName } from "@/lib/pluginMeta";

interface PokaYokeGuideBarProps {
  pluginCode: string;
}

export const PokaYokeGuideBar: React.FC<PokaYokeGuideBarProps> = ({ pluginCode }) => {
  const [spec, setSpec] = useState<PluginProcessResponse | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [selectedTable, setSelectedTable] = useState("");
  const [selectedState, setSelectedState] = useState("");

  useEffect(() => {
    let active = true;
    api
      .get<PluginProcessResponse>(`/v1/plugins/${encodeURIComponent(pluginCode)}/process`)
      .then((res) => {
        if (!active) return;
        const data = res.data;
        if (!data?.process?.entities?.length) {
          setSpec(null);
          return;
        }
        setSpec(data);
        const firstEntity = data.process.entities[0];
        setSelectedTable(firstEntity.table);
        setSelectedState(firstEntity.initial_state || firstEntity.states[0] || "");
      })
      .catch(() => {
        if (active) setSpec(null);
      });
    return () => {
      active = false;
    };
  }, [pluginCode]);

  const activeEntity: ProcessEntitySpec | null = useMemo(() => {
    const entities = spec?.process?.entities || [];
    return entities.find((e) => e.table === selectedTable) || entities[0] || null;
  }, [spec, selectedTable]);

  const validTargets = useMemo(
    () => getValidTargetStates(activeEntity, selectedState),
    [activeEntity, selectedState]
  );

  if (!spec || !spec.process?.entities?.length) {
    return null;
  }

  const slaRules = spec.sla?.rules || [];

  return (
    <div
      data-testid="poka-yoke-guide-bar"
      className="border-b border-line bg-paper-white px-4 md:px-6 py-2.5 text-xs text-ink"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-success/10 px-2.5 py-0.5 font-semibold text-success border border-success/25">
            <ShieldCheck className="w-3.5 h-3.5" />
            Poka-Yoke Active
          </span>
          <span className="text-muted truncate">
            {spec.process.entities.length} quy trình kiểm soát trạng thái &amp;{" "}
            {slaRules.length} cam kết SLA đang bảo vệ{" "}
            <strong className="font-semibold text-ink">{getPluginDisplayName(spec.plugin)}</strong>
          </span>
        </div>

        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-line-hi bg-paper-subtle/60 px-3 py-1 font-medium text-ink hover:bg-paper-subtle cursor-pointer transition-colors"
        >
          <span>{expanded ? "Thu gọn quy tắc" : "Xem quy tắc & trường bắt buộc (*)"}</span>
          {expanded ? (
            <ChevronUp className="w-3.5 h-3.5" />
          ) : (
            <ChevronDown className="w-3.5 h-3.5" />
          )}
        </button>
      </div>

      {expanded && activeEntity && (
        <div className="mt-3 pt-3 border-t border-line grid grid-cols-1 lg:grid-cols-2 gap-3">
          <div className="space-y-2 rounded-lg border border-line bg-paper p-3">
            <div className="flex flex-wrap items-center gap-2">
              <label className="text-[11px] font-semibold text-dim">
                Bảng nghiệp vụ:
                <select
                  value={activeEntity.table}
                  onChange={(e) => {
                    const next = spec.process?.entities.find(
                      (item) => item.table === e.target.value
                    );
                    setSelectedTable(e.target.value);
                    setSelectedState(
                      next?.initial_state || next?.states[0] || ""
                    );
                  }}
                  className="ml-1.5 rounded border border-line bg-panel px-2 py-1 text-xs font-mono text-ink"
                >
                  {spec.process.entities.map((ent) => (
                    <option key={ent.table} value={ent.table}>
                      {ent.table}
                    </option>
                  ))}
                </select>
              </label>

              <label className="text-[11px] font-semibold text-dim">
                Trạng thái hiện tại:
                <select
                  value={selectedState}
                  onChange={(e) => setSelectedState(e.target.value)}
                  className="ml-1.5 rounded border border-line bg-panel px-2 py-1 text-xs font-mono text-ink"
                >
                  {activeEntity.states.map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="space-y-1.5">
              {validTargets.length === 0 ? (
                <p className="text-muted text-xs">
                  Trạng thái cuối (<code className="font-mono">{selectedState}</code>): không có
                  chuyển tiếp tiếp theo.
                </p>
              ) : (
                validTargets.map((target) => {
                  const tr =
                    activeEntity.transitions.find(
                      (t) => t.from === selectedState && t.to === target
                    ) ||
                    activeEntity.transitions.find(
                      (t) => t.from === "*" && t.to === target
                    );
                  const reqFields = getTransitionRequiredFields(tr);
                  const childGuards = tr?.guard?.no_open_children || [];
                  return (
                    <div
                      key={target}
                      className="rounded-md border border-line-soft bg-panel p-2 space-y-1"
                    >
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono font-semibold text-accent">
                          {selectedState} → {target}
                        </span>
                        {tr?.guard?.allowed_roles?.length ? (
                          <span className="rounded bg-primary/10 px-1.5 py-0.5 text-[10px] text-primary">
                            Role: {tr.guard.allowed_roles.join(", ")}
                          </span>
                        ) : null}
                      </div>
                      {reqFields.length > 0 && (
                        <div className="text-[11px] text-ink">
                          Bắt buộc điền (*):{" "}
                          {reqFields.map((field) => (
                            <span
                              key={field}
                              className="mr-1.5 inline-block rounded bg-warning/10 px-1.5 py-0.5 font-mono text-warning border border-warning/30"
                            >
                              {field}*
                            </span>
                          ))}
                        </div>
                      )}
                      {childGuards.map((cg) => (
                        <div
                          key={`${cg.table}-${cg.foreign_key}`}
                          className="flex items-center gap-1 text-[11px] text-error"
                        >
                          <AlertTriangle className="w-3 h-3 shrink-0" />
                          <span>
                            Chặn nếu bảng con <code className="font-mono">{cg.table}</code> còn bản
                            ghi chưa đạt:{" "}
                            <strong className="font-mono">
                              {cg.closed_states.join(", ")}
                            </strong>
                          </span>
                        </div>
                      ))}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          <div className="space-y-2 rounded-lg border border-line bg-paper p-3">
            <div className="flex items-center gap-1.5 font-semibold text-ink text-xs">
              <Clock className="w-3.5 h-3.5 text-accent" />
              <span>
                Cam kết SLA ({spec.sla?.business_hours_only ? "Giờ hành chính" : "24/7"})
              </span>
            </div>
            {slaRules.length === 0 ? (
              <p className="text-muted text-xs">Chưa có quy tắc SLA riêng.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[11px]">
                  <thead>
                    <tr className="border-b border-line text-dim">
                      <th className="py-1 pr-2">Bảng / Ưu tiên</th>
                      <th className="py-1 pr-2">Phản hồi</th>
                      <th className="py-1 pr-2">Xử lý</th>
                      <th className="py-1">Leo thang</th>
                    </tr>
                  </thead>
                  <tbody>
                    {slaRules.map((rule, idx) => (
                      <tr key={`${rule.table || "all"}-${rule.priority || idx}`} className="border-b border-line-soft">
                        <td className="py-1 pr-2 font-mono text-ink">
                          {rule.table || "—"} {rule.priority ? `(${rule.priority})` : ""}
                        </td>
                        <td className="py-1 pr-2">{rule.response_hours ?? "—"}h</td>
                        <td className="py-1 pr-2 font-semibold">{rule.resolve_hours}h</td>
                        <td className="py-1 font-mono text-muted">
                          {rule.escalate_to_role || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
