// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DigitalTwinClient } from "./DigitalTwinClient";
import {
  DigitalTwinEntity,
  useDigitalTwinLive,
} from "@/hooks/useDigitalTwinLive";

vi.mock("@/hooks/useDigitalTwinLive", () => ({
  useDigitalTwinLive: vi.fn(),
}));

const mockedUseTwin = useDigitalTwinLive as unknown as ReturnType<typeof vi.fn>;

function makeBaseReturn(entities: DigitalTwinEntity[]) {
  return {
    entities,
    total: entities.length,
    source: "entity_state",
    connectionMode: "live_poll" as const,
    liveEnabled: true,
    setLiveEnabled: vi.fn(),
    isLoading: false,
    isRefreshing: false,
    isSyncing: false,
    lastSyncResult: null,
    clearSyncResult: vi.fn(),
    error: null,
    lastUpdatedAt: "2026-12-09T10:00:00Z",
    emptyHint: null,
    schemaReady: true,
    refresh: vi.fn(),
    syncFromPlugins: vi.fn(),
  };
}

function parseTranslate(transform: string | null): { x: number; y: number } {
  const m = /translate\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)/.exec(
    transform ?? ""
  );
  return {
    x: m ? Number(m[1]) : 0,
    y: m ? Number(m[2]) : 0,
  };
}

describe("DigitalTwinClient (DTO v6.0 Zero-Overlap & H-P-D-I Layout)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders real-data empty state guidance when entity_state is empty", () => {
    mockedUseTwin.mockReturnValue(makeBaseReturn([]));
    render(<DigitalTwinClient />);
    expect(
      screen.getByText("Chưa có thực thể số nào trong context.entity_state.")
    ).toBeInTheDocument();
  });

  it("guarantees zero card bounding-box overlap across H-P-D-I Topology and co-located PostGIS GPS modes", () => {
    const mixedEntities: DigitalTwinEntity[] = [
      {
        entity_id: "urn:ngsi-ld:Building:t1:c1",
        type: "Building",
        tenant_id: "t1",
        source_plugin: null,
        coordinates: [105.8064, 21.585],
        status_indicator: "normal",
        relationships: [],
        payload: { name: "Tòa nhà Điều hành C1", buildingCode: "ICTU-C1" },
        updated_at: "2026-12-09T10:00:00Z",
      },
      {
        entity_id: "urn:ngsi-ld:Room:t1:c1-202",
        type: "Room",
        tenant_id: "t1",
        source_plugin: "meeting-module",
        // Tọa độ sát cạnh Tòa nhà C1 (chỉ lệch 0.0001 độ)
        coordinates: [105.8065, 21.5851],
        status_indicator: "busy",
        relationships: [
          {
            predicate: "belongsToBuilding",
            target_id: "urn:ngsi-ld:Building:t1:c1",
            target_type: "Building",
            target_label: "Tòa nhà Điều hành C1",
          },
        ],
        payload: { name: "Phòng họp Thông minh C1-202", roomCode: "C1-202" },
        updated_at: "2026-12-09T10:00:00Z",
      },
      {
        entity_id: "urn:ngsi-ld:Asset:t1:gpu-01",
        type: "Asset",
        tenant_id: "t1",
        source_plugin: "asset-module",
        // Trùng khít tọa độ với Phòng C1-202
        coordinates: [105.8065, 21.5851],
        status_indicator: "warning",
        relationships: [
          {
            predicate: "locatedIn",
            target_id: "urn:ngsi-ld:Room:t1:c1-202",
            target_type: "Room",
            target_label: "Phòng họp Thông minh C1-202",
          },
        ],
        payload: { name: "Cụm máy chủ GPU C6-301", assetCode: "GPU-01" },
        updated_at: "2026-12-09T10:00:00Z",
      },
      {
        entity_id: "urn:ngsi-ld:Employee:t1:emp-1",
        type: "Employee",
        tenant_id: "t1",
        source_plugin: "hr-module",
        coordinates: null,
        status_indicator: "normal",
        relationships: [],
        payload: { fullName: "Nguyễn Văn An", employeeCode: "NV-001" },
        updated_at: "2026-12-09T10:00:00Z",
      },
      {
        entity_id: "urn:ngsi-ld:Project:t1:prj-1",
        type: "Project",
        tenant_id: "t1",
        source_plugin: "project-module",
        coordinates: null,
        status_indicator: "normal",
        relationships: [
          {
            predicate: "leadBy",
            target_id: "urn:ngsi-ld:Employee:t1:emp-1",
            target_type: "Employee",
            target_label: "Nguyễn Văn An",
          },
        ],
        payload: { name: "Dự án Chuyển đổi số DX", projectCode: "PRJ-01" },
        updated_at: "2026-12-09T10:00:00Z",
      },
    ];

    mockedUseTwin.mockReturnValue(makeBaseReturn(mixedEntities));
    const { container } = render(<DigitalTwinClient />);

    // Mặc định khi có thực thể phi không gian từ Plugin -> mở Đồ thị Phân tầng (hiển thị đủ cả 5 thực thể, không ẩn mất Nhân sự & Dự án!)
    const topoNodes = Array.from(
      container.querySelectorAll("g[data-pin-node='true']")
    );
    expect(topoNodes).toHaveLength(5);

    const assertNoOverlap = (nodes: Element[], cardW: number, cardH: number) => {
      const coords = nodes.map((el) =>
        parseTranslate(el.getAttribute("transform"))
      );
      for (let i = 0; i < coords.length; i++) {
        for (let j = i + 1; j < coords.length; j++) {
          const dx = Math.abs(coords[i].x - coords[j].x);
          const dy = Math.abs(coords[i].y - coords[j].y);
          const overlaps = dx < cardW && dy < cardH;
          expect(overlaps).toBe(false);
        }
      }
    };

    assertNoOverlap(topoNodes, 208, 52);

    // Chuyển sang Bản đồ GPS -> 3 thực thể sát/trùng tọa độ tự tách rời không đè lên nhau
    fireEvent.click(screen.getByRole("tab", { name: /Bản đồ GPS/i }));
    const gpsNodes = Array.from(
      container.querySelectorAll("g[data-pin-node='true']")
    );
    expect(gpsNodes).toHaveLength(3);
    assertNoOverlap(gpsNodes, 194, 50);

    // Chọn 1 thực thể và mở chế độ Tâm điểm Liên kết -> hiển thị nhãn quan hệ tiếng Việt rõ ràng
    fireEvent.click(gpsNodes[1]);
    expect(
      screen.getByLabelText("Chi tiết thực thể bản sao số")
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", {
        name: /Cô lập mạng liên kết của thực thể này/i,
      })
    );
    expect(screen.getAllByText("Thuộc tòa nhà").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Đặt tại").length).toBeGreaterThan(0);
  });
});
