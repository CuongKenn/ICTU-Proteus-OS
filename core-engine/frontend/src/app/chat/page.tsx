// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { AppShell } from "@/components/AppShell";
import { SsoEmbed } from "@/components/ui/SsoEmbed";

function ChatEmbedContent({ mattermostUrl }: { mattermostUrl: string }) {
  const searchParams = useSearchParams();
  const initialPath = searchParams?.get("path");

  return (
    <SsoEmbed
      baseUrl={mattermostUrl}
      ssoUrl={`${mattermostUrl}/oauth/gitlab/login`}
      title="Mattermost Chat"
      storageKey="sso_mattermost"
      initialPath={initialPath}
    />
  );
}

export default function ChatPage() {
  const mattermostUrl =
    process.env.NEXT_PUBLIC_MATTERMOST_URL || "http://chat.proteus.local";

  return (
    <AppShell>
      <Suspense
        fallback={
          <SsoEmbed
            baseUrl={mattermostUrl}
            ssoUrl={`${mattermostUrl}/oauth/gitlab/login`}
            title="Mattermost Chat"
            storageKey="sso_mattermost"
          />
        }
      >
        <ChatEmbedContent mattermostUrl={mattermostUrl} />
      </Suspense>
    </AppShell>
  );
}
