-- Invite-only access, replacing the auth.users trigger from 202612080001.
--
-- 1. Run this file in the Supabase SQL Editor.
-- 2. Dashboard → Authentication → Hooks → "Before User Created" → Postgres
--    function `public.before_user_created_allowlist` → enable.
-- 3. Approve accounts from the SQL Editor (never commit real emails):
--      insert into public.allowed_signup_emails (email) values ('someone@gmail.com');

create table if not exists public.allowed_signup_emails (
  email text primary key check (email = lower(btrim(email)) and email <> ''),
  created_at timestamptz not null default now()
);

alter table public.allowed_signup_emails enable row level security;

revoke all on public.allowed_signup_emails from anon, authenticated;
grant select, insert, update, delete on public.allowed_signup_emails to service_role;
-- Signed-in users may only check whether their own email is approved (used by the web app).
grant select on public.allowed_signup_emails to authenticated;

drop policy if exists "Users can check their own approval" on public.allowed_signup_emails;
create policy "Users can check their own approval"
  on public.allowed_signup_emails
  for select
  to authenticated
  using (email = lower((select auth.jwt()) ->> 'email'));

-- The trigger approach did not block Google signups; the Auth Hook is the supported mechanism.
drop trigger if exists enforce_signup_allowlist on auth.users;
drop function if exists public.enforce_signup_allowlist();

create or replace function public.before_user_created_allowlist(event jsonb)
returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  candidate text := lower(btrim(event -> 'user' ->> 'email'));
begin
  if candidate is null or candidate = '' or not exists (
    select 1 from public.allowed_signup_emails allowed where allowed.email = candidate
  ) then
    return jsonb_build_object(
      'error',
      jsonb_build_object(
        'http_code', 403,
        'message', 'This account is not approved for ScholarCopilot.'
      )
    );
  end if;
  return '{}'::jsonb;
end;
$$;

revoke all on function public.before_user_created_allowlist(jsonb) from public, anon, authenticated;
grant execute on function public.before_user_created_allowlist(jsonb) to supabase_auth_admin;
