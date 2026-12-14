-- DanceFlow AI - PostgreSQL Row Level Security
-- Applied by Alembic revision 0002 (Postgres only), or run manually in the Supabase SQL editor.
-- Defense in depth: the FastAPI layer applies the same rules (app/core/permissions.py).
--
-- Identity comes from the JWT claims Supabase (or the backend, when DB_ENFORCE_RLS=true) places in
-- request.jwt.claims. `sub` maps to profiles.auth_user_id.

do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then
    create role authenticated nologin;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'anon') then
    create role anon nologin;
  end if;
end $$;

grant usage on schema public to authenticated;
grant select, insert, update, delete on all tables in schema public to authenticated;
alter default privileges in schema public grant select, insert, update, delete on tables to authenticated;
-- anon gets nothing.

-- ---------------------------------------------------------------- helper functions
create or replace function public.df_auth_sub() returns text
language sql stable as $$
  select coalesce(nullif(current_setting('request.jwt.claims', true), ''), '{}')::json ->> 'sub'
$$;

create or replace function public.df_me() returns public.profiles
language sql stable security definer set search_path = public as $$
  select * from public.profiles where auth_user_id = public.df_auth_sub() and deleted_at is null and is_active limit 1
$$;

create or replace function public.df_profile_id() returns uuid
language sql stable security definer set search_path = public as $$ select (public.df_me()).id $$;

create or replace function public.df_org_id() returns uuid
language sql stable security definer set search_path = public as $$ select (public.df_me()).organization_id $$;

create or replace function public.df_role() returns text
language sql stable security definer set search_path = public as $$ select (public.df_me()).role $$;

create or replace function public.df_branch_ids() returns uuid[]
language sql stable security definer set search_path = public as $$
  select case when public.df_role() = 'owner' then
           array(select id from public.branches where organization_id = public.df_org_id())
         else
           array(select branch_id from public.user_branch_roles where profile_id = public.df_profile_id()
                 union select primary_branch_id from public.profiles where id = public.df_profile_id() and primary_branch_id is not null)
         end
$$;

create or replace function public.df_dept_ids() returns uuid[]
language sql stable security definer set search_path = public as $$
  select array(select department_id from public.user_branch_roles
               where profile_id = public.df_profile_id() and department_id is not null
               union select department_id from public.profiles where id = public.df_profile_id() and role = 'department_head'
                     and department_id is not null)
$$;

create or replace function public.df_can_branch(b uuid) returns boolean
language sql stable as $$ select public.df_role() = 'owner' or b = any(public.df_branch_ids()) $$;

-- ---------------------------------------------------------------- enable RLS + org isolation everywhere
do $$
declare t text;
begin
  foreach t in array array[
    'branches','profiles','user_branch_roles','departments','clients','projects','project_members','project_milestones',
    'tasks','task_assignments','task_comments','task_submissions','media_files','events','event_assignments','event_milestones',
    'studios','studio_bookings','students','student_batches','batch_enrollments','attendance_records','attendance_corrections',
    'memberships','payments','notifications','notification_logs','notification_preferences','audit_logs','automation_rules',
    'ai_interaction_logs'
  ] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('drop policy if exists org_isolation on public.%I', t);
    execute format('create policy org_isolation on public.%I as permissive for all to authenticated
                    using (organization_id = public.df_org_id()) with check (organization_id = public.df_org_id())', t);
  end loop;
end $$;

alter table public.organizations enable row level security;
drop policy if exists org_self on public.organizations;
create policy org_self on public.organizations for select to authenticated using (id = public.df_org_id());
drop policy if exists org_owner_update on public.organizations;
create policy org_owner_update on public.organizations for update to authenticated
  using (id = public.df_org_id() and public.df_role() = 'owner');

-- ---------------------------------------------------------------- branch scoping (restrictive = AND-ed with org_isolation)
do $$
declare t text;
begin
  foreach t in array array['studios','studio_bookings','students','student_batches','attendance_records','memberships','payments']
  loop
    execute format('drop policy if exists branch_scope on public.%I', t);
    execute format('create policy branch_scope on public.%I as restrictive for all to authenticated
                    using (public.df_can_branch(branch_id)) with check (public.df_can_branch(branch_id))', t);
  end loop;
end $$;

drop policy if exists branch_scope on public.branches;
create policy branch_scope on public.branches as restrictive for select to authenticated using (public.df_can_branch(id));
drop policy if exists branch_owner_write on public.branches;
create policy branch_owner_write on public.branches as restrictive for insert to authenticated with check (public.df_role() = 'owner');
drop policy if exists branch_owner_update on public.branches;
create policy branch_owner_update on public.branches as restrictive for update to authenticated using (public.df_role() = 'owner');

drop policy if exists dept_scope on public.departments;
create policy dept_scope on public.departments as restrictive for select to authenticated using (public.df_can_branch(branch_id));
drop policy if exists dept_owner_write on public.departments;
create policy dept_owner_write on public.departments as restrictive for insert to authenticated with check (public.df_role() = 'owner');

-- students / attendance: front desk roles only (plus instructors reading their own batches)
drop policy if exists student_roles on public.students;
create policy student_roles on public.students as restrictive for all to authenticated
  using (public.df_role() in ('owner','branch_manager','receptionist'));
drop policy if exists attendance_roles on public.attendance_records;
create policy attendance_roles on public.attendance_records as restrictive for all to authenticated
  using (public.df_role() in ('owner','branch_manager','receptionist')
         or batch_id in (select id from public.student_batches where instructor_id = public.df_profile_id()));

-- ---------------------------------------------------------------- work items
drop policy if exists task_scope on public.tasks;
create policy task_scope on public.tasks as restrictive for all to authenticated using (
  case public.df_role()
    when 'owner' then true
    when 'branch_manager' then branch_id = any(public.df_branch_ids())
    when 'department_head' then department_id = any(public.df_dept_ids()) or manager_id = public.df_profile_id()
    when 'employee' then assignee_id = public.df_profile_id()
                         or id in (select task_id from public.task_assignments where profile_id = public.df_profile_id())
    else false end);

drop policy if exists project_scope on public.projects;
create policy project_scope on public.projects as restrictive for all to authenticated using (
  case public.df_role()
    when 'owner' then true
    when 'branch_manager' then branch_id = any(public.df_branch_ids())
    when 'department_head' then department_id = any(public.df_dept_ids()) or manager_id = public.df_profile_id()
    when 'employee' then id in (select project_id from public.project_members where profile_id = public.df_profile_id())
    else false end);

drop policy if exists submission_scope on public.task_submissions;
create policy submission_scope on public.task_submissions as restrictive for all to authenticated using (
  case public.df_role()
    when 'owner' then true
    when 'branch_manager' then branch_id = any(public.df_branch_ids())
    when 'department_head' then department_id = any(public.df_dept_ids())
    when 'employee' then submitted_by = public.df_profile_id()
    else false end);

drop policy if exists event_scope on public.events;
create policy event_scope on public.events as restrictive for all to authenticated using (
  case public.df_role()
    when 'owner' then true
    when 'branch_manager' then branch_id = any(public.df_branch_ids())
    when 'receptionist' then branch_id = any(public.df_branch_ids())
    when 'department_head' then department_id = any(public.df_dept_ids())
                                or id in (select event_id from public.event_assignments where profile_id = public.df_profile_id())
    else id in (select event_id from public.event_assignments where profile_id = public.df_profile_id()) end);

-- ---------------------------------------------------------------- personal data
drop policy if exists own_notifications on public.notifications;
create policy own_notifications on public.notifications as restrictive for all to authenticated
  using (recipient_id = public.df_profile_id() or public.df_role() = 'owner');
drop policy if exists own_prefs on public.notification_preferences;
create policy own_prefs on public.notification_preferences as restrictive for all to authenticated
  using (profile_id = public.df_profile_id());
drop policy if exists own_logs on public.notification_logs;
create policy own_logs on public.notification_logs as restrictive for all to authenticated
  using (recipient_id = public.df_profile_id() or public.df_role() = 'owner');
drop policy if exists own_ai on public.ai_interaction_logs;
create policy own_ai on public.ai_interaction_logs as restrictive for all to authenticated
  using (profile_id = public.df_profile_id() or public.df_role() = 'owner');
drop policy if exists audit_read on public.audit_logs;
create policy audit_read on public.audit_logs as restrictive for select to authenticated
  using (public.df_role() = 'owner' or (public.df_role() = 'branch_manager' and branch_id = any(public.df_branch_ids()))
         or actor_id = public.df_profile_id());
drop policy if exists profile_password_hidden on public.profiles;
-- password_hash is only used in local auth mode; never expose it through PostgREST:
revoke select (password_hash) on public.profiles from authenticated;

-- ---------------------------------------------------------------- storage (Supabase only)
-- Private bucket: create in dashboard as `danceflow-media` with public = false.
-- The backend issues signed URLs with the service-role key, so no storage.objects policies are granted to clients.
