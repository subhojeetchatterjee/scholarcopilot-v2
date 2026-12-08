-- Only emails listed in public.allowed_signup_emails may create an account.
-- Google OAuth "Testing" mode is not relied on: if the consent screen is ever
-- published, Supabase still refuses to create users that are not approved.
--
-- Approve an account (run in the SQL Editor; never commit real emails):
--   insert into public.allowed_signup_emails (email) values ('someone@gmail.com');

create table if not exists public.allowed_signup_emails (
  email text primary key check (email = lower(btrim(email)) and email <> ''),
  created_at timestamptz not null default now()
);

-- Not readable or writable through the public API; managed from the SQL Editor only.
alter table public.allowed_signup_emails enable row level security;
revoke all on public.allowed_signup_emails from anon, authenticated;
grant all on public.allowed_signup_emails to service_role;

create or replace function public.enforce_signup_allowlist()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if new.email is null or not exists (
    select 1
    from public.allowed_signup_emails allowed
    where allowed.email = lower(btrim(new.email))
  ) then
    raise exception 'This account is not approved for ScholarCopilot.'
      using errcode = 'P0001';
  end if;
  return new;
end;
$$;

revoke all on function public.enforce_signup_allowlist() from public, anon, authenticated;

drop trigger if exists enforce_signup_allowlist on auth.users;
create trigger enforce_signup_allowlist
  before insert on auth.users
  for each row execute function public.enforce_signup_allowlist();
