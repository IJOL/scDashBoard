-- Group settings shared by every scDashBoard participant.
--
-- Clients read this table with the publishable key as the anonymous `anon`
-- role: app users never authenticate. Nothing lets a client role write it
-- or run SQL; only tools/supabase_setup.py writes it, through the Supabase
-- CLI with the project owner's credentials.

create table public.config (
  key        text primary key,
  value      jsonb not null,
  updated_at timestamptz not null default now()
);
alter table public.config enable row level security;
create policy "config is readable by clients"
  on public.config for select to anon, authenticated using (true);
-- Explicit, so reading works even when the project does not expose new
-- tables automatically.
grant select on public.config to anon, authenticated;
revoke insert, update, delete, truncate on public.config from anon, authenticated;
