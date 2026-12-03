-- Additive alignment for the existing AI Resume Studio Supabase tables.
-- Review this script and apply it manually in the Supabase SQL Editor.
-- It does not create, drop, or rewrite existing tables or records.

begin;

-- The app stores profile fields not represented by the existing columns here.
-- Existing education/skills/experience/projects JSONB values remain unchanged.
alter table public.profiles
    add column if not exists profile_metadata jsonb not null default '{}'::jsonb;

-- id is the account UUID and is used as the profile upsert conflict target.
create unique index if not exists profiles_id_unique_idx
    on public.profiles (id);
create index if not exists resumes_user_created_idx
    on public.resumes (user_id, created_at desc);
create index if not exists cover_letters_user_created_idx
    on public.cover_letters (user_id, created_at desc);

alter table public.profiles enable row level security;
alter table public.resumes enable row level security;
alter table public.cover_letters enable row level security;

revoke all on public.profiles, public.resumes, public.cover_letters from public, anon;
grant usage on schema public to authenticated;
grant select, insert, update, delete on public.profiles to authenticated;
grant select, insert, update, delete on public.resumes to authenticated;
grant select, insert, update, delete on public.cover_letters to authenticated;

drop policy if exists "ai_resume_studio_profiles_owner" on public.profiles;
create policy "ai_resume_studio_profiles_owner"
    on public.profiles for all to authenticated
    using ((select auth.uid()) = id)
    with check ((select auth.uid()) = id);
drop policy if exists "ai_resume_studio_profiles_owner_restrictive" on public.profiles;
create policy "ai_resume_studio_profiles_owner_restrictive"
    on public.profiles as restrictive for all to authenticated
    using ((select auth.uid()) = id)
    with check ((select auth.uid()) = id);

drop policy if exists "ai_resume_studio_resumes_owner" on public.resumes;
create policy "ai_resume_studio_resumes_owner"
    on public.resumes for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);
drop policy if exists "ai_resume_studio_resumes_owner_restrictive" on public.resumes;
create policy "ai_resume_studio_resumes_owner_restrictive"
    on public.resumes as restrictive for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

drop policy if exists "ai_resume_studio_cover_letters_owner" on public.cover_letters;
create policy "ai_resume_studio_cover_letters_owner"
    on public.cover_letters for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);
drop policy if exists "ai_resume_studio_cover_letters_owner_restrictive"
    on public.cover_letters;
create policy "ai_resume_studio_cover_letters_owner_restrictive"
    on public.cover_letters as restrictive for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

commit;
