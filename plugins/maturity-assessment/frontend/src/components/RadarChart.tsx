// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
import React from 'react';

export interface RadarPoint {
  axis: 'H' | 'P' | 'D' | 'I' | string;
  label: string;
  score_100: number;
  score_5: number;
}

const AXES_ORDER = ['H', 'P', 'D', 'I'] as const;

export const RadarChart: React.FC<{ data: RadarPoint[] }> = ({ data }) => {
  const size = 300;
  const cx = size / 2;
  const cy = size / 2;
  const radius = 98;
  const rings = [20, 40, 60, 80, 100];

  const byAxis: Record<string, RadarPoint> = {};
  for (const item of data) {
    byAxis[item.axis] = item;
  }

  const angles = AXES_ORDER.map((_, idx) => -Math.PI / 2 + (idx * Math.PI) / 2);

  const pointAt = (pct: number, idx: number) => {
    const r = (Math.max(0, Math.min(100, pct)) / 100) * radius;
    const x = cx + r * Math.cos(angles[idx]);
    const y = cy + r * Math.sin(angles[idx]);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  };

  const polygonPoints = AXES_ORDER.map((ax, idx) =>
    pointAt(byAxis[ax]?.score_100 ?? 0, idx)
  ).join(' ');

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12 }}>
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        role="img"
        aria-label="Biểu đồ Radar Độ chín Số HPDI 4 trục"
      >
        {rings.map((r) => (
          <polygon
            key={r}
            points={AXES_ORDER.map((_, idx) => pointAt(r, idx)).join(' ')}
            fill="none"
            stroke="rgba(148, 163, 184, 0.3)"
            strokeWidth={1}
          />
        ))}

        {AXES_ORDER.map((ax, idx) => {
          const endX = cx + radius * Math.cos(angles[idx]);
          const endY = cy + radius * Math.sin(angles[idx]);
          const labelX = cx + (radius + 26) * Math.cos(angles[idx]);
          const labelY = cy + (radius + 22) * Math.sin(angles[idx]);
          const val = byAxis[ax]?.score_100 ?? 0;
          return (
            <g key={ax}>
              <line
                x1={cx}
                y1={cy}
                x2={endX}
                y2={endY}
                stroke="rgba(148, 163, 184, 0.4)"
                strokeWidth={1}
              />
              <text
                x={labelX}
                y={labelY}
                textAnchor="middle"
                dominantBaseline="middle"
                fontSize={12}
                fontWeight={600}
                fill="currentColor"
              >
                {ax}: {val.toFixed(0)}
              </text>
            </g>
          );
        })}

        <polygon
          points={polygonPoints}
          fill="rgba(56, 189, 248, 0.25)"
          stroke="#0284c7"
          strokeWidth={2.5}
        />

        {AXES_ORDER.map((ax, idx) => {
          const pct = byAxis[ax]?.score_100 ?? 0;
          const [px, py] = pointAt(pct, idx).split(',').map(Number);
          return <circle key={ax} cx={px} cy={py} r={4.5} fill="#0284c7" />;
        })}
      </svg>
    </div>
  );
};
