-- K-Era FaceLog demo: database schema
-- Run once in each Supabase project: Dashboard -> SQL Editor -> paste -> Run.
-- Safe to run again: everything uses "if not exists" / "create or replace".
--
-- Security model: Row Level Security is ON with NO policies, and the browser roles
-- (anon, authenticated) have no grants. Only the backend, using the service_role key,
-- can read or write. The browser's publishable key is used for owner sign-in only.

-- ---------------------------------------------------------------------------
-- 1. Extensions
-- ---------------------------------------------------------------------------
create extension if not exists vector with schema extensions;

-- ---------------------------------------------------------------------------
-- 2. Tables
-- ---------------------------------------------------------------------------
create table if not exists public.employees (
  id              uuid primary key default gen_random_uuid(),
  full_name       text not null check (char_length(full_name) between 1 and 80),
  department      text not null check (char_length(department) between 1 and 40),
  position        text check (char_length(position) <= 60),
  phone           text check (char_length(phone) <= 30),
  face_embedding  extensions.vector(128),            -- L2-normalized SFace vector
  photo_path      text,                              -- faces/{id}.jpg
  is_sample       boolean not null default false,    -- "Golden Lotus Trading" sample people
  consent_at      timestamptz,
  created_at      timestamptz not null default now(),
  expires_at      timestamptz,                       -- real users: created_at + 7 days
  -- Real users must have a face and consent; sample people have neither.
  constraint employees_real_has_face check (is_sample or face_embedding is not null),
  constraint employees_real_has_consent check (is_sample or consent_at is not null)
);

create table if not exists public.attendance (
  id           uuid primary key default gen_random_uuid(),
  employee_id  uuid not null references public.employees (id) on delete cascade,
  event_type   text not null check (event_type in ('check_in', 'check_out')),
  status       text check (status in ('on_time', 'late')),
  similarity   real,
  created_at   timestamptz not null default now(),
  -- check-ins always have a status, check-outs never do
  constraint attendance_status_matches_event check ((event_type = 'check_in') = (status is not null))
);

create index if not exists attendance_employee_time_idx
  on public.attendance (employee_id, created_at desc);
create index if not exists attendance_time_idx
  on public.attendance (created_at);
create index if not exists employees_expires_idx
  on public.employees (expires_at) where expires_at is not null;

create table if not exists public.rate_limits (
  key           text not null,          -- e.g. scan:{ip-hash}
  window_start  timestamptz not null,
  count         int not null default 0,
  primary key (key, window_start)
);

-- ---------------------------------------------------------------------------
-- 3. Row Level Security: on, with no policies (browser roles see nothing)
-- ---------------------------------------------------------------------------
alter table public.employees   enable row level security;
alter table public.attendance  enable row level security;
alter table public.rate_limits enable row level security;

revoke all on table public.employees, public.attendance, public.rate_limits
  from anon, authenticated;

-- The backend (service_role) needs explicit grants: newer Supabase projects
-- no longer grant table access to API roles automatically.
grant usage on schema public to service_role;
grant select, insert, update, delete
  on table public.employees, public.attendance, public.rate_limits
  to service_role;

-- ---------------------------------------------------------------------------
-- 4. View: one row per employee per day (Asia/Yangon date)
--    Used by both dashboards and every AI assistant tool.
--    security_invoker = true makes the view respect RLS of the caller.
--    The time zone matches the backend's TIMEZONE setting.
-- ---------------------------------------------------------------------------
create or replace view public.daily_attendance
with (security_invoker = true) as
select
  (a.created_at at time zone 'Asia/Yangon')::date                     as day,
  e.id                                                                as employee_id,
  e.full_name,
  e.department,
  e.position,
  e.is_sample,
  min(a.created_at) filter (where a.event_type = 'check_in')          as check_in,
  max(a.created_at) filter (where a.event_type = 'check_out')         as check_out,
  (array_agg(a.status order by a.created_at)
     filter (where a.event_type = 'check_in'))[1]                     as status
from public.attendance a
join public.employees e on e.id = a.employee_id
group by 1, e.id;

revoke all on table public.daily_attendance from anon, authenticated;
grant select on table public.daily_attendance to service_role;

-- ---------------------------------------------------------------------------
-- 5. Functions (callable by the backend only)
-- ---------------------------------------------------------------------------

-- Closest real (non-sample) employee to a face vector, if similar enough.
-- similarity = cosine similarity = 1 - cosine distance (<=>).
-- With at most a few hundred people, an exact scan is fast; no vector index needed.
create or replace function public.match_face(
  query extensions.vector(128),
  min_similarity double precision default 0.363
)
returns table (
  id          uuid,
  full_name   text,
  department  text,
  "position"  text,
  similarity  double precision
)
language sql
stable
set search_path = public, extensions
as $$
  select m.id, m.full_name, m.department, m.position, m.similarity
  from (
    select e.id, e.full_name, e.department, e.position,
           1 - (e.face_embedding <=> query) as similarity
    from public.employees e
    where not e.is_sample
      and e.face_embedding is not null
    order by e.face_embedding <=> query
    limit 1
  ) m
  where m.similarity >= min_similarity;
$$;

-- Count one hit for a key in the current fixed window.
-- Returns true if still within the limit, false if over it.
create or replace function public.hit_rate_limit(
  p_key text,
  p_window_seconds int,
  p_max int
)
returns boolean
language plpgsql
set search_path = public
as $$
declare
  w timestamptz := to_timestamp(
    floor(extract(epoch from now()) / p_window_seconds) * p_window_seconds
  );
  c int;
begin
  insert into public.rate_limits as r (key, window_start, count)
  values (p_key, w, 1)
  on conflict (key, window_start) do update set count = r.count + 1
  returning r.count into c;
  return c <= p_max;
end;
$$;

revoke all on function public.match_face(extensions.vector, double precision)
  from public, anon, authenticated;
revoke all on function public.hit_rate_limit(text, int, int)
  from public, anon, authenticated;
grant execute on function public.match_face(extensions.vector, double precision) to service_role;
grant execute on function public.hit_rate_limit(text, int, int) to service_role;

-- ---------------------------------------------------------------------------
-- 6. Storage: private bucket for face thumbnails (JPEG, max 200 KB)
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('faces', 'faces', false, 200000, array['image/jpeg'])
on conflict (id) do nothing;

-- ---------------------------------------------------------------------------
-- 7. Check: this result should show 3 tables, 1 view, 2 functions, 1 bucket, 1 grant
-- ---------------------------------------------------------------------------
select
  (select count(*) from information_schema.tables
     where table_schema = 'public'
       and table_name in ('employees', 'attendance', 'rate_limits')
       and table_type = 'BASE TABLE')                                      as tables_ok_3,
  (select count(*) from information_schema.views
     where table_schema = 'public' and table_name = 'daily_attendance')    as views_ok_1,
  (select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace
     where n.nspname = 'public'
       and p.proname in ('match_face', 'hit_rate_limit'))                  as functions_ok_2,
  (select count(*) from storage.buckets where id = 'faces' and not public) as private_bucket_ok_1,
  (select count(*) from (select 1 where has_table_privilege(
     'service_role', 'public.employees', 'select')) g)                     as backend_grant_ok_1;
