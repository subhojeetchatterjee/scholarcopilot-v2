import type { User } from "@supabase/supabase-js";

export function isVerifiedGoogleUser(user: User | null | undefined): user is User {
  if (!user?.email || !user.email_confirmed_at) return false;
  const identity = user.identities?.find((item) => item.provider === "google");
  if (!identity || identity.identity_data?.email_verified === false) return false;
  const identityEmail = identity.identity_data?.email;
  return typeof identityEmail !== "string"
    || identityEmail.toLowerCase() === user.email.toLowerCase();
}
