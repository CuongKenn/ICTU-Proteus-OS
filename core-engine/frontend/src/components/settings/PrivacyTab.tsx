// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  ShieldCheck,
  Lock,
  FileCheck2,
  UserX,
  KeyRound,
  Loader2,
  AlertTriangle,
  CheckCircle2,
} from "lucide-react";
import api, { extractErrorMessage } from "@/lib/api";
import { Button } from "@/components/ui/Button";

interface ClassificationItem {
  code: "PUBLIC" | "INTERNAL" | "CONFIDENTIAL" | "SECRET";
  level: number;
  name_vi: string;
  description_vi: string;
  access_control: string;
  encryption: string;
  examples: string[];
  active_consents: number;
}

interface ConsentItem {
  id: string;
  subject_email: string;
  subject_name: string | null;
  purpose: string;
  data_classification: string;
  legal_basis: string;
  policy_version: string;
  status: string;
  granted_at: string | null;
  withdrawn_at: string | null;
  withdrawn_reason: string | null;
}

interface DSARItem {
  id: string;
  target_user_id: string | null;
  subject_email_hash: string;
  request_type: string;
  status: string;
  reason: string | null;
  affected_tables: string[];
  created_at: string | null;
}

const CLASSIFICATION_STYLES: Record<string, string> = {
  PUBLIC: "bg-success/10 text-success border-success/30",
  INTERNAL: "bg-primary/10 text-primary border-primary/30",
  CONFIDENTIAL: "bg-warning/10 text-warning border-warning/30",
  SECRET: "bg-error/10 text-error border-error/30",
};

export const PrivacyTab = () => {
  const [classifications, setClassifications] = useState<ClassificationItem[]>([]);
  const [consents, setConsents] = useState<ConsentItem[]>([]);
  const [dsarList, setDsarList] = useState<DSARItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [bannerSuccess, setBannerSuccess] = useState<string | null>(null);
  const [bannerError, setBannerError] = useState<string | null>(null);

  // Form consent
  const [subjectEmail, setSubjectEmail] = useState("");
  const [subjectName, setSubjectName] = useState("");
  const [purpose, setPurpose] = useState("");
  const [classification, setClassification] = useState("CONFIDENTIAL");
  const [savingConsent, setSavingConsent] = useState(false);

  // Form DSAR anonymize
  const [dsarEmail, setDsarEmail] = useState("");
  const [dsarReason, setDsarReason] = useState("");
  const [runningDsar, setRunningDsar] = useState(false);

  // Admin 2FA
  const [enforcing2fa, setEnforcing2fa] = useState(false);

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [clsRes, consentRes, dsarRes] = await Promise.all([
        api.get("/v1/privacy/classifications"),
        api.get("/v1/privacy/consents"),
        api.get("/v1/privacy/dsar/requests"),
      ]);
      setClassifications(Array.isArray(clsRes.data) ? clsRes.data : []);
      setConsents(Array.isArray(consentRes.data) ? consentRes.data : []);
      setDsarList(Array.isArray(dsarRes.data) ? dsarRes.data : []);
    } catch (err) {
      setError(
        extractErrorMessage(
          err,
          "Không thể tải dữ liệu tuân thủ NĐ 13/2023. Vui lòng thử lại."
        )
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRecordConsent = async (e: React.FormEvent) => {
    e.preventDefault();
    setBannerSuccess(null);
    setBannerError(null);
    setSavingConsent(true);
    try {
      await api.post("/v1/privacy/consents", {
        subject_email: subjectEmail,
        subject_name: subjectName || null,
        purpose,
        data_classification: classification,
      });
      setBannerSuccess("Đã ghi nhận sự đồng ý dữ liệu cá nhân theo NĐ 13/2023.");
      setSubjectEmail("");
      setSubjectName("");
      setPurpose("");
      await loadData();
    } catch (err) {
      setBannerError(extractErrorMessage(err, "Không thể ghi nhận Consent."));
    } finally {
      setSavingConsent(false);
    }
  };

  const handleWithdrawConsent = async (consentId: string) => {
    setBannerSuccess(null);
    setBannerError(null);
    try {
      await api.post(`/v1/privacy/consents/${consentId}/withdraw`, {
        reason: "Thu hồi theo yêu cầu của chủ thể dữ liệu (NĐ 13/2023)",
      });
      setBannerSuccess("Đã thu hồi sự đồng ý xử lý dữ liệu.");
      await loadData();
    } catch (err) {
      setBannerError(extractErrorMessage(err, "Không thể thu hồi Consent."));
    }
  };

  const handleDsarAnonymize = async (e: React.FormEvent) => {
    e.preventDefault();
    if (
      !confirm(
        `Xác nhận ẩn danh & xóa dữ liệu cá nhân (DSAR) cho ${dsarEmail}? Tài khoản liên quan sẽ bị khóa toàn hệ sinh thái.`
      )
    ) {
      return;
    }
    setBannerSuccess(null);
    setBannerError(null);
    setRunningDsar(true);
    try {
      await api.post("/v1/privacy/dsar/anonymize", {
        target_email: dsarEmail,
        reason: dsarReason || "Yêu cầu thực thi quyền được lãng quên (NĐ 13/2023)",
      });
      setBannerSuccess("Đã ẩn danh dữ liệu cá nhân và thu hồi các phiên truy cập thành công.");
      setDsarEmail("");
      setDsarReason("");
      await loadData();
    } catch (err) {
      setBannerError(extractErrorMessage(err, "Không thể thực thi ẩn danh DSAR."));
    } finally {
      setRunningDsar(false);
    }
  };

  const handleEnforceAdmin2FA = async () => {
    setBannerSuccess(null);
    setBannerError(null);
    setEnforcing2fa(true);
    try {
      const res = await api.post("/v1/privacy/admin-2fa/enforce");
      const data = res.data || {};
      setBannerSuccess(
        `Đã áp dụng bắt buộc 2FA (TOTP) cho ${data.enforced ?? 0}/${data.total_admins ?? 0} tài khoản quản trị.`
      );
    } catch (err) {
      setBannerError(
        extractErrorMessage(err, "Không thể kích hoạt 2FA mặc định cho nhóm Admin.")
      );
    } finally {
      setEnforcing2fa(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-64">
        <Loader2 className="w-8 h-8 animate-spin text-primary" />
        <p className="text-sm text-text-secondary mt-3">
          Đang tải hồ sơ tuân thủ Nghị định 13/2023...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <AlertTriangle className="w-9 h-9 text-error" />
        <p className="text-sm text-error">{error}</p>
        <Button variant="secondary" onClick={loadData}>
          Thử lại
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-8 animate-fade-in">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-text-primary flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-primary" />
            Bảo vệ Dữ liệu Cá nhân (NĐ 13/2023)
          </h2>
          <p className="text-sm text-text-secondary mt-1">
            Phân loại bảo mật 4 cấp độ, quản lý Consent, ẩn danh DSAR và bắt buộc 2FA cho Quản trị viên.
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={handleEnforceAdmin2FA}
          disabled={enforcing2fa}
          className="shrink-0 gap-2"
        >
          {enforcing2fa ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <KeyRound className="w-4 h-4" />
          )}
          Bật 2FA bắt buộc cho Admin
        </Button>
      </div>

      {bannerError && (
        <div className="bg-error/10 border border-error text-error px-4 py-3 rounded-lg flex items-center gap-2 text-sm">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{bannerError}</span>
        </div>
      )}

      {bannerSuccess && (
        <div className="bg-success/10 border border-success text-success px-4 py-3 rounded-lg flex items-center gap-2 text-sm">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{bannerSuccess}</span>
        </div>
      )}

      {/* 4-Level Classification */}
      <section className="space-y-3">
        <h3 className="text-sm font-semibold text-text-primary flex items-center gap-2">
          <Lock className="w-4 h-4 text-primary" />
          Phân loại Dữ liệu 4 Mức Bảo Mật
        </h3>
        <div className="grid sm:grid-cols-2 gap-3">
          {classifications.map((cls) => (
            <div
              key={cls.code}
              className="p-4 rounded-xl border border-border bg-bg-surface/40 space-y-2"
            >
              <div className="flex items-center justify-between gap-2">
                <span
                  className={`px-2 py-0.5 text-xs font-semibold rounded border ${
                    CLASSIFICATION_STYLES[cls.code] || ""
                  }`}
                >
                  Cấp {cls.level} · {cls.code}
                </span>
                <span className="text-xs text-text-secondary">
                  {cls.active_consents} consent hiệu lực
                </span>
              </div>
              <div className="font-medium text-sm text-text-primary">{cls.name_vi}</div>
              <p className="text-xs text-text-secondary">{cls.description_vi}</p>
              <p className="text-xs text-text-secondary">
                <strong>Kiểm soát:</strong> {cls.access_control}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Consent Registry */}
      <section className="space-y-4 border-t border-border pt-6">
        <h3 className="text-sm font-semibold text-text-primary flex items-center gap-2">
          <FileCheck2 className="w-4 h-4 text-primary" />
          Nhật ký Đồng ý Dữ liệu Cá nhân (Consent)
        </h3>
        <form
          onSubmit={handleRecordConsent}
          className="grid sm:grid-cols-5 gap-3 bg-bg-surface/40 p-4 rounded-xl border border-border"
        >
          <input
            type="email"
            required
            placeholder="Email chủ thể *"
            value={subjectEmail}
            onChange={(e) => setSubjectEmail(e.target.value)}
            className="bg-bg-surface border border-border rounded-lg px-3 py-2 text-sm text-text-primary"
          />
          <input
            type="text"
            placeholder="Họ tên"
            value={subjectName}
            onChange={(e) => setSubjectName(e.target.value)}
            className="bg-bg-surface border border-border rounded-lg px-3 py-2 text-sm text-text-primary"
          />
          <input
            type="text"
            required
            placeholder="Mục đích xử lý *"
            value={purpose}
            onChange={(e) => setPurpose(e.target.value)}
            className="bg-bg-surface border border-border rounded-lg px-3 py-2 text-sm text-text-primary"
          />
          <select
            aria-label="Mức bảo mật dữ liệu"
            value={classification}
            onChange={(e) => setClassification(e.target.value)}
            className="bg-bg-surface border border-border rounded-lg px-3 py-2 text-sm text-text-primary"
          >
            <option value="PUBLIC">PUBLIC</option>
            <option value="INTERNAL">INTERNAL</option>
            <option value="CONFIDENTIAL">CONFIDENTIAL</option>
            <option value="SECRET">SECRET</option>
          </select>
          <Button type="submit" disabled={savingConsent}>
            {savingConsent ? "Đang lưu..." : "Ghi nhận Consent"}
          </Button>
        </form>

        <div className="border border-border rounded-xl overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-border bg-paper-subtle text-text-secondary">
                <th className="py-2.5 px-4 font-medium">Chủ thể</th>
                <th className="py-2.5 px-4 font-medium">Mục đích</th>
                <th className="py-2.5 px-4 font-medium">Phân loại</th>
                <th className="py-2.5 px-4 font-medium">Trạng thái</th>
                <th className="py-2.5 px-4 font-medium text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {consents.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-text-secondary">
                    Chưa có bản ghi đồng ý dữ liệu cá nhân nào.
                  </td>
                </tr>
              ) : (
                consents.map((item) => (
                  <tr key={item.id}>
                    <td className="py-2.5 px-4">
                      <div className="font-medium text-text-primary">
                        {item.subject_name || item.subject_email}
                      </div>
                      <div className="text-xs text-text-secondary">{item.subject_email}</div>
                    </td>
                    <td className="py-2.5 px-4 text-text-primary">{item.purpose}</td>
                    <td className="py-2.5 px-4">
                      <span className="text-xs font-mono px-2 py-0.5 rounded bg-bg-surface border border-border">
                        {item.data_classification}
                      </span>
                    </td>
                    <td className="py-2.5 px-4">
                      <span
                        className={`text-xs font-medium px-2 py-0.5 rounded ${
                          item.status === "GRANTED"
                            ? "bg-success/10 text-success"
                            : "bg-error/10 text-error"
                        }`}
                      >
                        {item.status}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 text-right">
                      {item.status === "GRANTED" && (
                        <Button
                          variant="secondary"
                          className="px-3 py-1 text-xs"
                          onClick={() => handleWithdrawConsent(item.id)}
                        >
                          Thu hồi
                        </Button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* DSAR Anonymize */}
      <section className="space-y-4 border-t border-border pt-6">
        <h3 className="text-sm font-semibold text-text-primary flex items-center gap-2">
          <UserX className="w-4 h-4 text-error" />
          Ẩn danh / Xóa Dữ liệu Cá nhân (DSAR)
        </h3>
        <form
          onSubmit={handleDsarAnonymize}
          className="grid sm:grid-cols-4 gap-3 bg-error/5 p-4 rounded-xl border border-error/20"
        >
          <input
            type="email"
            required
            placeholder="Email cần ẩn danh / xóa *"
            value={dsarEmail}
            onChange={(e) => setDsarEmail(e.target.value)}
            className="bg-bg-surface border border-border rounded-lg px-3 py-2 text-sm text-text-primary"
          />
          <input
            type="text"
            placeholder="Lý do / Mã yêu cầu DSAR"
            value={dsarReason}
            onChange={(e) => setDsarReason(e.target.value)}
            className="sm:col-span-2 bg-bg-surface border border-border rounded-lg px-3 py-2 text-sm text-text-primary"
          />
          <Button type="submit" variant="danger" disabled={runningDsar}>
            {runningDsar ? "Đang xử lý..." : "Ẩn danh / Xóa dữ liệu"}
          </Button>
        </form>

        {dsarList.length > 0 && (
          <div className="space-y-2">
            {dsarList.map((d) => (
              <div
                key={d.id}
                className="p-3 rounded-lg border border-border bg-bg-surface/40 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
              >
                <div>
                  <span className="font-mono font-semibold text-text-primary">
                    SHA256:{d.subject_email_hash.slice(0, 12)}...
                  </span>{" "}
                  <span className="text-text-secondary">
                    · {d.request_type} · Bảng: {d.affected_tables.join(", ")}
                  </span>
                </div>
                <span className="px-2 py-0.5 rounded bg-success/10 text-success font-medium self-start sm:self-auto">
                  {d.status}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
