# JobTuiner

Local, CLI-first job application pipeline for Windows. Fetches postings from **public,
unauthenticated job APIs only** (no LinkedIn / Indeed / Glassdoor, no logged-in automation,
no auto-apply), filters them to what you are actually eligible for, scores them against your
master resume locally, tailors a one-page PDF from a closed bullet bank (with a local LLM that
may only *reword* bullets — it can never invent facts), and tracks applications in SQLite.

```
jt   (menu)   ->  Browse jobs -> pick -> Build packet  ->  (you apply manually)
              ->  Applications -> mark applied
```

## Setup (done once)

```powershell
cd "F:\Personal Work\JobTuiner"
pip install -e . --no-deps      # installs the `jt` command (editable install)
cmd /c fix-path.cmd             # one-time: put `jt` on your PATH (open a NEW terminal after)
```

After that, **`jt` works from any terminal**, in any directory. The app state (SQLite DB,
config.toml, out\) stays in this folder. If you ever move it, set the `JT_CONFIG` environment
variable to the full path of `config.toml`. A `jt.cmd` fallback also exists in this folder.

## Daily use — the menu (just type `jt`)

```
jt
```

opens the interactive menu (arrow keys + Enter; type to search in job lists):

```
JobTuiner
  ▸ Fetch jobs (all enabled sources)
    Browse jobs                 -> filter (top / remote / family / source / min score)
                                -> pick a job -> Show details / Tailor PDF / Build packet
                                -> Open apply URL in browser / Mark status
    Today                       -> 3/day target, due follow-ups, top suggestions
    Applications & tracker      -> change status, export CSV
    Settings                    -> toggle sources, cities, salary floor, LLM model, theme...
    Sources status / Health check / Config / Quit
```

Settings edits are saved to `config.toml` (a `config.toml.backup` copy is written on each save),
and you are offered "refilter + rescore now". LinkedIn is shown there as a locked item — it is
never scraped, by policy, not a setting.

## Command line (same things, scriptable)

```powershell
jt fetch                    # refresh postings (~2 min, safe to re-run)
jt list --min-score 80 --remote
jt show 3920                # full JD + score breakdown + matched/missing keywords
jt packet 3920              # out\3920\ : resume.pdf + gap_report.md + notes.md
jt apply 3920 --status applied --note "..." --follow-up 7
jt today                    # progress vs 3/day + follow-ups + top jobs
jt export                   # out\applications.csv
```

Other commands: `sources`, `refilter`, `score --all|--new`, `tailor <id> [--no-llm]`,
`config`, `resume`, `doctor`, `menu`.

## Sources (all public, unauthenticated, read-only)

- **Greenhouse** Job Board API — 39 company boards (Databricks, Rubrik, Coinbase, GitLab, ...)
- **Lever** Postings API — Mindtickle (Pune), Zeta (Mumbai), CRED, Meesho, FamPay
- **Ashby** Job Postings API — Supabase, Atlan, Plane, PostHog, Railway, ...
- **Free feeds** — Remotive, RemoteOK, Arbeitnow, Himalayas, We Work Remotely RSS

Every host is rate-limited to ~1 request/second with backoff; each run fetches a bounded
snapshot and everything is cached in SQLite (re-running `fetch` only adds what is new).

To add a company: find its board token (`https://boards-api.greenhouse.io/v1/boards/<token>/jobs`
or `https://api.lever.co/v0/postings/<token>?mode=json` or
`https://api.ashbyhq.com/posting-api/job-board/<token>`), then add it under
`[sources.greenhouse.boards]` / `[sources.lever.boards]` / `[sources.ashby.boards]`
in `config.toml` as `"Display Name" = "token"` (or via Settings → advanced), then `jt fetch`.

## Your filters (edit via `jt` → Settings, or config.toml + `jt refilter`)

- Roles: SWE / DevOps / Linux admin titles; senior / staff / lead / manager / intern titles rejected
- Onsite/hybrid only in **Mumbai, Navi Mumbai, Thane, Nagpur, Pune**; everything else must be
  **remote** — remote jobs restricted to the US/EU/other countries (or to another Indian city
  like Bengaluru) are rejected
- Salary floor **8 LPA** annual INR (jobs with unknown salary are kept and flagged)
- Jobs older than 45 days rejected

## How tailoring avoids fabrication

1. `resume/master.json` (JSON Resume) + `resume/bullets.yaml` are the **closed world of facts**
   — every bullet has an ID.
2. Selection ranks bank bullets against the job description (embedding similarity via
   `model2vec` + keyword overlap + role-family match) and picks a diverse, page-fitting set.
3. The local LLM (Ollama `qwen2.5vl:7b`) may **only reword** selected bullets and draft the
   summary. A validator rejects any rewrite that adds a number or a skill that was not in the
   original (fallback: original text is used). If Ollama is not running, tailoring still works
   with verbatim bullets.
4. `out\<id>\gap_report.md` lists every resume line with its bullet-bank ID (`verbatim` or
   `reworded`) and the keyword gaps — gaps are reported, never silently inserted into the PDF.
5. The PDF is rendered by **RenderCV** (Typst engine) and trimmed step-by-step until it is 1 page.

## Scheduled runs (optional, Windows Task Scheduler)

```
schtasks /create /tn "JobTuiner fetch" /sc daily /st 09:30 /tr "\"F:\Personal Work\JobTuiner\jt.cmd\" fetch"
```

## Tests / health

```powershell
python -m unittest discover -s tests   # 44 tests
jt doctor                              # db, resume data, model, rendercv, ollama
```

## Safety policy

Public endpoints only, no accounts, no logged-in sessions, no auto-submit — you always click
"apply" yourself. On repeated 403/429 the source is disabled for that run and logged in the
`runs` table.
