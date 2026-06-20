create extension if not exists pgcrypto with schema extensions;

create table if not exists public.app_sessions (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  ingredients jsonb not null default '[]'::jsonb,
  macro_targets jsonb,
  recipes jsonb not null default '[]'::jsonb,
  consent_notice_shown boolean not null default true
);

create table if not exists public.ingredient_scans (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references public.app_sessions(id) on delete cascade,
  created_at timestamptz not null default now(),
  quality_score numeric not null check (quality_score >= 0 and quality_score <= 1),
  ingredients jsonb not null default '[]'::jsonb,
  warnings text[] not null default '{}',
  model text not null
);

create table if not exists public.recipe_generations (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references public.app_sessions(id) on delete cascade,
  created_at timestamptz not null default now(),
  ingredients jsonb not null default '[]'::jsonb,
  macro_targets jsonb,
  recipes jsonb not null default '[]'::jsonb,
  status text not null check (status in ('generated', 'no_match', 'error')),
  message text not null default ''
);

create table if not exists public.nutrition_cache (
  key text primary key,
  ingredient text not null,
  macros_per_100g jsonb not null,
  provider text not null,
  updated_at timestamptz not null default now()
);

create index if not exists ingredient_scans_session_created_idx on public.ingredient_scans(session_id, created_at desc);
create index if not exists recipe_generations_session_created_idx on public.recipe_generations(session_id, created_at desc);

alter table public.app_sessions enable row level security;
alter table public.ingredient_scans enable row level security;
alter table public.recipe_generations enable row level security;
alter table public.nutrition_cache enable row level security;

revoke all on table public.app_sessions from anon, authenticated;
revoke all on table public.ingredient_scans from anon, authenticated;
revoke all on table public.recipe_generations from anon, authenticated;
revoke all on table public.nutrition_cache from anon, authenticated;

grant select, insert, update, delete on table public.app_sessions to service_role;
grant select, insert, update, delete on table public.ingredient_scans to service_role;
grant select, insert, update, delete on table public.recipe_generations to service_role;
grant select, insert, update, delete on table public.nutrition_cache to service_role;

do $$
begin
  if not exists (select 1 from pg_policies where schemaname = 'public' and tablename = 'app_sessions' and policyname = 'app_sessions_service_role_all') then
    create policy app_sessions_service_role_all on public.app_sessions for all to service_role using (true) with check (true);
  end if;
  if not exists (select 1 from pg_policies where schemaname = 'public' and tablename = 'ingredient_scans' and policyname = 'ingredient_scans_service_role_all') then
    create policy ingredient_scans_service_role_all on public.ingredient_scans for all to service_role using (true) with check (true);
  end if;
  if not exists (select 1 from pg_policies where schemaname = 'public' and tablename = 'recipe_generations' and policyname = 'recipe_generations_service_role_all') then
    create policy recipe_generations_service_role_all on public.recipe_generations for all to service_role using (true) with check (true);
  end if;
  if not exists (select 1 from pg_policies where schemaname = 'public' and tablename = 'nutrition_cache' and policyname = 'nutrition_cache_service_role_all') then
    create policy nutrition_cache_service_role_all on public.nutrition_cache for all to service_role using (true) with check (true);
  end if;
end $$;
