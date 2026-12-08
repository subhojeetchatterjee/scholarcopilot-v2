"use client";

import Link from "next/link";

import { ThemeToggle } from "@/components/ThemeToggle";

type SiteHeaderProps = {
  /** Which nav item is highlighted. */
  active?: "search" | "dashboard";
  /** Signed-in account, `null` when signed out, `undefined` while still checking. */
  account?: { email: string } | null;
  onSignOut?: () => void;
  isSigningOut?: boolean;
  /** Hide nav and account controls (e.g. on the sign-in pages). */
  minimal?: boolean;
};

export function SiteHeader({ active, account, onSignOut, isSigningOut = false, minimal = false }: SiteHeaderProps) {
  const initial = account?.email.trim().charAt(0).toUpperCase() || "?";

  return (
    <header className="site-header">
      <div className="site-header-inner">
        <Link className="brand" href="/" aria-label="ScholarCopilot home">
          <span className="brand-mark">S</span>
          <span>scholar<span className="brand-light">copilot</span></span>
          <span className="version">v2</span>
        </Link>

        {!minimal && account && (
          <nav className="header-nav" aria-label="Main">
            <Link href="/" aria-current={active === "search" ? "page" : undefined}>Search</Link>
            <Link href="/dashboard" aria-current={active === "dashboard" ? "page" : undefined}>Dashboard</Link>
          </nav>
        )}

        <div className="header-actions">
          {!minimal && (
            <span className="status-chip" title="Scavenger, Auditor and Matchmaker are ready">
              <span className="live-dot" aria-hidden="true" />
              Agents online
            </span>
          )}
          {!minimal && <span className="header-divider" aria-hidden="true" />}
          <ThemeToggle />
          {!minimal && account && (
            <>
              <span className="avatar" title={account.email} aria-label={`Signed in as ${account.email}`}>
                {initial}
              </span>
              <button type="button" className="header-button" onClick={onSignOut} disabled={isSigningOut}>
                {isSigningOut ? "Signing out…" : "Sign out"}
              </button>
            </>
          )}
          {!minimal && account === null && (
            <>
              <Link className="header-button" href="/signin">Sign in</Link>
              <Link className="header-button primary" href="/signup">Sign up</Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
