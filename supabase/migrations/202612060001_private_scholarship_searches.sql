create table public.scholarship_searches (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  profile jsonb not null check (jsonb_typeof(profile) = 'object'),
  status text not null default 'in_progress'
    check (status in ('in_progress', 'completed', 'failed')),
  result jsonb,
  failure_message text,
  created_at timestamptz not null default now(),
  completed_at timestamptz,
  constraint completed_search_has_result
    check (status <> 'completed' or (result is not null and completed_at is not null))
);

create index scholarship_searches_user_created_at_idx
  on public.scholarship_searches (user_id, created_at desc);

alter table public.scholarship_searches enable row level security;

create policy "Users can read their own scholarship search"
  on public.scholarship_searches
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

revoke all on public.scholarship_searches from anon, authenticated;
grant select on public.scholarship_searches to authenticated;
grant all on public.scholarship_searches to service_role;
