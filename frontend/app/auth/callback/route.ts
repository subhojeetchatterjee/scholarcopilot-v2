import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import type { Database } from "@/lib/supabase/database.types";

export async function GET(request: NextRequest) {
  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  if (!supabaseUrl || !supabaseAnonKey) {
    return new NextResponse("Supabase authentication is not configured.", { status: 503 });
  }

  const cookieStore = await cookies();
  const supabase = createServerClient<Database>(supabaseUrl, supabaseAnonKey, {
    cookies: {
      getAll: () => cookieStore.getAll(),
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value, options }) => cookieStore.set(name, value, options));
      },
    },
  });

  const params = request.nextUrl.searchParams;
  const providerError = params.get("error_description") ?? params.get("error");
  if (providerError) {
    // Supabase reports a signup blocked by the allowlist trigger as a database error.
    const notApproved = /database error|not approved/i.test(providerError);
    return NextResponse.redirect(
      new URL(`/signin?error=${notApproved ? "not_approved" : "google_auth_failed"}`, request.url),
    );
  }

  const code = params.get("code");
  if (!code) {
    return NextResponse.redirect(new URL("/signin?error=google_auth_failed", request.url));
  }

  const { error } = await supabase.auth.exchangeCodeForSession(code);
  if (error) {
    return NextResponse.redirect(new URL("/signin?error=google_auth_failed", request.url));
  }

  const requestedNext = request.nextUrl.searchParams.get("next");
  const next = requestedNext
    && requestedNext.startsWith("/")
    && !requestedNext.startsWith("//")
    && !requestedNext.includes("\\")
    ? requestedNext
    : "/dashboard";
  return NextResponse.redirect(new URL(next, request.url));
}
