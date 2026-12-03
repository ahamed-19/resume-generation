-- Run in Supabase SQL Editor as a project administrator.
-- Application requests use only the anon/publishable key plus the signed-in user's JWT.

create table if not exists public.profiles (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    full_name text not null,
    email text not null,
    phone text not null default '',
    location text not null default '',
    linkedin text not null default '',
    github text not null default '',
    portfolio text not null default '',
    professional_summary text not null default '',
    career_objective text not null default '',
    target_role text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (id, user_id)
);

create table if not exists public.education (
    id uuid primary key default gen_random_uuid(),
    profile_id uuid not null,
    user_id uuid not null references auth.users(id) on delete cascade,
    degree text not null default '',
    institution text not null default '',
    graduation_year text not null default '',
    grade text not null default '',
    created_at timestamptz not null default now(),
    foreign key (profile_id, user_id) references public.profiles(id, user_id) on delete cascade
);

create table if not exists public.experience (
    id uuid primary key default gen_random_uuid(),
    profile_id uuid not null,
    user_id uuid not null references auth.users(id) on delete cascade,
    employment_type text not null default 'work'
        check (employment_type in ('work', 'internship')),
    company text not null default '',
    job_title text not null default '',
    duration text not null default '',
    responsibilities text not null default '',
    achievements text not null default '',
    created_at timestamptz not null default now(),
    foreign key (profile_id, user_id) references public.profiles(id, user_id) on delete cascade
);

create table if not exists public.projects (
    id uuid primary key default gen_random_uuid(),
    profile_id uuid not null,
    user_id uuid not null references auth.users(id) on delete cascade,
    title text not null default '',
    description text not null default '',
    technologies text not null default '',
    url text not null default '',
    created_at timestamptz not null default now(),
    foreign key (profile_id, user_id) references public.profiles(id, user_id) on delete cascade
);

create table if not exists public.skills (
    id uuid primary key default gen_random_uuid(),
    profile_id uuid not null,
    user_id uuid not null references auth.users(id) on delete cascade,
    category text not null
        check (category in ('programming_language', 'framework', 'database', 'tool', 'soft_skill')),
    name text not null,
    created_at timestamptz not null default now(),
    foreign key (profile_id, user_id) references public.profiles(id, user_id) on delete cascade,
    unique (profile_id, category, name)
);

create table if not exists public.certifications (
    id uuid primary key default gen_random_uuid(),
    profile_id uuid not null,
    user_id uuid not null references auth.users(id) on delete cascade,
    name text not null default '',
    issuer text not null default '',
    date text not null default '',
    created_at timestamptz not null default now(),
    foreign key (profile_id, user_id) references public.profiles(id, user_id) on delete cascade
);

create table if not exists public.documents (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    profile_id uuid references public.profiles(id) on delete set null,
    generation_id uuid not null default gen_random_uuid(),
    document_type text not null check (document_type in ('resume', 'cover_letter')),
    title text not null,
    file_name text not null,
    mime_type text not null,
    template_name text not null default '',
    storage_path text not null unique,
    created_at timestamptz not null default now()
);

alter table public.documents
    add column if not exists generation_id uuid not null default gen_random_uuid();

create index if not exists profiles_user_updated_idx
    on public.profiles(user_id, updated_at desc);
create index if not exists documents_user_created_idx
    on public.documents(user_id, created_at desc);
create index if not exists documents_user_generation_idx
    on public.documents(user_id, document_type, generation_id);
create index if not exists profile_records_user_profile_idx
    on public.education(user_id, profile_id);
create index if not exists experience_user_profile_idx
    on public.experience(user_id, profile_id);
create index if not exists projects_user_profile_idx
    on public.projects(user_id, profile_id);
create index if not exists skills_user_profile_idx
    on public.skills(user_id, profile_id);
create index if not exists certifications_user_profile_idx
    on public.certifications(user_id, profile_id);

create or replace function public.touch_updated_at()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists profiles_touch_updated_at on public.profiles;
create trigger profiles_touch_updated_at
before update on public.profiles
for each row execute function public.touch_updated_at();

alter table public.profiles enable row level security;
alter table public.education enable row level security;
alter table public.experience enable row level security;
alter table public.projects enable row level security;
alter table public.skills enable row level security;
alter table public.certifications enable row level security;
alter table public.documents enable row level security;

grant usage on schema public to authenticated;
grant select, insert, update, delete on public.profiles to authenticated;
grant select, insert, update, delete on public.education to authenticated;
grant select, insert, update, delete on public.experience to authenticated;
grant select, insert, update, delete on public.projects to authenticated;
grant select, insert, update, delete on public.skills to authenticated;
grant select, insert, update, delete on public.certifications to authenticated;
grant select, insert, update, delete on public.documents to authenticated;

drop policy if exists "Owners manage profiles" on public.profiles;
create policy "Owners manage profiles" on public.profiles
for all to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

drop policy if exists "Owners manage education" on public.education;
create policy "Owners manage education" on public.education
for all to authenticated
using (
    (select auth.uid()) = user_id
    and exists (
        select 1 from public.profiles p
        where p.id = education.profile_id and p.user_id = (select auth.uid())
    )
)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1 from public.profiles p
        where p.id = education.profile_id and p.user_id = (select auth.uid())
    )
);

drop policy if exists "Owners manage experience" on public.experience;
create policy "Owners manage experience" on public.experience
for all to authenticated
using (
    (select auth.uid()) = user_id
    and exists (
        select 1 from public.profiles p
        where p.id = experience.profile_id and p.user_id = (select auth.uid())
    )
)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1 from public.profiles p
        where p.id = experience.profile_id and p.user_id = (select auth.uid())
    )
);

drop policy if exists "Owners manage projects" on public.projects;
create policy "Owners manage projects" on public.projects
for all to authenticated
using (
    (select auth.uid()) = user_id
    and exists (
        select 1 from public.profiles p
        where p.id = projects.profile_id and p.user_id = (select auth.uid())
    )
)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1 from public.profiles p
        where p.id = projects.profile_id and p.user_id = (select auth.uid())
    )
);

drop policy if exists "Owners manage skills" on public.skills;
create policy "Owners manage skills" on public.skills
for all to authenticated
using (
    (select auth.uid()) = user_id
    and exists (
        select 1 from public.profiles p
        where p.id = skills.profile_id and p.user_id = (select auth.uid())
    )
)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1 from public.profiles p
        where p.id = skills.profile_id and p.user_id = (select auth.uid())
    )
);

drop policy if exists "Owners manage certifications" on public.certifications;
create policy "Owners manage certifications" on public.certifications
for all to authenticated
using (
    (select auth.uid()) = user_id
    and exists (
        select 1 from public.profiles p
        where p.id = certifications.profile_id and p.user_id = (select auth.uid())
    )
)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1 from public.profiles p
        where p.id = certifications.profile_id and p.user_id = (select auth.uid())
    )
);

drop policy if exists "Owners manage documents" on public.documents;
create policy "Owners manage documents" on public.documents
for all to authenticated
using ((select auth.uid()) = user_id)
with check (
    (select auth.uid()) = user_id
    and (
        profile_id is null
        or exists (
            select 1 from public.profiles p
            where p.id = documents.profile_id and p.user_id = (select auth.uid())
        )
    )
    and split_part(storage_path, '/', 1) = (select auth.uid())::text
);

create or replace function public.save_profile_bundle(p_profile jsonb)
returns uuid
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
declare
    v_user_id uuid := auth.uid();
    v_profile_id uuid := coalesce(nullif(p_profile->>'id', '')::uuid, gen_random_uuid());
begin
    if v_user_id is null then
        raise exception 'Authentication required';
    end if;

    insert into public.profiles (
        id, user_id, full_name, email, phone, location, linkedin, github, portfolio,
        professional_summary, career_objective, target_role
    ) values (
        v_profile_id, v_user_id, p_profile->>'full_name', p_profile->>'email',
        coalesce(p_profile->>'phone', ''), coalesce(p_profile->>'location', ''),
        coalesce(p_profile->>'linkedin', ''), coalesce(p_profile->>'github', ''),
        coalesce(p_profile->>'portfolio', ''),
        coalesce(p_profile->>'professional_summary', ''),
        coalesce(p_profile->>'career_objective', ''),
        coalesce(p_profile->>'target_role', '')
    )
    on conflict (id) do update set
        full_name = excluded.full_name,
        email = excluded.email,
        phone = excluded.phone,
        location = excluded.location,
        linkedin = excluded.linkedin,
        github = excluded.github,
        portfolio = excluded.portfolio,
        professional_summary = excluded.professional_summary,
        career_objective = excluded.career_objective,
        target_role = excluded.target_role
    where public.profiles.user_id = v_user_id;

    if not found then
        raise exception 'Profile not found';
    end if;

    delete from public.education where profile_id = v_profile_id and user_id = v_user_id;
    insert into public.education (
        profile_id, user_id, degree, institution, graduation_year, grade
    )
    select v_profile_id, v_user_id, x.degree, x.institution, x.graduation_year, x.grade
    from jsonb_to_recordset(coalesce(p_profile->'education', '[]'::jsonb)) as x(
        degree text, institution text, graduation_year text, grade text
    );

    delete from public.experience where profile_id = v_profile_id and user_id = v_user_id;
    insert into public.experience (
        profile_id, user_id, employment_type, company, job_title, duration,
        responsibilities, achievements
    )
    select v_profile_id, v_user_id, coalesce(x.employment_type, 'work'), x.company,
        x.job_title, x.duration, x.responsibilities, x.achievements
    from jsonb_to_recordset(coalesce(p_profile->'experiences', '[]'::jsonb)) as x(
        employment_type text, company text, job_title text, duration text,
        responsibilities text, achievements text
    );

    delete from public.projects where profile_id = v_profile_id and user_id = v_user_id;
    insert into public.projects (
        profile_id, user_id, title, description, technologies, url
    )
    select v_profile_id, v_user_id, x.title, x.description, x.technologies, x.url
    from jsonb_to_recordset(coalesce(p_profile->'projects', '[]'::jsonb)) as x(
        title text, description text, technologies text, url text
    );

    delete from public.skills where profile_id = v_profile_id and user_id = v_user_id;
    insert into public.skills (profile_id, user_id, category, name)
    select v_profile_id, v_user_id, x.category, x.name
    from jsonb_to_recordset(coalesce(p_profile->'skills', '[]'::jsonb)) as x(
        category text, name text
    );

    delete from public.certifications where profile_id = v_profile_id and user_id = v_user_id;
    insert into public.certifications (profile_id, user_id, name, issuer, date)
    select v_profile_id, v_user_id, x.name, x.issuer, x.date
    from jsonb_to_recordset(coalesce(p_profile->'certifications', '[]'::jsonb)) as x(
        name text, issuer text, date text
    );

    return v_profile_id;
end;
$$;

revoke all on function public.save_profile_bundle(jsonb) from public, anon;
grant execute on function public.save_profile_bundle(jsonb) to authenticated;

create or replace function public.dashboard_statistics()
returns table (profiles bigint, resumes bigint, cover_letters bigint, documents bigint)
language sql
stable
security invoker
set search_path = public, pg_temp
as $$
    select
        (select count(*) from public.profiles p where p.user_id = auth.uid()),
        (select count(distinct d.generation_id) from public.documents d
            where d.user_id = auth.uid() and d.document_type = 'resume'),
        (select count(distinct d.generation_id) from public.documents d
            where d.user_id = auth.uid() and d.document_type = 'cover_letter'),
        (select count(*) from public.documents d where d.user_id = auth.uid());
$$;

revoke all on function public.dashboard_statistics() from public, anon;
grant execute on function public.dashboard_statistics() to authenticated;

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

drop policy if exists "Owners read resume documents" on storage.objects;
create policy "Owners read resume documents" on storage.objects
for select to authenticated
using (
    bucket_id = 'resume-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

drop policy if exists "Owners upload resume documents" on storage.objects;
create policy "Owners upload resume documents" on storage.objects
for insert to authenticated
with check (
    bucket_id = 'resume-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

drop policy if exists "Owners delete resume documents" on storage.objects;
create policy "Owners delete resume documents" on storage.objects
for delete to authenticated
using (
    bucket_id = 'resume-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
);
