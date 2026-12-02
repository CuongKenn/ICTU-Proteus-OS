// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { CheckCircle2, AlertTriangle, Loader2, Ticket, Building2, Clock } from "lucide-react";

interface IntakeCategory {
  id: string;
  name: string;
  description?: string | null;
}

interface PortalMeta {
  tenant_slug: string;
  tenant_name: string;
  categories: IntakeCategory[];
  priorities: string[];
}

interface TicketReceipt {
  ticket_id: string;
  ticket_code: string;
  tenant_name: string;
  title: string;
  priority: string;
  status: string;
  sla_deadline: string;
  matched_customer_name?: string | null;
  matched_contact_name?: string | null;
}

export default function PublicIntakePage() {
  const params = useParams<{ tenantSlug: string }>();
  const tenantSlug = (params?.tenantSlug || "").toString();

  const [portal, setPortal] = useState<PortalMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [portalError, setPortalError] = useState<string | null>(null);

  const [reporterName, setReporterName] = useState("");
  const [reporterEmail, setReporterEmail] = useState("");
  const [reporterPhone, setReporterPhone] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [priority, setPriority] = useState("P3");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<TicketReceipt | null>(null);

  useEffect(() => {
    if (!tenantSlug) return;
    let active = true;
    const loadPortal = async () => {
      try {
        setLoading(true);
        const res = await fetch(`/api/public/intake/${encodeURIComponent(tenantSlug)}`);
        const data = await res.json().catch(() => null);
        if (!res.ok) {
          throw new Error(data?.error || "Không thể tải cổng tiếp nhận hỗ trợ.");
        }
        if (active && data) {
          setPortal(data);
          if (Array.isArray(data.categories) && data.categories.length > 0) {
            setCategoryId(data.categories[0].id);
          }
        }
      } catch (err: any) {
        if (active) {
          setPortalError(err?.message || "Cổng tiếp nhận hỗ trợ chưa sẵn sàng.");
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    loadPortal();
    return () => {
      active = false;
    };
  }, [tenantSlug]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await fetch(
        `/api/public/intake/${encodeURIComponent(tenantSlug)}/tickets`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            reporter_name: reporterName,
            reporter_email: reporterEmail,
            reporter_phone: reporterPhone || null,
            category_id: categoryId || null,
            priority,
            title,
            description,
          }),
        }
      );
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(data?.error || "Gửi yêu cầu hỗ trợ thất bại.");
      }
      setReceipt(data);
    } catch (err: any) {
      setSubmitError(err?.message || "Không thể gửi yêu cầu hỗ trợ.");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-bg-canvas px-4">
        <div className="flex flex-col items-center gap-3 text-text-secondary">
          <Loader2 className="w-8 h-8 animate-spin text-primary" />
          <p className="text-sm">Đang tải cổng tiếp nhận yêu cầu hỗ trợ...</p>
        </div>
      </div>
    );
  }

  if (portalError || !portal) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-bg-canvas px-4">
        <div className="max-w-md w-full card p-6 text-center space-y-3">
          <AlertTriangle className="w-10 h-10 text-error mx-auto" />
          <h1 className="text-lg font-semibold text-text-primary">Không thể truy cập cổng hỗ trợ</h1>
          <p className="text-sm text-text-secondary">{portalError || "Tổ chức không tồn tại hoặc chưa bật module hỗ trợ."}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-bg-canvas py-10 px-4">
      <div className="max-w-2xl mx-auto space-y-6">
        <div className="card p-6 md:p-8 space-y-2 border border-border">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-primary/10 text-primary text-xs font-medium">
            <Building2 className="w-3.5 h-3.5" />
            <span>{portal.tenant_name}</span>
          </div>
          <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
            <Ticket className="w-6 h-6 text-primary" />
            Cổng Tiếp Nhận Hỗ Trợ (DX-Ticket)
          </h1>
          <p className="text-sm text-text-secondary">
            Gửi yêu cầu hỗ trợ trực tiếp tới đội ngũ vận hành không cần đăng nhập. Hệ thống tự động đối chiếu hồ sơ khách hàng CRM và áp cam kết SLA.
          </p>
        </div>

        {receipt ? (
          <div className="card p-6 md:p-8 border border-success/40 space-y-5">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="w-7 h-7 text-success shrink-0 mt-0.5" />
              <div>
                <h2 className="text-lg font-semibold text-text-primary">
                  Đã tiếp nhận yêu cầu hỗ trợ thành công
                </h2>
                <p className="text-sm text-text-secondary mt-1">
                  Mã theo dõi của bạn:{" "}
                  <span className="font-mono font-semibold text-primary">{receipt.ticket_code}</span>
                </p>
              </div>
            </div>

            {receipt.matched_customer_name && (
              <div className="p-3 rounded-lg bg-success/10 border border-success/30 text-sm text-success">
                Khách hàng CRM khớp tự động: <strong>{receipt.matched_customer_name}</strong>
                {receipt.matched_contact_name ? ` (Liên hệ: ${receipt.matched_contact_name})` : ""}
              </div>
            )}

            <div className="grid sm:grid-cols-2 gap-3 text-sm bg-bg-surface/60 p-4 rounded-lg border border-border">
              <div>
                <span className="text-text-secondary block text-xs">Tiêu đề</span>
                <span className="font-medium text-text-primary">{receipt.title}</span>
              </div>
              <div>
                <span className="text-text-secondary block text-xs">Mức ưu tiên & Trạng thái</span>
                <span className="font-medium text-text-primary">{receipt.priority} · {receipt.status}</span>
              </div>
              <div className="sm:col-span-2 flex items-center gap-2 text-xs text-text-secondary">
                <Clock className="w-4 h-4 text-primary" />
                <span>Hạn cam kết xử lý SLA: {new Date(receipt.sla_deadline).toLocaleString("vi-VN")}</span>
              </div>
            </div>

            <button
              type="button"
              onClick={() => {
                setReceipt(null);
                setTitle("");
                setDescription("");
              }}
              className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:opacity-90 cursor-pointer"
            >
              Gửi yêu cầu khác
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="card p-6 md:p-8 space-y-5 border border-border">
            {submitError && (
              <div className="p-3 rounded-lg bg-error/10 border border-error text-error text-sm flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>{submitError}</span>
              </div>
            )}

            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-text-primary mb-1">
                  Họ và tên *
                </label>
                <input
                  type="text"
                  required
                  value={reporterName}
                  onChange={(e) => setReporterName(e.target.value)}
                  placeholder="Nguyễn Văn A"
                  className="w-full bg-bg-surface border border-border rounded-lg px-3.5 py-2 text-sm text-text-primary focus:outline-none focus:border-primary"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-text-primary mb-1">
                  Email liên hệ *
                </label>
                <input
                  type="email"
                  required
                  value={reporterEmail}
                  onChange={(e) => setReporterEmail(e.target.value)}
                  placeholder="khachhang@congty.vn"
                  className="w-full bg-bg-surface border border-border rounded-lg px-3.5 py-2 text-sm text-text-primary focus:outline-none focus:border-primary"
                />
              </div>
            </div>

            <div className="grid sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-text-primary mb-1">
                  Số điện thoại
                </label>
                <input
                  type="tel"
                  value={reporterPhone}
                  onChange={(e) => setReporterPhone(e.target.value)}
                  placeholder="0901234567"
                  className="w-full bg-bg-surface border border-border rounded-lg px-3.5 py-2 text-sm text-text-primary focus:outline-none focus:border-primary"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-text-primary mb-1">
                  Danh mục hỗ trợ
                </label>
                <select
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                  className="w-full bg-bg-surface border border-border rounded-lg px-3.5 py-2 text-sm text-text-primary focus:outline-none focus:border-primary"
                >
                  {portal.categories.length === 0 ? (
                    <option value="">Hỗ trợ chung</option>
                  ) : (
                    portal.categories.map((cat) => (
                      <option key={cat.id} value={cat.id}>
                        {cat.name}
                      </option>
                    ))
                  )}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-text-primary mb-1">
                  Mức ưu tiên (SLA)
                </label>
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                  className="w-full bg-bg-surface border border-border rounded-lg px-3.5 py-2 text-sm text-text-primary focus:outline-none focus:border-primary"
                >
                  <option value="P1">P1 - Khẩn cấp (1h)</option>
                  <option value="P2">P2 - Cao (4h)</option>
                  <option value="P3">P3 - Bình thường (24h)</option>
                  <option value="P4">P4 - Thấp (72h)</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-text-primary mb-1">
                Tiêu đề sự cố / yêu cầu *
              </label>
              <input
                type="text"
                required
                minLength={3}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Mô tả ngắn gọn vấn đề bạn đang gặp"
                className="w-full bg-bg-surface border border-border rounded-lg px-3.5 py-2 text-sm text-text-primary focus:outline-none focus:border-primary"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-text-primary mb-1">
                Nội dung chi tiết *
              </label>
              <textarea
                required
                minLength={5}
                rows={4}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Cung cấp các bước tái hiện lỗi, thời điểm xảy ra hoặc mã đơn/hợp đồng liên quan..."
                className="w-full bg-bg-surface border border-border rounded-lg px-3.5 py-2 text-sm text-text-primary focus:outline-none focus:border-primary"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 px-4 rounded-lg bg-primary text-white font-medium text-sm hover:opacity-90 disabled:opacity-60 flex items-center justify-center gap-2 cursor-pointer"
            >
              {submitting && <Loader2 className="w-4 h-4 animate-spin" />}
              <span>{submitting ? "Đang gửi yêu cầu..." : "Gửi yêu cầu hỗ trợ"}</span>
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
