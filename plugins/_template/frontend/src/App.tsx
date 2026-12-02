// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";

interface AppProps {
  subPath: string;
  navigate: (sub: string) => void;
}

export const TemplateModuleApp: React.FC<AppProps> = () => {
  return (
    <div className="p-6 space-y-4">
      <h1 className="text-xl font-bold">Template Module</h1>
      <p className="text-sm text-slate-600">
        Giao diện Micro-Frontend khởi đầu cho Plugin Proteus OS.
      </p>
    </div>
  );
};
