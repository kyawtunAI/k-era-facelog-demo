-- K-Era FaceLog: check-in only, Thailand time (Asia/Bangkok).
-- Run once in Supabase: SQL Editor -> New query -> paste -> Run. Safe to run twice.

begin;

-- 1. No more check-outs
delete from public.attendance where event_type = 'check_out';

alter table public.attendance alter column event_type set default 'check_in';
alter table public.attendance drop constraint if exists attendance_event_type_check;
alter table public.attendance
  add constraint attendance_event_type_check check (event_type = 'check_in');

alter table public.attendance drop constraint if exists attendance_status_matches_event;
alter table public.attendance
  add constraint attendance_status_matches_event check (status is not null);

-- 2. Sample company: clear its history; the backend regenerates it on Bangkok times
delete from public.attendance a
using public.employees e
where e.id = a.employee_id and e.is_sample;

-- 3. Daily view: Bangkok dates, no check_out column
drop view if exists public.daily_attendance;
create view public.daily_attendance
with (security_invoker = true) as
select
  (a.created_at at time zone 'Asia/Bangkok')::date                    as day,
  e.id                                                                as employee_id,
  e.full_name,
  e.department,
  e.position,
  e.is_sample,
  min(a.created_at)                                                   as check_in,
  (array_agg(a.status order by a.created_at))[1]                      as status
from public.attendance a
join public.employees e on e.id = a.employee_id
group by 1, e.id;

revoke all on table public.daily_attendance from anon, authenticated;
grant select on table public.daily_attendance to service_role;

commit;

-- Check: expect check_outs_0 = 0 and view_has_check_out_0 = 0
select
  (select count(*) from public.attendance where event_type <> 'check_in')   as check_outs_0,
  (select count(*) from information_schema.columns
     where table_name = 'daily_attendance' and column_name = 'check_out')   as view_has_check_out_0;
