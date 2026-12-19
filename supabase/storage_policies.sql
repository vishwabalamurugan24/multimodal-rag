-- Supabase Storage policies for the 'uploads' bucket.
-- Run this file in the Supabase dashboard: SQL Editor -> New query -> paste -> Run.
-- It makes the 'uploads' bucket public and allows uploads with the public (anon) key.

insert into storage.buckets (id, name, public)
values ('uploads', 'uploads', true)
on conflict (id) do update set public = true;

drop policy if exists "uploads public read" on storage.objects;
create policy "uploads public read" on storage.objects
  for select to anon, authenticated
  using (bucket_id = 'uploads');

drop policy if exists "uploads public insert" on storage.objects;
create policy "uploads public insert" on storage.objects
  for insert to anon, authenticated
  with check (bucket_id = 'uploads');

drop policy if exists "uploads public update" on storage.objects;
create policy "uploads public update" on storage.objects
  for update to anon, authenticated
  using (bucket_id = 'uploads')
  with check (bucket_id = 'uploads');
