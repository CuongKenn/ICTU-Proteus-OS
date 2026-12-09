// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AITemplatesTab, ACTIVE_AI_TEMPLATE_STORAGE_KEY } from "./AITemplatesTab";
import api from "@/lib/api";

vi.mock("@/lib/api", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
  extractErrorMessage: (err: unknown, fallback: string) =>
    (err as Error)?.message || fallback,
}));

const MOCK_TEMPLATES = [
  {
    id: "11111111-1111-1111-1111-111111111111",
    tenant_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
    slug: "cskh",
    name: "Trợ lý CSKH & Support",
    description: "Hỗ trợ khách hàng",
    system_prompt: "Bạn là Trợ lý CSKH.",
    collection_ids: [],
    allowed_actions: ["core.chat.reply", "core.knowledge.search"],
    is_default: true,
    is_active: true,
  },
  {
    id: "22222222-2222-2222-2222-222222222222",
    tenant_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
    slug: "phap-che",
    name: "Trợ lý Pháp chế",
    description: "Tuân thủ",
    system_prompt: "Bám sát trích dẫn.",
    collection_ids: [],
    allowed_actions: ["core.chat.reply", "core.knowledge.search"],
    is_default: false,
    is_active: true,
  },
];

describe("AITemplatesTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
  });

  it("loads and renders templates and allows selecting active template", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: MOCK_TEMPLATES });

    render(<AITemplatesTab />);

    expect(api.get).toHaveBeenCalledWith("/v1/ai/templates");
    expect(await screen.findByText("Trợ lý CSKH & Support")).toBeTruthy();
    expect(screen.getByText("Trợ lý Pháp chế")).toBeTruthy();

    const selectBtn = screen.getByRole("button", { name: "Chọn dùng" });
    fireEvent.click(selectBtn);

    expect(window.localStorage.getItem(ACTIVE_AI_TEMPLATE_STORAGE_KEY)).toBe(
      "22222222-2222-2222-2222-222222222222"
    );
  });

  it("creates a new template and deletes a template", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: [MOCK_TEMPLATES[0]] });
    vi.mocked(api.post).mockResolvedValue({
      data: {
        id: "33333333-3333-3333-3333-333333333333",
        tenant_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        slug: "ban-hang",
        name: "Trợ lý Bán hàng",
        description: "Tư vấn báo giá",
        system_prompt: "Bạn là Trợ lý Bán hàng.",
        collection_ids: [],
        allowed_actions: ["core.chat.reply", "core.knowledge.search"],
        is_default: false,
        is_active: true,
      },
    });
    vi.mocked(api.delete).mockResolvedValue({ data: null });

    render(<AITemplatesTab />);
    await screen.findByText("Trợ lý CSKH & Support");

    fireEvent.click(screen.getByRole("button", { name: /Tạo template/i }));
    fireEvent.change(screen.getByPlaceholderText("VD: Trợ lý CSKH Pro"), {
      target: { value: "Trợ lý Bán hàng" },
    });
    fireEvent.change(screen.getByPlaceholderText("vd: cskh-pro"), {
      target: { value: "ban-hang" },
    });
    fireEvent.change(
      screen.getByPlaceholderText("Nhập chỉ dẫn hành vi & nguyên tắc trả lời cho trợ lý..."),
      { target: { value: "Bạn là Trợ lý Bán hàng." } }
    );

    fireEvent.click(screen.getByRole("button", { name: "Lưu template" }));

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith(
        "/v1/ai/templates",
        expect.objectContaining({
          slug: "ban-hang",
          name: "Trợ lý Bán hàng",
        })
      );
    });
    expect(await screen.findByText("Trợ lý Bán hàng")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Xóa Trợ lý Bán hàng" }));
    await waitFor(() => {
      expect(api.delete).toHaveBeenCalledWith(
        "/v1/ai/templates/33333333-3333-3333-3333-333333333333"
      );
    });
  });
});
