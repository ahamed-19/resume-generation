-- Non-destructive schema alignment for AI Resume Studio's three application tables.
-- Run in the Supabase SQL Editor as a project administrator.
-- Existing rows/tables are never dropped. Application traffic uses the anon key
-- plus the signed-in user's JWT; never use a service-role key in the app.

create table if not exists public.profiles (
    id uuid primary key,
    user_id uuid not null references auth.users(id) on delete cascade,
    full_name text not null default '',
    email text not null default '',
    profile_data jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- Additively align an existing profiles table without deleting profile data.
alter table public.profiles
    add column if not exists id uuid default gen_random_uuid(),
    add column if not exists user_id uuid,
    add column if not exists full_name text not null default '',
    add column if not exists email text not null default '',
    add column if not exists phone text not null default '',
    add column if not exists location text not null default '',
    add column if not exists linkedin text not null default '',
    add column if not exists github text not null default '',
    add column if not exists portfolio text not null default '',
    add column if not exists professional_summary text not null default '',
    add column if not exists career_objective text not null default '',
    add column if not exists target_role text not null default '',
    add column if not exists profile_data jsonb not null default '{}'::jsonb,
    add column if not exists created_at timestamptz not null default now(),
    add column if not exists updated_at timestamptz not null default now();

-- Existing account-profile rows whose primary ID already equals auth.users.id
-- can be safely associated with that same account. Other rows are untouched.
update public.profiles p
set user_id = p.id
where p.user_id is null
  and exists (select 1 from auth.users u where u.id = p.id);

create unique index if not exists profiles_id_unique_idx
    on public.profiles(id);

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conrelid = 'public.profiles'::regclass
          and conname = 'profiles_user_id_auth_users_fkey'
    ) then
        alter table public.profiles
            add constraint profiles_user_id_auth_users_fkey
            foreign key (user_id) references auth.users(id) on delete cascade not valid;
    end if;
end;
$$;

create table if not exists public.resumes (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    profile_id uuid,
    generation_id uuid not null default gen_random_uuid(),
    title text not null,
    file_name text not null,
    mime_type text not null,
    template_name text not null default '',
    storage_path text not null unique,
    created_at timestamptz not null default now()
);

create table if not exists public.cover_letters (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    profile_id uuid,
    generation_id uuid not null default gen_random_uuid(),
    title text not null,
    file_name text not null,
    mime_type text not null,
    template_name text not null default '',
    storage_path text not null unique,
    created_at timestamptz not null default now()
);

-- These ALTERs add the app's metadata fields to existing tables. Legacy columns
-- and records are retained; new application inserts supply all listed fields.
alter table public.resumes
    add column if not exists id uuid default gen_random_uuid(),
    add column if not exists user_id uuid,
    add column if not exists profile_id uuid,
    add column if not exists generation_id uuid not null default gen_random_uuid(),
    add column if not exists title text not null default '',
    add column if not exists file_name text not null default '',
    add column if not exists mime_type text not null default 'application/pdf',
    add column if not exists template_name text not null default '',
    add column if not exists storage_path text not null default '',
    add column if not exists created_at timestamptz not null default now();

alter table public.cover_letters
    add column if not exists id uuid default gen_random_uuid(),
    add column if not exists user_id uuid,
    add column if not exists profile_id uuid,
    add column if not exists generation_id uuid not null default gen_random_uuid(),
    add column if not exists title text not null default '',
    add column if not exists file_name text not null default '',
    add column if not exists mime_type text not null default 'application/pdf',
    add column if not exists template_name text not null default '',
    add column if not exists storage_path text not null default '',
    add column if not exists created_at timestamptz not null default now();

create unique index if not exists resumes_id_unique_idx on public.resumes(id);
create unique index if not exists cover_letters_id_unique_idx on public.cover_letters(id);
create index if not exists resumes_user_created_idx on public.resumes(user_id, created_at desc);
create index if not exists cover_letters_user_created_idx
    on public.cover_letters(user_id, created_at desc);

alter table public.profiles enable row level security;
alter table public.resumes enable row level security;
alter table public.cover_letters enable row level security;

revoke all on public.profiles, public.resumes, public.cover_letters from public, anon;
grant usage on schema public to authenticated;
grant select, insert, update, delete on public.profiles to authenticated;
grant select, insert, update, delete on public.resumes to authenticated;
grant select, insert, update, delete on public.cover_letters to authenticated;

drop policy if exists "AI Resume Studio owner profiles" on public.profiles;
create policy "AI Resume Studio owner profiles" on public.profiles
for all to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

-- Restrictive policies make owner checks apply even if an older permissive policy
-- exists on one of these tables.
drop policy if exists "AI Resume Studio restrictive profile owner" on public.profiles;
create policy "AI Resume Studio restrictive profile owner" on public.profiles
as restrictive
for all to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

drop policy if exists "AI Resume Studio owner resumes" on public.resumes;
create policy "AI Resume Studio owner resumes" on public.resumes
for all to authenticated
using ((select auth.uid()) = user_id)
with check (
    (select auth.uid()) = user_id
    and split_part(storage_path, '/', 1) = (select auth.uid())::text
    and (
        profile_id is null
        or exists (
            select 1 from public.profiles p
            where p.id = resumes.profile_id and p.user_id = (select auth.uid())
        )
    )
);

drop policy if exists "AI Resume Studio restrictive resume owner" on public.resumes;
create policy "AI Resume Studio restrictive resume owner" on public.resumes
as restrictive
for all to authenticated
using (
    (select auth.uid()) = user_id
    and split_part(storage_path, '/', 1) = (select auth.uid())::text
)
with check (
    (select auth.uid()) = user_id
    and split_part(storage_path, '/', 1) = (select auth.uid())::text
);

drop policy if exists "AI Resume Studio owner cover letters" on public.cover_letters;
create policy "AI Resume Studio owner cover letters" on public.cover_letters
for all to authenticated
using ((select auth.uid()) = user_id)
with check (
    (select auth.uid()) = user_id
    and split_part(storage_path, '/', 1) = (select auth.uid())::text
    and (
        profile_id is null
        or exists (
            select 1 from public.profiles p
            where p.id = cover_letters.profile_id and p.user_id = (select auth.uid())
        )
    )
);

drop policy if exists "AI Resume Studio restrictive cover letter owner" on public.cover_letters;
create policy "AI Resume Studio restrictive cover letter owner" on public.cover_letters
as restrictive
for all to authenticated
using (
    (select auth.uid()) = user_id
    and split_part(storage_path, '/', 1) = (select auth.uid())::text
)
with check (
    (select auth.uid()) = user_id
    and split_part(storage_path, '/', 1) = (select auth.uid())::text
);

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
    'resume-documents',
    'resume-documents',
    false,
    10485760,
    array[
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    ]
)
on conflict (id) do update
set public = false,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "AI Resume Studio read own files" on storage.objects;
create policy "AI Resume Studio read own files" on storage.objects
for select to authenticated
using (
    bucket_id = 'resume-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

drop policy if exists "AI Resume Studio upload own files" on storage.objects;
create policy "AI Resume Studio upload own files" on storage.objects
for insert to authenticated
with check (
    bucket_id = 'resume-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

drop policy if exists "AI Resume Studio delete own files" on storage.objects;
create policy "AI Resume Studio delete own files" on storage.objects
for delete to authenticated
using (
    bucket_id = 'resume-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

drop policy if exists "AI Resume Studio restrictive storage owner" on storage.objects;
create policy "AI Resume Studio restrictive storage owner" on storage.objects
as restrictive
for all to authenticated
using (
    bucket_id = 'resume-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
)
with check (
    bucket_id = 'resume-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
);
