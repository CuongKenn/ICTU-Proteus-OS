// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PrivacyTab } from "./PrivacyTab";
import api from "@/lib/api";

vi.mock("@/lib/api", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
  },
  extractErrorMessage: (err: unknown, fallback: string) =>
    (err as Error)?.message || fallback,
}));

const MOCK_CLASSIFICATIONS = [
  {
    code: "PUBLIC",
    level: 1,
    name_vi: "Công khai (Public)",
    description_vi: "Dữ liệu công khai",
    access_control: "Không giới hạn",
    encryption: "TLS",
    examples: ["Public Intake"],
    active_consents: 0,
  },
  {
    code: "INTERNAL",
    level: 2,
    name_vi: "Nội bộ (Internal)",
    description_vi: "Dữ liệu nội bộ",
    access_control: "SSO + RBAC",
    encryption: "TLS + RLS",
    examples: ["Ticket"],
    active_consents: 1,
  },
  {
    code: "CONFIDENTIAL",
    level: 3,
    name_vi: "Mật (Confidential)",
    description_vi: "Dữ liệu cá nhân NĐ13",
    access_control: "RBAC + Audit",
    encryption: "TLS + Masking",
    examples: ["Hồ sơ nhân sự"],
    active_consents: 2,
  },
  {
    code: "SECRET",
    level: 4,
    name_vi: "Tuyệt mật (Secret)",
    description_vi: "Dữ liệu nhạy cảm",
    access_control: "Bắt buộc 2FA",
    encryption: "AES-256",
    examples: ["Bảng lương"],
    active_consents: 0,
  },
];

const MOCK_CONSENTS = [
  {
    id: "11111111-1111-1111-1111-111111111111",
    subject_email: "khachhang@abc.vn",
    subject_name: "Nguyễn Văn A",
    purpose: "Hỗ trợ kỹ thuật SLA",
    data_classification: "CONFIDENTIAL",
    legal_basis: "CONSENT_ND13_2023",
    policy_version: "1.0",
    status: "GRANTED",
    granted_at: "2026-12-02T00:00:00Z",
    withdrawn_at: null,
    withdrawn_reason: null,
  },
];

describe("PrivacyTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.mocked(api.get).mockImplementation(async (url: string) => {
      if (url === "/v1/privacy/classifications") return { data: MOCK_CLASSIFICATIONS };
      if (url === "/v1/privacy/consents") return { data: MOCK_CONSENTS };
      if (url === "/v1/privacy/dsar/requests") return { data: [] };
      return { data: [] };
    });
  });

  it("renders 4 classification levels and allows withdrawing consent and enforcing 2FA", async () => {
    vi.mocked(api.post).mockResolvedValue({ data: { total_admins: 1, enforced: 1 } });

    render(<PrivacyTab />);

    expect(await screen.findByText("Cấp 1 · PUBLIC")).toBeTruthy();
    expect(screen.getByText("Cấp 4 · SECRET")).toBeTruthy();
    expect(screen.getByText("khachhang@abc.vn")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Thu hồi" }));
    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith(
        "/v1/privacy/consents/11111111-1111-1111-1111-111111111111/withdraw",
        expect.any(Object)
      );
    });

    fireEvent.click(screen.getByRole("button", { name: /Bật 2FA bắt buộc cho Admin/i }));
    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith("/v1/privacy/admin-2fa/enforce");
    });
  });
});
