// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React from "react";
import { clsx } from "clsx";
import { ArrowUpRight } from "lucide-react";

interface AppIconProps {
  appName: string;
  subtitle?: string;
  icon: React.ReactNode;
  onClick?: () => void;
  isActive?: boolean;
  /** Optional rich gradient or tinted surface background for the icon badge */
  iconBg?: string;
  /** Optional small category or capability pill */
  tag?: string;
}

export const AppIcon: React.FC<AppIconProps> = ({
  appName,
  subtitle,
  icon,
  onClick,
  isActive = true,
  iconBg,
  tag,
}) => {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={!isActive}
      className={clsx(
        "card-interactive relative overflow-hidden text-left p-4 flex-row items-center gap-3.5 group w-full",
        isActive
          ? "cursor-pointer"
          : "opacity-55 cursor-not-allowed grayscale-[40%]"
      )}
    >
      <div
        style={
          iconBg
            ? {
                background: iconBg,
                boxShadow:
                  "inset 0 1px 1px rgba(255,255,255,0.42), 0 4px 10px rgba(15,23,42,0.12)",
              }
            : undefined
        }
        className={clsx(
          "w-12 h-12 rounded-2xl flex items-center justify-center shrink-0 transition-transform duration-200 group-hover:scale-105",
          iconBg
            ? "text-white [&_svg]:text-white"
            : "bg-paper-subtle border border-line group-hover:border-accent/35"
        )}
      >
        {icon}
      </div>

      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-[14.5px] font-semibold font-heading text-ink group-hover:text-accent transition-colors truncate">
            {appName}
          </span>
          {isActive && (
            <span
              className="w-1.5 h-1.5 rounded-full bg-emerald-500 shrink-0"
              aria-hidden="true"
            />
          )}
        </div>
        {subtitle && (
          <p className="text-xs text-muted truncate mt-0.5">{subtitle}</p>
        )}
        {tag && (
          <span className="inline-block mt-1.5 text-[10.5px] font-medium px-2 py-0.5 rounded-md bg-paper-subtle border border-line text-dim">
            {tag}
          </span>
        )}
      </div>

      <div className="w-8 h-8 rounded-xl bg-paper-subtle/70 group-hover:bg-accent-soft flex items-center justify-center shrink-0 transition-colors">
        <ArrowUpRight className="w-4 h-4 text-dim group-hover:text-accent group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-all" />
      </div>
    </button>
  );
};
