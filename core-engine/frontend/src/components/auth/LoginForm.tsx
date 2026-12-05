// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useState } from "react";
import { signIn } from "next-auth/react";
import { useSearchParams } from "next/navigation";
import { ShieldCheck, AlertCircle, ArrowRight, Lock } from "lucide-react";
import { useNotificationStore } from "@/store/notificationStore";
import { useLang } from "@/components/i18n/LanguageContext";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { LanguageToggle } from "@/components/i18n/LanguageToggle";
import Link from "next/link";

function ProteusMark() {
  return (
    <svg
      width="30"
      height="30"
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="shrink-0"
      aria-hidden="true"
    >
      <rect width="32" height="32" rx="9" fill="#2563EB" />
      <path
        d="M9 10.5L16 6.5L23 10.5V18.5L16 22.5L9 18.5V10.5Z"
        stroke="white"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <circle cx="16" cy="14.5" r="2.5" fill="white" />
      <path d="M16 22.5V26" stroke="white" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export const LoginForm: React.FC = () => {
  const searchParams = useSearchParams();
  const error = searchParams.get("error");
  const signupSuccess = searchParams.get("signup_success");
  const expired = searchParams.get("expired");
  const callbackUrl = searchParams.get("callbackUrl") || "/launchpad";
  const [isLoading, setIsLoading] = useState(false);
  const addToast = useNotificationStore((state) => state.addToast);
  const { t } = useLang();

  React.useEffect(() => {
    if (signupSuccess === "1") {
      addToast("success", "Đăng ký tổ chức thành công! Vui lòng đăng nhập.");
    }
    if (error === "RefreshAccessTokenError") {
      addToast("error", "Phiên làm việc hết hạn. Vui lòng đăng nhập lại.", 10000);
    } else if (expired === "true") {
      addToast("warning", "Phiên làm việc đã hết hạn. Vui lòng đăng nhập lại.");
    } else if (error === "InvalidEmailDomain") {
      addToast("error", "Đăng nhập thất bại. Vui lòng sử dụng email @ictu.edu.vn.", 10000);
    } else if (error) {
      addToast("error", "Đăng nhập không thành công. Vui lòng thử lại.");
    }
  }, [error, signupSuccess, expired, addToast]);

  const handleLogin = async () => {
    setIsLoading(true);
    await signIn("keycloak", { callbackUrl });
  };

  return (
    <div className="min-h-screen flex flex-col bg-paper text-ink relative overflow-hidden">
      {/* Subtle architectural blueprint grid backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,rgba(148,163,184,0.08)_1px,transparent_1px),linear-gradient(to_bottom,rgba(148,163,184,0.08)_1px,transparent_1px)] bg-[size:36px_36px]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-72 bg-[radial-gradient(60%_70%_at_50%_0%,rgba(37,99,235,0.09),transparent)]"
      />

      {/* Header */}
      <header className="relative z-10 h-16 flex items-center justify-between px-6 border-b border-line bg-paper-raised/90 backdrop-blur-sm">
        <Link href="/" className="flex items-center gap-2.5">
          <ProteusMark />
          <div className="flex flex-col leading-none">
            <span className="font-heading text-base font-bold tracking-tight text-ink">
              Proteus <span className="text-accent">OS</span>
            </span>
            <span className="text-[10px] font-semibold uppercase tracking-[0.12em] text-dim mt-0.5">
              Enterprise Portal
            </span>
          </div>
        </Link>
        <div className="flex items-center gap-2">
          <LanguageToggle />
          <ThemeToggle />
        </div>
      </header>

      {/* Centered Enterprise SSO Card */}
      <main className="relative z-10 flex-1 flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-[432px]">
          <div className="card p-8 sm:p-9 border-t-[3px] border-t-accent shadow-[var(--shadow-elevated)]">
            <div className="mb-7 pb-5 border-b border-line">
              <div className="flex items-center justify-between gap-3 mb-4">
                <div
                  className="w-10 h-10 rounded-xl flex items-center justify-center border border-line"
                  style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
                >
                  <Lock className="w-5 h-5" />
                </div>
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold uppercase tracking-wider border border-line bg-paper-subtle text-muted">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                  OIDC PKCE • SSO
                </span>
              </div>
              <h1 className="text-2xl font-heading font-bold tracking-tight text-ink">
                {t("auth.welcome")}
              </h1>
              <p className="text-sm text-muted mt-1.5 leading-relaxed">
                {t("auth.login_desc")}
              </p>
            </div>

            {error === "RefreshAccessTokenError" && (
              <div
                className="mb-6 p-3.5 rounded-lg flex items-start gap-2.5 border"
                style={{
                  background: "var(--rose-fill)",
                  borderColor: "rgba(190, 18, 60, 0.25)",
                }}
              >
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-error" />
                <p className="text-xs leading-relaxed text-error font-medium">
                  Phiên làm việc đã hết hạn. Dữ liệu đang nhập dở sẽ được tự động khôi phục sau khi đăng nhập lại.
                </p>
              </div>
            )}

            <div className="space-y-4">
              <button
                type="button"
                onClick={handleLogin}
                disabled={isLoading}
                className="btn-accent btn-lg w-full h-11 justify-between group"
              >
                <span className="flex items-center gap-2.5">
                  <ShieldCheck className="w-4 h-4" />
                  {t("auth.login_sso")}
                </span>
                {isLoading ? (
                  <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                ) : (
                  <ArrowRight className="w-4 h-4 group-hover:translate-x-0.5 transition-transform" />
                )}
              </button>

              <p className="text-center text-xs text-dim pt-1">
                {t("auth.protected")}
              </p>
            </div>

            <div className="mt-7 pt-5 border-t border-line text-center text-sm text-muted">
              Chưa có không gian tổ chức?{" "}
              <Link href="/signup" className="font-semibold text-accent hover:underline">
                {t("nav.signup")}
              </Link>
            </div>
          </div>

          <p className="mt-5 text-center text-xs text-dim tracking-wide">
            Protected by Proteus Identity • OAuth 2.0 / OIDC PKCE
          </p>
        </div>
      </main>
    </div>
  );
};
