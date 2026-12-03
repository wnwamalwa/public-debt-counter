-- ============================================================
-- Start the GitHub Actions workflows on time, from Supabase.
-- ============================================================
--
-- Why: GitHub's own scheduler drops most frequent scheduled runs. In Nov-Dec
-- 2026 the X posts workflow, scheduled twice an hour, ran only 1-3 times a
-- day, so posts due at 09:00 were marked "missed". Runs started through
-- GitHub's API ("workflow_dispatch") are run reliably, so Supabase starts
-- them on the same timetable. The GitHub schedules stay as a backup; a
-- duplicate run is harmless (posted rows are skipped, the counter writes
-- nothing if nothing changed, and each workflow runs one at a time).
--
-- One-time setup (Supabase -> SQL Editor):
--   1. On GitHub create a fine-grained personal access token:
--      Settings -> Developer settings -> Fine-grained tokens -> Generate:
--        Repository access: Only select repositories -> wnwamalwa/public-debt-counter
--        Permissions: Actions -> Read and write   (nothing else)
--        Expiration: up to 1 year (set a reminder to renew it).
--   2. In step A below, replace PASTE_TOKEN_HERE with the token, then run
--      this whole file. The token is kept encrypted in Supabase Vault; do
--      not commit it anywhere.
--   3. Check it worked (after the next :07 or :37):
--        select status_code, created from net._http_response order by created desc limit 5;
--      204 = workflow started. 401/403 = token wrong or lacks Actions write;
--      404 = token cannot see the repository. 422 = workflow input rejected.
--
-- To renew the token later:
--   select vault.update_secret(id, 'NEW_TOKEN') from vault.secrets where name = 'github_actions_token';
-- To stop:  select cron.unschedule('x-posts'); select cron.unschedule('debt-counter');
-- pg_cron times are UTC (Nairobi = UTC+3).

create extension if not exists pg_cron;
create extension if not exists pg_net;

-- A. The GitHub token, encrypted in Vault (run once; to change it use vault.update_secret above).
select vault.create_secret('PASTE_TOKEN_HERE', 'github_actions_token',
                           'Fine-grained PAT: wnwamalwa/public-debt-counter, Actions read and write')
where not exists (select 1 from vault.secrets where name = 'github_actions_token');

-- B. Start a workflow on main. Kept out of the API (private schema, no grants).
create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

create or replace function private.dispatch_github_workflow(workflow text, inputs jsonb default '{}'::jsonb)
returns bigint
language sql
security definer
set search_path = ''
as $$
  select net.http_post(
    url     := 'https://api.github.com/repos/wnwamalwa/public-debt-counter/actions/workflows/'
               || workflow || '/dispatches',
    headers := jsonb_build_object(
                 'Authorization', 'Bearer ' || (select decrypted_secret from vault.decrypted_secrets
                                                where name = 'github_actions_token'),
                 'Accept', 'application/vnd.github+json',
                 'X-GitHub-Api-Version', '2022-11-28',
                 'User-Agent', 'kenya-debt-counter-supabase-cron',
                 'Content-Type', 'application/json'),
    body    := jsonb_build_object('ref', 'main', 'inputs', inputs)
  );
$$;
revoke all on function private.dispatch_github_workflow(text, jsonb) from public, anon, authenticated;

-- C. The timetable (UTC). Re-running this file replaces these jobs.
-- X posts: twice an hour, as the workflow intends (posts due at 09:00 go out at ~09:07).
select cron.schedule('x-posts', '7,37 * * * *',
  $$select private.dispatch_github_workflow('x-posts.yml', '{"dry_run": "false", "source": "cron"}'::jsonb)$$);
-- Debt counter (and the weekly bulletin check): 08:53, 13:53 and 18:53 Nairobi.
select cron.schedule('debt-counter', '53 5,10,15 * * *',
  $$select private.dispatch_github_workflow('debt-bulletin.yml', '{"source": "cron"}'::jsonb)$$);
