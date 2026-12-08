"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { SiteHeader } from "@/components/SiteHeader";
import { createClient } from "@/lib/supabase/client";

export function AuthCard({ mode }: { mode: "signin" | "signup" }) {
  const isSignUp = mode === "signup";
  const isSupabaseConfigured = Boolean(
    process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY,
  );
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const authError = new URLSearchParams(window.location.search).get("error");
    if (authError === "google_auth_failed") {
      setError("Google sign-in could not be completed. Please try again.");
    } else if (authError === "not_approved") {
      setError("This Google account is not approved for ScholarCopilot. Ask the owner for access.");
    } else if (authError === "google_required") {
      setError("Use a Google account with a verified email to access ScholarCopilot.");
    }
  }, []);

  async function continueWithGoogle() {
    setIsLoading(true);
    setError("");
    try {
      const supabase = createClient();
      const next = new URLSearchParams(window.location.search).get("next") ?? "/dashboard";
      const callbackUrl = new URL("/auth/callback", window.location.origin);
      callbackUrl.searchParams.set("next", next);
      const { error: authError } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: {
          redirectTo: callbackUrl.toString(),
          queryParams: { prompt: "select_account" },
        },
      });
      if (authError) throw authError;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not start Google sign-in.");
      setIsLoading(false);
    }
  }

  return (
    <main className="auth-page shell">
      <SiteHeader minimal />
      <section className="auth-card">
        <span className="section-index">Private by design</span>
        <h1>{isSignUp ? "Start your next chapter." : "Welcome back."}</h1>
        <p>
          {isSignUp
            ? "Create your account securely with Google. Your first sign-in creates your ScholarCopilot account."
            : "Sign in with the Google account you used for your scholarship search."}
        </p>
        {!isSupabaseConfigured && (
          <div className="error-banner" role="status">
            Google sign-in is unavailable until Supabase is configured in frontend/.env.local.
          </div>
        )}
        {error && <div className="error-banner" role="alert">{error}</div>}
        <button
          className="google-button"
          type="button"
          onClick={continueWithGoogle}
          disabled={isLoading || !isSupabaseConfigured}
        >
          <GoogleMark />
          {isLoading ? "Connecting to Google…" : isSignUp ? "Sign up with Google" : "Continue with Google"}
        </button>
        <p className="auth-note">Only Google accounts with a verified email are accepted.</p>
        <p className="auth-switch">
          {isSignUp ? "Already have an account?" : "New to ScholarCopilot?"}{" "}
          <Link href={isSignUp ? "/signin" : "/signup"}>{isSignUp ? "Sign in" : "Create account"}</Link>
        </p>
      </section>
    </main>
  );
}

function GoogleMark() {
  return (
    <svg aria-hidden="true" viewBox="0 0 48 48" className="google-mark">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5Z" transform="translate(0 5)" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.27 5.47-4.76 7.16l7.73 6C44.42 38.03 47 31.95 47 24.55Z" transform="translate(0 0)" />
      <path fill="#FBBC05" d="M10.53 28.59a14.4 14.4 0 0 1 0-9.18l-7.98-6.19a23.9 23.9 0 0 0 0 21.56l7.98-6.19Z" transform="translate(0 0)" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.91-5.82l-7.73-6c-2.14 1.44-4.89 2.3-8.18 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48Z" transform="translate(0 -5)" />
    </svg>
  );
}
