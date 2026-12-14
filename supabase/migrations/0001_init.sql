-- Схема бази для сайту дитячих квестів.
-- Виконати один раз у Supabase: SQL Editor -> вставити весь файл -> Run.

-- ============ Таблиці ============

create table public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  phone text,
  name text,
  role text not null default 'child' check (role in ('child', 'admin')),
  created_at timestamptz not null default now()
);

create table public.quests (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  description text not null default '',
  is_published boolean not null default false,
  created_at timestamptz not null default now()
);

create table public.tasks (
  id uuid primary key default gen_random_uuid(),
  quest_id uuid not null references public.quests (id) on delete cascade,
  position integer not null,
  title text not null,
  description text not null default '',
  proof_type text not null default 'photo'
    check (proof_type in ('photo', 'text', 'photo_or_text')),
  created_at timestamptz not null default now()
);
create index tasks_quest_position_idx on public.tasks (quest_id, position);

create table public.submissions (
  id uuid primary key default gen_random_uuid(),
  task_id uuid not null references public.tasks (id) on delete cascade,
  child_id uuid not null references public.profiles (id) on delete cascade,
  text text,
  photo_paths text[] not null default '{}',
  status text not null default 'pending'
    check (status in ('pending', 'approved', 'rejected')),
  admin_comment text,
  reviewed_at timestamptz,
  created_at timestamptz not null default now()
);
create index submissions_child_task_idx on public.submissions (child_id, task_id);
create index submissions_status_idx on public.submissions (status, created_at);
-- Не більше однієї здачі "на перевірці" або "прийнято" на одне завдання.
create unique index submissions_one_active_idx
  on public.submissions (child_id, task_id)
  where status in ('pending', 'approved');

-- ============ Профіль при реєстрації ============

create function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, phone) values (new.id, new.phone);
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- ============ Допоміжні функції ============

create function public.is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from profiles where id = auth.uid() and role = 'admin');
$$;

-- Завдання відкрите, якщо квест опублікований і всі попередні завдання прийняті.
create function public.task_unlocked(p_task uuid, p_child uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (
      select 1 from tasks t join quests q on q.id = t.quest_id
      where t.id = p_task and q.is_published
    )
    and not exists (
      select 1
      from tasks t
      join tasks prev on prev.quest_id = t.quest_id and prev.position < t.position
      where t.id = p_task
        and not exists (
          select 1 from submissions s
          where s.task_id = prev.id and s.child_id = p_child and s.status = 'approved'
        )
    );
$$;

-- ============ Правила доступу (RLS) ============

alter table public.profiles enable row level security;
alter table public.quests enable row level security;
alter table public.tasks enable row level security;
alter table public.submissions enable row level security;

-- Профілі: бачиш свій (адмін бачить усі); змінювати можна лише ім'я.
create policy profiles_select on public.profiles for select
  using (id = auth.uid() or public.is_admin());
create policy profiles_update on public.profiles for update
  using (id = auth.uid()) with check (id = auth.uid());
revoke update on public.profiles from authenticated, anon;
grant update (name) on public.profiles to authenticated;

-- Квести й завдання: діти бачать опубліковані, адмін керує всім.
create policy quests_select on public.quests for select
  using (is_published or public.is_admin());
create policy quests_admin on public.quests for all
  using (public.is_admin()) with check (public.is_admin());

create policy tasks_select on public.tasks for select
  using (public.is_admin() or exists (
    select 1 from public.quests q where q.id = quest_id and q.is_published));
create policy tasks_admin on public.tasks for all
  using (public.is_admin()) with check (public.is_admin());

-- Здачі: дитина бачить свої і здає лише відкрите завдання; перевіряє тільки адмін.
create policy submissions_select on public.submissions for select
  using (child_id = auth.uid() or public.is_admin());
create policy submissions_insert on public.submissions for insert
  with check (
    child_id = auth.uid()
    and status = 'pending'
    and admin_comment is null
    and reviewed_at is null
    and public.task_unlocked(task_id, auth.uid())
  );
create policy submissions_admin_update on public.submissions for update
  using (public.is_admin()) with check (public.is_admin());
create policy submissions_admin_delete on public.submissions for delete
  using (public.is_admin());

-- ============ Сховище фото (приватне) ============

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('submissions', 'submissions', false, 5242880,
        array['image/jpeg', 'image/png', 'image/webp'])
on conflict (id) do nothing;

-- Дитина завантажує фото лише у свою папку <user_id>/...
create policy submission_photos_insert on storage.objects for insert to authenticated
  with check (bucket_id = 'submissions'
              and (storage.foldername(name))[1] = auth.uid()::text);
create policy submission_photos_select on storage.objects for select to authenticated
  using (bucket_id = 'submissions'
         and ((storage.foldername(name))[1] = auth.uid()::text or public.is_admin()));
create policy submission_photos_admin_delete on storage.objects for delete to authenticated
  using (bucket_id = 'submissions' and public.is_admin());
