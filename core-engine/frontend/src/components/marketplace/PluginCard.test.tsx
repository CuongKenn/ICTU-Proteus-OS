// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { PluginCard, type PluginData } from "./PluginCard";

const BASE_PLUGIN: PluginData = {
  id: "hr-module",
  codeName: "hr-module",
  name: "HR Core",
  version: "1.3.0",
  description: "Quản lý nhân sự toàn diện",
  category: "HR",
};

describe("PluginCard", () => {
  it("skips local /plugins/*/icon.png image requests and renders SVG fallback directly", () => {
    render(
      <PluginCard
        plugin={{ ...BASE_PLUGIN, iconUrl: "/plugins/hr-module/icon.png" }}
        status="available"
      />
    );

    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("renders Image when iconUrl is an explicit remote http(s) URL", () => {
    render(
      <PluginCard
        plugin={{ ...BASE_PLUGIN, iconUrl: "https://cdn.example.com/icon.png" }}
        status="available"
      />
    );

    const img = screen.getByRole("img", { name: "HR Core" });
    expect(img).toHaveAttribute("src", "https://cdn.example.com/icon.png");
  });
});
