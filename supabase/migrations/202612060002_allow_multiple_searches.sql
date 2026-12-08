alter table public.scholarship_searches
  drop constraint if exists scholarship_searches_user_id_key;

create index if not exists scholarship_searches_user_created_at_idx
  on public.scholarship_searches (user_id, created_at desc);
