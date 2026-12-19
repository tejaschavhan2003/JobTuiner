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

## Setup

### This machine (already done)

Everything is installed; just open a terminal and run `jt`.

### Installing on another machine (e.g. your friend's)

Copy the folder (minus `jobtuiner.db` and `out\`), then run **one** script:

```powershell
# Windows - from the folder:
install.cmd
```
```bash
# macOS / Linux - from the folder:
bash install.sh
```

The installer: checks Python 3.12+, creates an isolated `.venv`, installs every dependency,
adds `jt` to your PATH (Windows) or a `~/.local/bin` shim (macOS/Linux), and runs the health
check. Optional afterwards: install [Ollama](https://ollama.com) + `ollama pull qwen2.5vl:7b`
for local AI — or skip it and use manual/API mode (see "AI modes" below).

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

## AI modes (config.toml `[llm] provider`)

| provider | What it needs | Good for |
|---|---|---|
| `ollama` (default) | Ollama running with `qwen2.5vl:7b` | You (free, private, offline) |
| `manual` | Nothing | **Your friend** — no local AI, no API key, no cost |
| `openai` | env var `JT_LLM_API_KEY` (set `base_url` for Groq / DeepSeek / OpenRouter / LM Studio) | Anyone with an API key (~Rs 1-3 per tailored job) |
| `anthropic` | env var `JT_LLM_API_KEY` | Claude users |

**API keys are never stored in config.toml** — set `setx JT_LLM_API_KEY "sk-..."` and open a new terminal.
Change provider in Settings → "Local LLM", or via config + `jt refilter`.

### Manual mode (share with a friend, no AI installed anywhere)

```powershell
jt prompt 3920      # writes out\3920\llm_prompt.txt - copy it into any AI web chat
                    # (ChatGPT free, Claude free, anything)
# paste the AI's reply into out\3920\llm_reply.txt
jt import 3920      # extracts the JSON, validates every rewrite, renders the 1-page PDF
```

The import applies the same no-fabrication validator as the automated path: rewrites that add
numbers or skills are rejected (the original bullet is kept), and the reply may be surrounded
by chatter/markdown fences. The gap report shows exactly what was applied, rejected, and why.

## Sharing the app with a friend

Copy the whole `JobTuiner` folder **minus** `jobtuiner.db` and `out\` (your tracking history).
Friend then:

1. Swaps in their own resume: edits `resume\master.json` (+ `resume\bullets.yaml` for bullets)
   — or asks you to help build it from their CV.
2. Runs `python -m unittest discover -s tests` then `jt doctor` to verify.
3. Sets `provider = "manual"` in `[llm]` (or Settings → Local LLM → manual) and uses
   `jt prompt` / `jt import`. If they later get an API key, flip provider to `openai`/`anthropic`
   and set `JT_LLM_API_KEY` — nothing else changes.

Privacy note: manual and API modes both send the JD text + selected bullets to the AI service.

## Editing your resume (`jt resume edit`)

```
jt resume edit        # or: jt -> "Edit my resume (contact info / bullets)"
```

- **Contact info** — guided prompts for name, headline, email, phone, city, country, website/GitHub
  URL, LinkedIn URL, summary. Enter keeps the current value, `-` clears it. The header of the
  rendered PDF is derived from these (GitHub shown once, LinkedIn only if you actually have one,
  portfolio sites shown as the website link).
- **Bullets** — pick any bullet to edit its text or delete it; add new bullets with automatic
  skill tags / role-family detection.
- Every save is backed up (`*.backup-edit-<timestamp>`) and `master.md` stays in sync.
- Changes apply to **new** packets — re-run `jt packet <id>` for an existing job to refresh its PDF.

## Loading a new resume (`jt resume import`)

For you or a friend — the app rebuilds its whole "brain" from the imported CV:

```powershell
jt resume import "C:\path\to\cv.pdf"        # .pdf / .docx / .txt / .md
# -> resume\master.draft.json + bullets.draft.yaml + import_report.txt
# REVIEW both draft files (they become the resume!), then:
jt resume apply-draft                        # swaps them in; old files kept as *.backup-<timestamp>
```

- **With AI:** the CV text is structured by your configured provider (Ollama locally, or an API key).
- **Manual AI mode (provider = `manual`):** the command writes `resume\import_prompt.txt` — paste it
  into any web chat, save the JSON reply, then run
  `jt resume import "cv.pdf" --from-reply "<reply file>"`.
- **Fabrication guard:** every bullet in the new bank is auto-tagged (family/topic/skills) and
  checked against the source CV text; anything mostly absent from the CV is flagged in
  `import_report.txt` for you to review before applying.
- Friend setup end-to-end: copy folder → replace nothing → `jt resume import their_cv.pdf` →
  review → `jt resume apply-draft` → `provider = "manual"` → `jt prompt <id>` / `jt import <id>`.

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

## macOS / Linux compatibility

The whole app is cross-platform Python — everything works the same on a Mac:

| Piece | macOS status |
|---|---|
| CLI, menu, settings, tracker, filters, scoring | identical (pure Python) |
| model2vec embeddings (CPU) | works; M1/M2/M3 runs it easily |
| RenderCV PDF rendering | officially supports macOS |
| Ollama + qwen2.5vl:7b | works, and is *faster* on Apple Silicon (Metal GPU) |
| `jt resume import` (.pdf/.docx) | identical |
| Web-chat manual mode, API providers | identical |

Setup on a Mac:

```bash
cd JobTuiner
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/jt            # or: source .venv/bin/activate && jt
```

Only Windows-specific extras (`fix-path.cmd`, `jt.cmd`, the Task Scheduler command) don't
apply; on macOS a launchd/cron entry replaces the scheduled fetch, and the venv replaces the
PATH fix. Settings → "Open config.toml in editor" uses TextEdit on macOS.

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
