// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RolesTab } from "./RolesTab";
import api from "@/lib/api";
import { sessionCookieName } from "@/lib/sessionCookie";

vi.mock("@/lib/api", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
  extractErrorMessage: (err: unknown, fallback: string) =>
    (err as Error)?.message || fallback,
}));

describe("RolesTab & middleware regression checks", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders role templates with key and roles_count and applies selected template key", async () => {
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url === "/v1/roles") {
        return Promise.resolve({ data: [] });
      }
      if (url === "/v1/roles/templates") {
        return Promise.resolve({
          data: [
            {
              key: "startup_standard",
              name: "Startup Chuẩn",
              description: "Bộ quyền mặc định",
              roles_count: 5,
            },
          ],
        });
      }
      return Promise.resolve({ data: [] });
    });
    vi.mocked(api.post).mockResolvedValue({ data: { ok: true } });

    render(<RolesTab />);

    const applyModalBtn = await screen.findByRole("button", {
      name: /Áp dụng Template/i,
    });
    fireEvent.click(applyModalBtn);

    expect(await screen.findByText("Startup Chuẩn")).toBeTruthy();
    expect(screen.getByText(/5\s+roles/i)).toBeTruthy();

    const applyButtons = screen.getAllByRole("button", { name: /^Áp dụng Template$/i });
    fireEvent.click(applyButtons[applyButtons.length - 1]);

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith(
        "/v1/roles/apply-template",
        { template_key: "startup_standard" }
      );
    });
  });

  it("exposes deterministic sessionCookieName helper for middleware auth check", () => {
    const cookieName = sessionCookieName();
    expect(cookieName).toContain("next-auth.session-token");
  });
});
