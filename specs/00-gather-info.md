# 00 — Gather Info (Phase 0 spec)

**Status:** READY TO RUN — research only
**Owner:** user
**Executor:** agent
**Output of this phase:** `specs/01-findings.md` (new file) + a short chat summary. **No code.**

---

## 0. What this phase is

We are building a **local job-application pipeline**:

1. Collect job postings the user is eligible to apply for.
2. Score them against the user's master resume.
3. Produce a **tailored resume** (and later cover letter) per job that highlights the right skills.
4. Track what was applied to.

Before writing any code, we answer: **what free / open-source / already-existing thing can do each of these jobs?**
The default outcome of this phase is _"use / adapt an existing tool"_, not _"build from scratch"_.
Building is the **last resort**, allowed only when a specific need is documented as unmet.

---

## 1. Hard rules — the "do not do extra work" contract

These are not suggestions. Violating them means the phase failed.

### Allowed in Phase 0

- Web search and fetch public pages: GitHub repos, READMEs, LICENSE files, API docs, blog posts.
- Read local files in this repo.
- Write **only** `specs/01-findings.md` (and this file's checkboxes if useful).
- Ask the user questions when a decision is genuinely theirs.

### Forbidden in Phase 0

- ❌ Writing application code, scripts, prototypes, notebooks, `package.json`, `pyproject.toml`, `.gitignore`, folder scaffolding.
- ❌ Running `pip install`, `npm install`, `uv add`, `git clone`, `docker pull`, or executing any third-party code. Read about it, don't run it.
- ❌ Creating accounts, API keys, free trials, or signing into anything.
- ❌ Hitting any real job board with a scraper or API call, even once, "just to test".
- ❌ Scraping LinkedIn / Indeed / Glassdoor / ZipRecruiter / Wellfound with a logged-in or guest session.
- ❌ Auto-applying, auto-messaging recruiters, or any automation that touches a user account.
- ❌ Spending money (paid APIs, paid models, subscriptions).
- ❌ Designing UI. CLI only. No mockups, no frontend.
- ❌ Deciding the tech stack _for_ the user — propose options with tradeoffs, let them pick.
- ❌ Expanding scope. If a question isn't in §2, park it in §9 "Parking lot" and move on.

### Research budget (hard caps)

- Max **5** web searches + fetches total.
- Max **~5 minutes** of work.
- Max **10** candidate projects deep-dived (README + license + last commit + issues).
- If the budget runs out: stop, write findings with what you have, mark gaps as `UNKNOWN`.
  A findings doc with honest gaps is better than an overrun.

### Reporting discipline

- Every claim about a project needs a **link** and a **date checked**.
- Every claim about an API needs a **link to its docs**.
- Never state a repo is "maintained" / "works" / "free" without checking: last commit date, license file, open issues, and the docs page.
- Label uncertainty explicitly: `VERIFIED` / `LIKELY` / `UNKNOWN`.

---

## 2. Questions to answer (the only questions in scope)

Answer each with a recommendation + evidence. Group them as below.

### A. Job sources — where do postings come from, safely?

1. Which **public ATS JSON endpoints** exist and are stable? (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Personio, etc.) — list endpoint shape, auth needed (yes/no), rate limits, and whether ToS permits read-only use.
2. Which **free job APIs / RSS feeds** exist with no key or a free key? (e.g. Remotive, RemoteOK, Arbeitnow, Himalayas, WeWorkRemotely RSS, HN "Who is hiring" via Algolia).
3. Which **aggregator free tiers** exist (Adzuna, Jooble, JSearch/RapidAPI, USAJobs) — quota, coverage by country, key requirement.
4. For each source: **ban risk** (none / low / medium / high) and **why**.
5. What's the realistic coverage for the user's target roles/locations? (Ask the user first — see §8.)

### B. Scraping libraries — what already exists?

1. What OSS scrapers exist (`JobSpy` / `python-jobspy`, `JobFunnel`, `linkedin-api`, etc.)?
2. For each: what does it actually hit, does it need login, what breaks, last release date, license.
3. **Explicitly flag anything that touches LinkedIn/Indeed logged-in sessions** as HIGH ban risk and recommend against it, even if popular.
4. Is there a maintained library that only uses public endpoints? If yes, that's the winner.

### C. Resume tailoring — what already exists?

1. Resume **representation** formats with tooling: JSON Resume schema, RenderCV (YAML→PDF), Reactive Resume, Typst/LaTeX templates, `resume-cli`, docx templating (`python-docx`, `docxtpl`).
2. Resume **parsing** libs (to get the master resume into structured data).
3. Resume **tailoring / matching** projects: keyword gap analysis, ATS-score checkers, LLM rewrite tools. Note license + whether they need a paid API.
4. Which approach gives **deterministic, non-fabricated** output? (Prefer: bullet bank + selection/rewording, over free-form generation.)
5. Output formats needed: `.docx` (most ATS-friendly), `.pdf`. Which toolchain produces both locally on Windows?

### D. Local LLM — can we avoid paid APIs?

1. What runs on a laptop with no GPU or a modest GPU? (Ollama, llama.cpp, LM Studio, model2vec, fastembed).
2. Which small models are good enough for: bullet rewording, JD keyword extraction, short cover letters?
3. Embeddings for matching: sentence-transformers vs fastembed vs model2vec — speed/size/quality tradeoff on CPU.
4. Fallback: if local quality is insufficient, what's the cheapest API option and can it be optional/pluggable?

### E. Tracking + scheduling

1. Existing OSS self-hosted **application trackers** worth adopting vs. a 3-table SQLite schema.
2. Windows-native scheduling: Task Scheduler vs. a long-running Python loop vs. `cron` via WSL. Recommend one.

### F. Prior art — the whole pipeline

1. Does any repo already do **ingest → score → tailor → track** end to end? (e.g. AIHawk-style agents, `JobFunnel`, "auto job apply" repos.)
2. For each: does it auto-submit? (if yes → ban risk, reject or strip that part), license, activity, quality.
3. Verdict per repo: **ADOPT / ADAPT / MINE FOR IDEAS / REJECT**.

---

## 3. Seed list (verify everything, trust nothing)

Starting points only. Confirm each one; discard what's dead.

| Area                  | Candidates to check                                                                                                                             |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| ATS public APIs       | Greenhouse `boards-api.greenhouse.io`, Lever `api.lever.co/v0/postings`, Ashby `posting-api`, Workable widget API, SmartRecruiters postings API |
| Free feeds/APIs       | Remotive, RemoteOK, Arbeitnow, Himalayas, WeWorkRemotely RSS, HN Algolia (`hn.algolia.com/api/v1`)                                              |
| Free-tier aggregators | Adzuna, Jooble, JSearch (RapidAPI), USAJobs                                                                                                     |
| Scrapers              | `JobSpy` / `python-jobspy`, `JobFunnel`, `linkedin-api`                                                                                         |
| Resume format         | JSON Resume, RenderCV, Reactive Resume, Typst resume templates                                                                                  |
| Resume parse          | `pyresparser`, `resume-parser`, `docx2txt`, `pdfplumber`                                                                                        |
| Matching              | KeyBERT, YAKE, spaCy, sentence-transformers, model2vec                                                                                          |
| Local LLM             | Ollama, llama.cpp, LM Studio                                                                                                                    |
| Trackers              | GitHub search: "job application tracker self-hosted", "job search crm"                                                                          |
| End-to-end            | AIHawk / `Auto_Jobs_Applier_AI_Agent`, `JobFunnel`                                                                                              |

**Also run these GitHub searches** (sort by stars, filter updated < 12 months):
`job scraper ats`, `resume tailor llm`, `job matching resume embeddings`, `greenhouse lever scraper`, `job application tracker sqlite`.

---

## 4. Evaluation rubric

Score every candidate 1–5 on each axis; put the table in the findings doc.

| Axis                  | What 5 looks like                                             |
| --------------------- | ------------------------------------------------------------- |
| **Fit**               | Solves the need with little glue code                         |
| **Ban risk**          | No login, public endpoints only, respects robots/ToS          |
| **Local-only**        | Runs fully offline after data fetch; no cloud dependency      |
| **Windows**           | Works on Win11 + Python 3.13 / Node 24 without WSL gymnastics |
| **Maintenance**       | Commit within 6 months, responsive issues, tests present      |
| **License**           | Permissive (MIT/Apache/BSD) and compatible with personal use  |
| **Dependency weight** | Few deps, no browser automation required                      |
| **Data quality**      | Structured output (JSON), stable IDs, dedupe-friendly         |

Hard filters (auto-reject if violated):

- Requires the user to log into a job board → **reject**.
- Auto-submits applications → **reject** (mine for ideas at most).
- Paid-only with no free path → **reject** for P0.
- No license file → flag, treat as unusable code.

---

## 5. Required output — `specs/01-findings.md`

Use exactly this structure so it's skimmable:

```
# 01 — Findings

## TL;DR
5 bullets max: what we should use, what we should avoid, biggest risk, biggest unknown, recommended next step.

## 1. Job sources
Table: Source | Type (API/RSS/scrape) | Auth | Free? | Coverage | Ban risk | Verdict | Link | Checked
Short paragraph per recommended source: endpoint shape, example call (as text, not executed), gotchas.

## 2. Scrapers
Table + one paragraph per shortlisted lib. Explicit REJECT list with reasons.

## 3. Resume pipeline
- Representation: recommendation + why
- Rendering: recommendation + why (docx + pdf path)
- Parsing: recommendation + why
- Tailoring: recommendation + why, and how fabrication is prevented

## 4. Local LLM
Table: tool/model | size | runs on CPU? | quality note | license
Recommendation for generation vs embeddings.

## 5. Tracking + scheduling
Recommendation, minimal schema sketch.

## 6. Prior art
Table: Repo | Stars | Last commit | License | Does | Verdict (ADOPT/ADAPT/IDEAS/REJECT) | Link

## 7. Recommended stack (proposal, not decision)
Numbered list. One line of justification each. Mark anything needing user sign-off.

## 8. Gaps — what still has to be built
Only what no existing tool covers. For each: why nothing fits, rough size (S/M/L).

## 9. Open questions for the user
Numbered, concrete, answerable.

## 10. Parking lot
Ideas deliberately not pursued this phase.
```

Every table row needs a `Link` and `Checked` (YYYY-MM-DD) column.

---

## 6. Decision rules — adopt before build

Apply in order, stop at the first that works:

1. **ADOPT** — an existing tool covers the need and passes the hard filters → use it as-is, wrap in a CLI call.
2. **ADAPT** — covers ~70%+ → fork/patch the gap, note the patch size.
3. **COMPOSE** — two small tools cover it → glue them.
4. **BUILD** — only if 1–3 fail, and only after writing: what was tried, why it failed, the minimal interface needed. Get user approval before building.

Bias strongly toward (1) and (2). A 200-line glue script over two good libraries beats a 2,000-line custom app.

---

## 7. App outline (the target, for context — not to build now)

### Pipeline

```
[1] INGEST      fetch postings from N sources → normalize → dedupe → SQLite
[2] FILTER      hard rules (title, location, remote, seniority, date, blacklist)
[3] SCORE       match master resume vs JD (embeddings + keyword coverage)
[4] REVIEW      human picks which jobs to pursue (nothing auto-proceeds)
[5] TAILOR      select/reword bullets from bullet bank → resume .docx/.pdf + gap report
[6] PACKET      job URL + tailored resume + cover letter + notes in one folder
[7] TRACK       status per application, follow-up dates, export CSV
```

Human-in-the-loop at [4] and before any submission. **Never auto-submit** — that's the ban risk and the quality risk.

### Priority

| Pri       | Feature                                                      | Why                                                 |
| --------- | ------------------------------------------------------------ | --------------------------------------------------- |
| **P0**    | Ingest from 2–3 safe sources (public ATS APIs + 1 free feed) | Without postings nothing else matters               |
| **P0**    | Normalize + dedupe into SQLite                               | Prevents duplicate work, enables everything else    |
| **P0**    | Hard filters (role, location, remote, recency)               | Cuts noise to a reviewable list                     |
| **P0**    | Score + rank vs master resume                                | The core value: "which of these 400 should I read?" |
| **P0**    | Tailored resume from a **bullet bank** (no fabrication)      | The user's actual ask                               |
| **P0**    | Tracker (status, notes, applied date)                        | Cheap, prevents losing track                        |
| **P1**    | Keyword gap report ("JD wants X, you don't mention it")      | High value, low effort                              |
| **P1**    | Cover letter draft from templates + JD                       | Nice-to-have, template-first                        |
| **P1**    | Scheduled runs (Windows Task Scheduler)                      | "Set and forget"                                    |
| **P1**    | More sources / multi-country                                 | Coverage                                            |
| **P2**    | Browser autofill assist (user clicks submit)                 | Convenience, medium risk                            |
| **P2**    | Follow-up email drafts                                       | Convenience                                         |
| **P2**    | Analytics (response rate by source/keyword)                  | Later                                               |
| **NEVER** | Auto-apply / auto-message / logged-in scraping               | Account ban                                         |

### Interface — CLI

Single entrypoint, e.g. `jt` (name TBD):

```
jt sources                      # list configured sources + health
jt fetch [--source X] [--since 7d]
jt list [--min-score 70] [--new] [--remote]
jt show <job_id>
jt score <job_id> | jt score --all
jt tailor <job_id> [--out ./out/<job_id>/]
jt packet <job_id>              # tailored resume + letter + link + notes
jt apply <job_id> --status applied|interview|rejected|ghosted
jt export --csv
jt config                       # show/edit sources, filters, paths
```

Config file (TOML/YAML) holds: sources + their params, filter rules, resume path, output dir, LLM provider, rate limits.

### Data model (sketch, 4 tables)

- `jobs(id, source, source_job_id, company, title, location, remote, url, description, posted_at, fetched_at, hash)`
- `scores(job_id, score, matched_keywords, missing_keywords, model, scored_at)`
- `applications(job_id, status, applied_at, resume_path, notes, follow_up_at)`
- `runs(id, started_at, source, fetched, new, errors)`

Plus files on disk: `resume/master.md` (or `.json`), `resume/bullets.yaml` (the bullet bank), `resume/templates/`, `out/<job_id>/`.

### Key design constraints

- **Idempotent ingest** — hash-based dedupe, safe to re-run.
- **Cache everything** — never re-fetch the same posting; respect rate limits (≤1 req/s, backoff).
- **Everything reviewable** — outputs land in `out/`, user reads before sending.
- **Provider-agnostic LLM** — local (Ollama) by default, API optional via config.
- **No fabrication** — tailoring selects/reorders/rewords from the bullet bank; every claim traces to a source bullet.
- **CLI first** — no web UI until the pipeline proves itself.

---

## 8. Account-safety policy (applies to this phase and all later phases)

1. **No logged-in automation.** Ever. If a source needs a session, drop the source.
2. **Public endpoints only** for P0. Prefer official JSON APIs and RSS over HTML scraping.
3. **Rate limit**: ≤1 request/second per host, exponential backoff on 429/403, stop after 3 consecutive blocks.
4. **Cache aggressively.** Fetch once, store, reuse. A daily run should hit each host a handful of times, not hundreds.
5. **Identify honestly** with a normal User-Agent; never spoof a browser to dodge detection.
6. **No auto-submit, no auto-message.** The user clicks "apply". Always.
7. **Backoff on signals**: 401/403/429/captcha → disable that source for the run, log it, don't retry hard.
8. **Personal scale only.** Tens of jobs/day, not thousands. Bulk crawling is what gets flagged.
9. **Prefer ATS-direct.** Company career pages (Greenhouse/Lever/Ashby) are the least hostile and most reliable source of truth.
10. **When in doubt, ask.** If a source's ToS is unclear, mark it `UNKNOWN` and leave it out of P0.

---

## 9. Definition of done for Phase 0

- [x] `specs/01-findings.md` exists and follows §5's structure.
- [x] Every §2 question has an answer or an explicit `UNKNOWN` + why it couldn't be answered.
- [x] At least 3 job sources recommended, each with ban risk + link.
- [x] At least 1 resume representation + 1 rendering toolchain recommended, with a docx **and** pdf path. *(pdf = RenderCV verified; docx = docxtpl/python-docx, **UNVERIFIED** — listed as gap #3)*
- [x] A clear ADOPT/ADAPT/BUILD verdict per pipeline stage (§7), with the gaps listed.
- [x] A proposed stack (§7 of findings) with every choice marked "needs user sign-off".
- [x] Open questions listed (§9 of findings) — no silent assumptions.
- [x] Research budget respected (§1); no code written; nothing installed; no accounts created. *(budget was extended to 25 calls mid-run; 25 used — §1 line above still reads 5, noted in parking lot)*

### Stop and ask the user if

- A decision is a preference, not a fact (stack, output format, which sources).
- Two options are close and the tradeoff is personal (e.g. local model quality vs. API cost).
- A "free" resource turns out to need a key, a signup, or a paid tier.
- A promising repo looks abandoned, unlicensed, or ToS-hostile — don't quietly include it.
- You're about to exceed the budget.

### Do not

- Do not start Phase 1 (building) in the same breath. Phase 0 ends with findings + a question, then wait.
- Do not pick the stack unilaterally.
- Do not write "we could build X" without first proving no existing tool covers X.

---

## 10. Open questions for the user (answer before/with findings)

1. **Target roles** — exact titles or title families? (e.g. "Backend Engineer", "Data Analyst")
2. **Locations** — countries/cities, or remote-only? Any visa/work-auth constraints?
3. **Seniority** — junior / mid / senior? Any hard exclusions?
4. **Salary floor** — filter out below X? (or ignore)
5. **Source priorities** — which boards actually matter for your field? (LinkedIn is the risky one — do we skip it entirely?)
6. **Resume format today** — `.docx`, `.pdf`, or plain text? Do you have a master version with everything in it?
7. **Bullet bank** — are you willing to maintain a YAML/Markdown list of achievement bullets that tailoring draws from? (This is what prevents fabrication.)
8. **LLM** — local-only (slower, free, private) or is a cheap API acceptable as an option?
9. **Volume** — how many applications per week realistically? (Sets the scale + rate limits.)
10. **Output** — is `.docx` required, or is PDF enough? Any ATS you've been rejected by that we should target?

---

## 11. Parking lot

Ideas noticed but deliberately out of scope for Phase 0. Add here instead of chasing them.

- (empty)
