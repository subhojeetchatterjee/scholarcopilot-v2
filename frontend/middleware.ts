import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

import type { Database } from "./lib/supabase/database.types";
import { isVerifiedGoogleUser } from "./lib/supabase/identity";

export async function middleware(request: NextRequest) {
  const pathname = request.nextUrl.pathname;
  const protectedPath = pathname === "/" || pathname.startsWith("/dashboard");
  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  if (!supabaseUrl || !supabaseAnonKey) {
    if (pathname === "/") {
      const signInUrl = new URL("/signin", request.url);
      signInUrl.searchParams.set("next", "/");
      return NextResponse.redirect(signInUrl);
    }
    if (pathname.startsWith("/dashboard")) {
      return new NextResponse("Supabase authentication is not configured.", { status: 503 });
    }
    return NextResponse.next({ request });
  }

  let response = NextResponse.next({ request });
  const supabase = createServerClient<Database>(supabaseUrl, supabaseAnonKey, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value));
        response = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
      },
    },
  });
  const { data: { user }, error } = await supabase.auth.getUser();
  const missingOrExpiredSession = error
    && (error.name === "AuthSessionMissingError" || error.status === 401 || error.status === 403);
  if (error && !missingOrExpiredSession) {
    return new NextResponse("Could not verify the sign-in session.", { status: 502 });
  }

  const signedInUser = !error && isVerifiedGoogleUser(user) ? user : null;
  if (protectedPath && !signedInUser) {
    const signInUrl = new URL("/signin", request.url);
    signInUrl.searchParams.set("next", `${pathname}${request.nextUrl.search}`);
    if (user && !isVerifiedGoogleUser(user)) {
      signInUrl.searchParams.set("error", "google_required");
    }
    return NextResponse.redirect(signInUrl);
  }
  if (signedInUser) {
    // Only emails in public.allowed_signup_emails may use the app. RLS lets a user
    // see only their own row, so an empty result means "not approved".
    const { data: approval, error: approvalError } = await supabase
      .from("allowed_signup_emails")
      .select("email")
      .limit(1);
    if (approvalError) {
      return new NextResponse("Could not verify account access.", { status: 503 });
    }
    if (!approval || approval.length === 0) {
      await supabase.auth.signOut();
      const redirect = NextResponse.redirect(new URL("/signin?error=not_approved", request.url));
      response.cookies.getAll().forEach((cookie) => redirect.cookies.set(cookie));
      return redirect;
    }
  }

  if ((pathname === "/signin" || pathname === "/signup") && signedInUser) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }
  return response;
}

export const config = {
  matcher: ["/", "/dashboard/:path*", "/signin", "/signup"],
};
