# 01 — Findings

> Phase 0 research output. **Nothing was installed, cloned, executed, or called live.** All evidence comes from public docs / repo pages fetched on **2026-12-17**.
> **Confidence labels:** `VERIFIED` = read directly in fetched vendor docs / repo page on 2026-12-17 · `LIKELY` = inferred from something verified or from well-known general knowledge, not directly checked this pass · `UNKNOWN` = not researched or source unavailable.
> **Budget:** 25 web fetches/searches used (cap 25 as agreed mid-run; `00-gather-info.md` §1 still literally says 5 — flagging for update). 2 `websearch` calls returned no results; everything else was direct `webfetch`. ~10 repos read at README/metadata level; none deep-dived (no source code / issues read).

---

## TL;DR

- **Use (sources):** Public, no-auth ATS JSON APIs — **Greenhouse**, **Lever**, **Ashby** are all `VERIFIED` read-only and are the P0 source set (lowest ban risk, richest structured data).
- **Use (resume):** **JSON Resume schema** as the master-resume format, **RenderCV** for PDF output; DOCX needs a thin `docxtpl`/`python-docx` layer (unverified this pass).
- **Avoid:** **JobSpy** and anything that scrapes LinkedIn/Indeed/Glassdoor (blocking, ToS-hostile, ban risk); **AIHawk / Jobs_Applier_AI_Agent** and anything that auto-submits (hard reject); Workable's account API (needs token).
- **Biggest opportunity / biggest unknown:** **career-ops** (89k★, MIT, pushed 2026-12-16) already claims ingest → score → tailor → track with "you press Submit", but it is built around AI coding CLIs and a "shared map" — whether it can run fully local/CLI-first is **UNKNOWN**. Biggest coverage gap: free feeds (Remotive, RemoteOK, Arbeitnow, Himalayas, WWR RSS, HN Algolia) and free aggregators (Jooble, JSearch, USAJobs) were **not verified** — budget ran out before reaching them.
- **Next step:** you answer §9 (esp. target roles/locations, DOCX-vs-PDF, local-LLM-only, which boards) and sign off the §7 stack; then one short Phase 1 session deep-dives career-ops + ResumeForge and verifies the free feeds + DOCX toolchain before any building.

---

## 1. Job sources

### 1a. ATS-direct public APIs (preferred per §8 of spec)

| Source | Type | Auth | Free? | Coverage | Ban risk | Verdict | Link | Checked |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Greenhouse Job Board API | API (JSON) | None for GET (vendor notes GET "may be rate limited"; POST application needs Basic Auth — **not used**) | Yes | Companies hosted on Greenhouse (startup→large, US-heavy/global); needs per-company `board_token` | None–low | **ADOPT (P0)** | https://developers.greenhouse.io/job-board.html | 2026-12-17 `VERIFIED` |
| Lever Postings API | API (JSON) | None for GET (EU host: `api.eu.lever.co`; POST needs API key — **not used**) | Yes | Companies hosted on Lever; filter by location/team/commitment | None–low | **ADOPT (P0)** | https://github.com/lever/postings-api | 2026-12-17 `VERIFIED` |
| Ashby Job Postings API | API (JSON) | None mentioned | Yes | Ashby-hosted startups/scale-ups; `workplaceType` OnSite/Remote/Hybrid | None–low | **ADOPT (P0)** | https://developers.ashbyhq.com/docs/public-job-posting-api | 2026-12-17 `VERIFIED` |
| Workable SPI v3 (`GET /spi/v3/jobs`) | API (JSON) | **Bearer token required** (account API) | Only with Workable account | Workable customers | n/a | **REJECT for P0** (needs account) | https://workable.readme.io/reference/jobs | 2026-12-17 `VERIFIED` |
| Workable public widget API (`apply.workable.com/api/v1/widget/accounts/{sub}?details=true`) | API (JSON) | Unknown | Unknown | Workable customers | Unknown | **UNKNOWN** — verify in Phase 1 or drop | — (not fetched) | not checked |
| SmartRecruiters `/feed/publications` (posting API doc) | API (JSON) | `X-SmartToken` header (token from SR job-board product) | Token-based | SmartRecruiters job boards | Low if token | **NOT P0** (not unauthenticated). Candidate `api.smartrecruiters.com/v1/companies/{company}/postings` is **UNKNOWN** (not verified) | https://developers.smartrecruiters.com/docs/get-job-postings | 2026-12-17 `VERIFIED` (token required) |
| Recruitee, Personio, others | API/feed | Unknown | Unknown | Unknown | Unknown | **UNKNOWN** — not checked | — | not checked |

#### Greenhouse — endpoint shape & gotchas `VERIFIED`
- **List jobs:** `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs` — returns `id, title, updated_at, location.name, absolute_url`. Add `?content=true` for description/departments/offices; per-job detail exposes `first_published`, `content` (HTML), and `pay_input_ranges` with `?pay_transparency=true`.
- **Gotchas:** you must maintain a seed list of `board_token`s (e.g. `stripe`, `figma`); no global search across all Greenhouse companies; GET reads are "may be rate limited" → keep ≤1 req/s per host + cache; never call the POST application route.

#### Lever — endpoint shape & gotchas `VERIFIED`
- **List postings:** `GET https://api.lever.co/v0/postings/{site}?mode=json` (optional `skip`, `limit`, `location`, `commitment`, `team`, `department`, `level`, `group`; EU: `api.eu.lever.co`).
- **Fields:** `id, text, categories{location, commitment, team, department, allLocations}, country, descriptionPlain, lists[], hostedUrl, applyUrl, workplaceType, salaryRange, opening/description`.
- **Gotchas:** README explicitly says published jobs "may be scraped by third parties" — read-only GET is sanctioned; again needs `{site}` seed list; `descriptionPlain` is nice for scoring (no HTML stripping needed).

#### Ashby — endpoint shape & gotchas `VERIFIED`
- **List postings:** `GET https://api.ashbyhq.com/posting-api/job-board/{JOB_BOARD_NAME}?includeCompensation=true` (page updated 2026-10-23).
- **Fields:** `title, location, secondaryLocations, department, team, isRemote, workplaceType, descriptionHtml, descriptionPlain, publishedAt, employmentType, jobUrl, applyUrl, compensation`.
- **Gotchas:** seed list of job-board names needed; no auth documented (no key to manage).

### 1b. Free feeds / aggregators

| Source | Type | Auth | Free? | Coverage | Ban risk | Verdict | Link | Checked |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Remotive | API (JSON, candidate) | Unknown | Likely free | Remote-only, worldwide | Low if official API | **UNKNOWN** — not fetched this pass | https://remotive.com | not checked |
| RemoteOK | API (JSON, candidate) | Unknown | Likely free | Remote-only, tech | Unknown | **UNKNOWN** — not fetched | https://remoteok.com | not checked |
| Arbeitnow | API (JSON, candidate) | Unknown | Likely free | EU / remote-heavy | Unknown | **UNKNOWN** — not fetched | https://www.arbeitnow.com | not checked |
| Himalayas | API / RSS (candidate) | Unknown | Unknown | Remote-only | Unknown | **UNKNOWN** — not fetched | https://himalayas.app | not checked |
| We Work Remotely RSS | RSS | None expected | Yes | Remote-only, tech/design | Low | **UNKNOWN** — not fetched | https://weworkremotely.com | not checked |
| HN "Who is hiring" via Algolia | API (JSON) | None historically | Yes | Monthly thread, global tech | Low | **UNKNOWN** — `hn.algolia.com/api` fetch returned empty | https://hn.algolia.com/api | 2026-12-17 (fetch empty) |
| 4dayweek.io `/api/v2/jobs` | API (JSON) | None per career-ops provider docs | Yes (robots-allowed per their note) | 4-day-week / reduced-hours roles | Low | **LIKELY** — listed in career-ops provider docs; endpoint not independently fetched | https://github.com/career-ops-hq/career-ops/blob/main/docs/SUPPORTED_JOB_BOARDS.md | 2026-12-17 (secondary source) |
| a16z speedrun talent network `/api/v1/jobs` | API (JSON) | Zero-auth per career-ops provider docs | Yes | ~200 a16z portfolio startups | Low | **LIKELY** — same caveat | https://github.com/career-ops-hq/career-ops/blob/main/docs/SUPPORTED_JOB_BOARDS.md | 2026-12-17 (secondary source) |
| Adzuna | API (JSON) | **API key via signup** | Free tier exists; quota **UNKNOWN** | Multi-country aggregator | Low | **NOT P0** without a key; optional later if you accept a key | https://developer.adzuna.com/ | 2026-12-17 `VERIFIED` (key required) |
| Jooble | API | Key (likely) | Unknown | Aggregator | Unknown | **UNKNOWN** — not fetched | — | not checked |
| JSearch (RapidAPI) | API | RapidAPI key | Unknown | Wrapper — coverage/ToS **UNKNOWN** | Unknown | **UNKNOWN** — not fetched, not recommended for P0 | — | not checked |
| USAJobs | API | Key + email (historically) | Free | US federal jobs only | Low | **UNKNOWN** — not fetched; likely irrelevant unless targeting US federal | — | not checked |

**Coverage answer (A5):** `UNKNOWN` by design — root roles/locations are not yet known (open question 1–2). ATS-direct coverage is strong for companies that use Greenhouse/Lever/Ashby, but **there is no global keyword search across them** — coverage depends on the seed list of company boards, which is a user decision.

**Ban-risk rationale (A4):** ATS public GET APIs = none/low (official, documented read endpoints; Lever even notes third-party scraping of published jobs). Adzuna with own key = low. LinkedIn/Indeed/Glassdoor/ZipRecruiter/Wellfound scraping = **high** (see §2). Anything requiring login = disallowed by policy.

---

## 2. Scrapers

| Lib / project | What it hits | Login needed? | License | Activity / size | Ban risk | Verdict | Link | Checked |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **JobSpy** (`speedyapply/JobSpy`, formerly `cullenwatson/JobSpy`) | Scrapes LinkedIn, Indeed, ZipRecruiter, Glassdoor, SEEK, Naukri, HelloWork, Bayt, BDJobs; Google Jobs unavailable | No login in the API, but aggressive blocking → README itself recommends proxies; LinkedIn throttles bursts with 429, Glassdoor limits >~2 req/s | MIT | Active; 5.1k★; Python lib + `jobspy` CLI + `mcp-jobspy` MCP server | **Medium–high** (scrapes LinkedIn/Indeed/Glassdoor; README: "all the job board sites are aggressive with blocking") | **REJECT for P0** (ToS-hostile, §8 policy) · **MINE FOR IDEAS**: its normalized `JobPost` schema is a good model for our `jobs` table | https://github.com/speedyapply/JobSpy | 2026-12-17 `VERIFIED` |
| **JobFunnel** | Seed-list scraper (historically Glassdoor/Indeed/etc.) | Unknown | Unknown | **UNKNOWN** — not fetched | High if it scrapes LinkedIn/Indeed | **UNKNOWN — not recommended**; do not adopt without re-check, and any LinkedIn/Indeed scraping is rejected by policy anyway | GitHub search: https://github.com/search?q=JobFunnel&type=repositories | not checked |
| **linkedin-api** | LinkedIn private endpoints | Yes (uses user session/cookies) | Unknown | Unknown | **HIGH** | **REJECT** — policy §8.1 prohibits logged-in automation; touches the user's real LinkedIn account | GitHub search: https://github.com/search?q=linkedin-api&type=repositories | not checked |
| **AIHawk** (`feder-cr/Jobs_Applier_AI_Agent`) | LinkedIn "easy apply" auto-applier | Yes (logs in as user) | Unknown | Exists (61 repos match "AIHawk"; description "AI job application bot, automated j…"); stars/last commit unknown | **HIGH** | **REJECT** — hard filter: auto-submits applications and logs in | https://github.com/feder-cr/Jobs_Applier_AI_Agent | 2026-12-17 `VERIFIED` exists via GitHub search API |
| **career-ops `providers/`** (MIT) | Per docs: a directory of one-file provider modules, each one board, typed API / Atom / RSS / HTML-parser (e.g. 4 Day Week API, a16z speedrun API) | None for API/Atom/RSS modules | MIT | Active (pushed 2026-12-16), 89k★ | Low for API/Atom/RSS providers; **each `parser` provider needs per-site review** | **ADAPT / MINE FOR IDEAS** — closest thing found to a "public-endpoints-only" source library | https://github.com/career-ops-hq/career-ops/blob/main/docs/SUPPORTED_JOB_BOARDS.md | 2026-12-17 `VERIFIED` (doc table) |

**Answer to B4 (is there a maintained library that only uses public endpoints?):** No standalone library was verified. The partial exception is **career-ops `providers/`** (MIT, active), which mixes clean API/Atom/RSS modules with HTML parsers and is coupled to its agent app. For P0 the honest path is **three thin fetch functions for Greenhouse/Lever/Ashby** (or lifting career-ops provider code with attribution) rather than any scraping library.

---

## 3. Resume pipeline

### Representation — recommendation: **JSON Resume schema** (master resume) + a small YAML bullet bank
- **What it is:** JSON Resume v1.11.0, MIT, Draft-07 JSON Schema, 14 optional sections (`basics`, `work[]` with `highlights[]` and `keywords[]`, `education`, `projects`, `skills`, …) plus a `custom` extension object; also ships a **job-description schema** (`/job-description-schema`) and a `resume validate` CLI. `VERIFIED` (schema v1.11.0, sections, validation CLI). Link: https://jsonresume.org/schema/ · Checked 2026-12-17.
- **Why:** it is the only widely-tooled, permissively-licensed *structured* resume format; `work[].highlights[]` maps 1:1 to a bullet bank; JSON is trivial to hash, diff, and feed to a selector; JSON Schema gives validation for free. Downside: no native concept of "bullet ID + source trace" → add that in a side-car `bullets.yaml` (keyed by `id`, with `tags[]`, `text`, optional `variants[]`) so tailoring can select/reorder and every output line traces to a source bullet.
- **Alternatives:** RenderCV YAML (fine as a *render* input, worse as a master store because bullets are presentation-coupled); Reactive Resume (web app, not checked this pass → `UNKNOWN`).

### Rendering — recommendation: **RenderCV for PDF**, **`docxtpl`/`python-docx` template for DOCX**
- **RenderCV** (`rendercv/rendercv`): 18.1k★, MIT, very active, Python 3.12+ (fits user's 3.13.1). YAML (Pydantic-validated, JSON-schema'd) → **PDF via Typst** (`rendercv render file.yaml`, `rendercv new "Name"`); themes `classic`, `engineeringresumes`, `sb2nov`, `moderncv`, `harvard`, `ink`, `opal`, `ember`; ships an AI-agent skill. **PDF path `VERIFIED`; DOCX output NOT mentioned → treat as unsupported (`UNKNOWN`).** Link: https://github.com/rendercv/rendercv · Checked 2026-12-17.
- **DOCX path — gap:** no verified DOCX path yet. Best candidates are `docxtpl` (Jinja2 templating inside a `.docx`, built on `python-docx`) and `python-docx` directly — **LIKELY** work on Windows/Python 3.13 but **not verified this pass** → Phase 1 needs a ~30-min spike: one `template.docx` with Jinja placeholders (`{{ summary }}`, `{% for b in bullets %}`), filled from the tailored JSON. JSON Resume → HTML → PDF themes (resume-cli / Reactive Resume) are an alternative PDF path but heavier (Node/browser); not verified.
- **Recommendation:** RenderCV for PDF (production quality, styled); docxtpl for DOCX (ATS-safe, user-editable). Generate both from the same tailored structured object. Both `needs user sign-off` (and DOCX spike `needs verification`).

### Parsing — recommendation: **avoid it; hand-author once** (fallback: `docx2txt`/`pdfplumber`, unverified)
- `pyresparser`, `resume-parser`, `docx2txt`, `pdfplumber`: **`UNKNOWN` — none fetched this pass.** `docx2txt`/`pdfplumber` are well-known small extractors (`LIKELY` usable), `pyresparser` is older and heavy (`LIKELY` stale).
- **Why skip parsing:** parsing the master resume is a one-time, high-stakes accuracy problem; heuristically parsed data is exactly where fabrication/omission bugs start. Converting the user's master resume into `master.json` (JSON Resume) once by hand (or with a one-off LLM extraction that the user reviews line-by-line) is deterministic from then on. Size: S.
- If the user insists on automatic import: `docx2txt` for .docx + `pdfplumber` for .pdf to get raw text, then a human-reviewed pass into `master.json` — verify both in Phase 1.

### Tailoring — recommendation: **deterministic bullet-bank selection/reorder** (+ optional local LLM rewording that is constrained to the bank)
- **What exists:**
  - **ResumeForge** (`magicapple123/ResumeForge`): "A **local-first AI resume workbench: no account**…", Apache-2.0, Python 3.11–3.13 + Node 20.19+, "11,000+ tests passing" badge; full feature set not captured (README truncated) → `LIKELY` relevant, exact tailoring model/format support **`UNKNOWN`**. Link: https://github.com/magicapple123/ResumeForge · Checked 2026-12-17. **ADAPT candidate — deep-dive first.**
  - **career-ops**: scores each job 1–5 against CV and tailors an ATS-friendly resume + cover letter, but does it via AI coding CLIs (Claude Code/Codex/etc.) → free-form LLM generation, no bullet-bank provenance documented → **MINE FOR IDEAS** (scoring rubric, packet layout), not adoptable as-is for "no fabrication" guarantee.
  - Keyword-gap / ATS-score checkers (KeyBERT, YAKE, spaCy, sentence-transformers and similar): **`UNKNOWN` — not fetched this pass.**
- **How fabrication is prevented (proposed):** (1) bullet bank is closed-world: every bullet has an `id`; (2) selector ranks bank bullets by embedding similarity + keyword overlap with the JD; (3) LLM (if enabled) may only *reword a bank bullet*, never add facts, and output must carry `source_bullet_id`; (4) an automatic validator rejects any tailored line without a source id, or with numbers/skills not present in that source bullet; (5) the gap report lists JD requirements with no matching bank bullet — it *reports* gaps, never fills them; (6) a `diff`/review is always shown before export. No existing verified tool does all of this → **BUILD (size M) on top of the chosen renderer.**

---

## 4. Local LLM

| Tool / model | Size | Runs on CPU? | Quality note | License | Link | Checked |
| --- | --- | --- | --- | --- | --- | --- |
| **model2vec** + `minishlab/blink-8M` (static embeddings) | ~30 MB (7.7M params); sparse `shimmer` variant <1 MB (76k params) | **Yes** — static embeddings, Rust backend, no torch/transformers; README claims up to 30,000× faster than transformer embeddings on CPU | Semantic similarity / ranking only (no generation). Good fit for JD↔resume matching + bullet ranking; quality below cross-encoder rerankers but plenty for ranking | MIT | https://github.com/MinishLab/model2vec | 2026-12-17 `VERIFIED` |
| **fastembed** + `BAAI/bge-small-en-v1.5` (default) | 384-dim ONNX model (~tens of MB, exact size not captured); sparse + reranker models also available | **Yes** — ONNX runtime, no GPU or torch; persistent `cache_dir`, offline mode | Stronger semantic quality than static embeddings (expected); slightly heavier dep (onnxruntime) | Apache-2.0 | https://github.com/qdrant/fastembed | 2026-12-17 `VERIFIED` |
| sentence-transformers | Downloads model weights (hundreds of MB typical) | `LIKELY` needs PyTorch → heavier install | Reference quality; not fetched this pass → `UNKNOWN` | Apache-2.0 `LIKELY` | https://www.sbert.net | not checked |
| **Ollama** (local generation runner) | Model-dependent (GBs per model) | `LIKELY` yes (CPU inference works, small models only) | Repo page fetched but the README body was not captured (nav-only) → license/Windows install steps/models **`UNKNOWN`** this pass; `LIKELY` MIT and Windows-native | `LIKELY` MIT | https://github.com/ollama/ollama | 2026-12-17 (repo reachable, details not captured) |
| llama.cpp / LM Studio | Model-dependent | `LIKELY` yes | `UNKNOWN` — not checked; alternatives to Ollama | `UNKNOWN` | — | not checked |
| Small generation models (1–3B instruct class, e.g. Qwen2.5/Llama 3.2 family) | 1–3B quantized ≈ 0.7–2 GB | `LIKELY` yes, slow-ish | `UNKNOWN` — **not evaluated this pass**; must be tested on the user's laptop for bullet rewording / JD keyword extraction / short cover letters | varies by model | — | not checked |
| Cheapest paid API fallback | n/a | n/a | `UNKNOWN` cost/limits; keep behind a pluggable provider interface, optional, off by default | n/a | — | not checked |

**Recommendation**
- **Embeddings (matching/ranking):** **model2vec** as the default (30 MB, no torch, near-instant on CPU, MIT) — ideal for scoring hundreds of postings + ranking bullet bank; offer **fastembed** as a quality-upgrade config option. Both `needs user sign-off`.
- **Generation (rewording, cover letters):** **template-first, LLM-optional.** Use **Ollama** locally if the user's laptop handles a 1–3B model acceptably; otherwise skip the LLM for P0 and use deterministic templates + bank selection. Keep a provider-agnostic interface so an API key can be plugged in later. `needs user sign-off` + Phase 1 hardware check.
- **Why not paid API by default:** nothing requires it for P0 (scoring works with embeddings; bullet selection is deterministic). API stays optional, off unless configured.

---

## 5. Tracking + scheduling

**Existing self-hosted trackers (see §6 for stars/licences):** all four found (career-ops, job-ops, Dossier, JobSync) are **web-app / dashboard / Docker** products, not CLI-first; none was verified as a lightweight library that can be embedded in a `jt` CLI. job-ops's GitHub licence is `NOASSERTION` (unusable without clarification), Dossier is AGPL-3.0 + Next.js + Docker, JobSync needs Docker. → **Recommendation: BUILD the 4-table SQLite tracker directly** (stdlib `sqlite3`, no deps, size **S**), and **MINE FOR IDEAS** the status vocabulary (`draft → applied → interview → offer / rejected / ghosted`, `follow_up_at`). `needs user sign-off`.

**Minimal schema sketch** (same as `00-gather-info.md` §7, slightly extended for provenance):

```sql
jobs(id, source, source_job_id, company, title, location, remote, url,
     description, posted_at, fetched_at, hash,
     UNIQUE(source, source_job_id), UNIQUE(hash))          -- idempotent ingest
scores(job_id, score, score_embed, score_keyword,
       matched_keywords, missing_keywords, model, scored_at)
applications(job_id, status, applied_at, resume_path, cover_path,
             notes, follow_up_at)
runs(id, started_at, source, fetched, new, errors)
```

**Scheduling — recommendation: Windows Task Scheduler** running `jt fetch` once or twice a day, with the CLI itself enforcing ≤1 req/s per host and back-off. Alternatives: a long-running Python loop (dies on sleep/reboot, needs its own lock file) and `cron` via WSL (extra layer, splits the environment). Task Scheduler is native to the user's machine and needs no extra software; this is **`LIKELY`** correct (standard Windows feature — not web-verified this pass; verify trigger syntax in Phase 1). `needs user sign-off`.

| Option | How | Notes | Verdict | Link | Checked |
| --- | --- | --- | --- | --- | --- |
| Windows Task Scheduler | Daily trigger → `jt fetch` | Native, survives reboot, runs only when laptop is on | **Recommended** (`LIKELY`) | https://learn.microsoft.com/en-us/windows/win32/taskschd/task-scheduler-start-page | not checked |
| Long-running Python loop | `while True: sleep(86400)` | Fragile on sleep/reboot | Not recommended | — | not checked |
| cron via WSL | `cron` in WSL2 | Extra environment, paths diverge | Not recommended | — | not checked |

---

## 6. Prior art

GitHub searches run via API on 2026-12-17: `job application tracker in:name,description` (26,487 results), `resume tailor in:name,description` (10,898 results) — both sorted by stars returned **career-ops** first; `AIHawk in:name,description` returned 61 repos.

| Repo | Stars | Last commit (pushed_at) | License | Does | Verdict | Link | Checked |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **career-ops-hq/career-ops** | 89,063 | 2026-12-16 (created 2026-04-04; 778 open issues; 16,168 forks) | MIT | "Open-source AI job search agent and job finder with a shared map of who's hiring: millions of job postings from tens of thousands of companies. Scores each job 1-5 against your CV, tailors an ATS-friendly resume and cover letter, preps interviews and tracks applications. You press Submit. Runs locally in Claude Code, Codex and other AI CLIs." Has `providers/` (API/Atom/RSS/parser modules) and `docs/SUPPORTED_JOB_BOARDS.md`. JavaScript. | **ADAPT candidate — needs deep-dive + sign-off.** Does the whole pipeline, no auto-submit, MIT, very active. Unknowns: dependency on an AI coding CLI (likely paid/cloud LLM), whether the "shared Map" is a hosted service (privacy), quality/stability of a 8-month-old, 89k★ project with 778 open issues. | https://github.com/career-ops-hq/career-ops | 2026-12-17 `VERIFIED` (GitHub API + README + boards doc) |
| **DaKheera47/job-ops** | 4,310 | 2026-12-02 (created 2025-12-11; 87 open issues) | **`NOASSERTION`** ("Other" — not a recognised OSS licence → flag) | "DevOps principles applied to job hunting. A self-hosted pipeline to track, analyze, and assist your application process." README: "One search across every board. One click to tailor your CV. One place to track it all. **You still apply to every job yourself.**" TypeScript, Docker image, web dashboard. | **MINE FOR IDEAS** — closes the full loop but is a Docker/Next.js web app, not CLI, and licence is unclear → cannot adopt. | https://github.com/DaKheera47/job-ops | 2026-12-17 `VERIFIED` (GitHub API + README) |
| **AienTech/dossier** | not captured | not captured | AGPL-3.0 (README badge) | "Your job search, on your own server: one profile, a tailored resume and cover letter for every job, and every application tracked from draft to offer." Next.js 16, Docker. | **IDEAS** — right feature set, but AGPL + web app/Docker + no stars/activity data → not adopting. | https://github.com/AienTech/dossier | 2026-12-17 `VERIFIED` (README header) |
| **magicapple123/ResumeForge** | not captured | not captured (CI + release badges present) | Apache-2.0 | "A local-first AI resume workbench: no account…"; Python 3.11–3.13, Node 20.19+, "11,000+ tests passing" badge. Rest of README not captured → exact features/tailoring approach **`UNKNOWN`**. | **ADAPT candidate** for the tailoring/rendering stage — needs a deep-dive (features, formats, LLM backend, CLI/GUI). | https://github.com/magicapple123/ResumeForge | 2026-12-17 `VERIFIED` (README header only) |
| **Gsync/jobsync** | badge present (value not captured) | not captured | badge present (value not captured) | "Self-hosted job search assistant with AI-powered resume review, job matching, and automated discovery"; local AI via Ollama or any OpenAI-compatible server; MCP server; Docker. | **IDEAS** | https://github.com/Gsync/jobsync | 2026-12-17 `VERIFIED` (README header) |
| **feder-cr/Jobs_Applier_AI_Agent** (AIHawk) | not captured | not captured | not captured | "AI job application bot, automated j…" (auto-applies, LinkedIn easy-apply style) | **REJECT** — hard filter: auto-submits; logged-in automation | https://github.com/feder-cr/Jobs_Applier_AI_Agent | 2026-12-17 `VERIFIED` exists (GitHub search API) |
| **speedyapply/JobSpy** | 5,100 | active | MIT | Scraper for LinkedIn/Indeed/ZipRecruiter/Glassdoor/etc. (see §2) | **REJECT for P0**, mine the `JobPost` schema | https://github.com/speedyapply/JobSpy | 2026-12-17 `VERIFIED` |

### Rubric scores (§4) — 1–5, higher is better. *Judgment from fetched docs only; not deep-dived.*

| Candidate | Fit | Ban risk | Local-only | Windows | Maintenance | License | Dep. weight | Data quality | Link | Checked |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Greenhouse / Lever / Ashby APIs | 4 | 5 | 4 (fetch then offline) | 5 | 5 | 5 (public docs) | 5 (stdlib HTTP) | 5 (JSON, stable IDs) | https://developers.greenhouse.io/job-board.html | 2026-12-17 |
| career-ops | 5 | 4 | 3 (AI CLI / "Map" likely cloud) | 3 | 4 (very active, but young, 778 open issues) | 5 (MIT) | 4 | 4 | https://github.com/career-ops-hq/career-ops | 2026-12-17 |
| job-ops | 4 | 4 | 4 | 2 (Docker) | 4 | 2 (`NOASSERTION`) | 2 (Docker/TS) | 3 | https://github.com/DaKheera47/job-ops | 2026-12-17 |
| Dossier | 4 | 4 | 3 | 2 (Docker) | ? | 3 (AGPL) | 2 | 3 | https://github.com/AienTech/dossier | 2026-12-17 |
| ResumeForge | 3 | 5 | 4 | 3 (Python+Node) | 4 (CI badge) | 5 (Apache-2.0) | 3 | ? | https://github.com/magicapple123/ResumeForge | 2026-12-17 |
| JSON Resume schema | 5 | 5 | 5 | 5 | 4 | 5 (MIT) | 5 | 5 | https://jsonresume.org/schema/ | 2026-12-17 |
| RenderCV | 5 | 5 | 5 | 4 | 5 | 5 (MIT) | 5 | 4 | https://github.com/rendercv/rendercv | 2026-12-17 |
| model2vec | 4 | 5 | 5 | 4 | 4 | 5 (MIT) | 5 | 4 | https://github.com/MinishLab/model2vec | 2026-12-17 |
| fastembed | 4 | 5 | 4 (offline after model download) | 4 | 5 | 5 (Apache-2.0) | 4 | 4 | https://github.com/qdrant/fastembed | 2026-12-17 |
| JobSpy | 4 | 1 (LinkedIn/Indeed scrape) | 5 | 4 | 4 | 5 (MIT) | 3 | 4 | https://github.com/speedyapply/JobSpy | 2026-12-17 |

---

## 7. Recommended stack (proposal, not decision — every item **needs user sign-off**)

**Stage-by-stage verdict (§6 decision rules):**

| Stage | Verdict | How | Size |
| --- | --- | --- | --- |
| [1] INGEST | **COMPOSE** (gap S) | Own thin fetchers for Greenhouse/Lever/Ashby JSON APIs (+1–2 free feeds once verified); borrow `JobPost` normalization ideas from JobSpy and (optionally) provider code from career-ops (MIT, attribute) | S–M |
| [2] FILTER | **BUILD** (trivial, S) | Config-driven SQL/Python rules: title regex, location/remote, seniority, age, blacklist | S |
| [3] SCORE | **COMPOSE** (gap S) | model2vec (or fastembed) embedding similarity + keyword coverage → hybrid score + matched/missing keywords stored | S |
| [4] REVIEW | **BUILD** (`jt list/show`) | Human picks; nothing auto-proceeds | S |
| [5] TAILOR | **BUILD/COMPOSE** (gap M) | Bullet-bank selector + optional Ollama rewording with provenance validation → RenderCV (PDF) + docxtpl template (DOCX) | M |
| [6] PACKET | **BUILD** (trivial, S) | Copy tailored resume(s) + letter + link + notes to `out/<job_id>/` | S |
| [7] TRACK | **BUILD** (S) | 4-table SQLite + `jt apply` / `jt export --csv`; no web dashboard | S |

1. **Language/runtime: Python 3.13 CLI (`jt`)** — RenderCV, model2vec, fastembed, docxtpl are all Python; single ecosystem, matches installed Python. *Alternative if you'd rather reuse career-ops directly: Node/JS — decide after deep-dive.* **Needs sign-off.**
2. **Sources P0: Greenhouse + Lever + Ashby public JSON APIs** — `VERIFIED`, no auth, structured, low ban risk; seeded by a per-company board list you provide. **Needs sign-off (incl. seed company list).**
3. **One additional free feed** (Remotive / RemoteOK / Arbeitnow / WWR RSS / HN Algolia — whichever verifies cleanly in Phase 1) — broadens beyond ATS-hosted companies. **Needs sign-off + verification.**
4. **Storage: SQLite via stdlib `sqlite3`** (4 tables, `jobs/scores/applications/runs`) + files on disk (`master.json`, `bullets.yaml`, `out/<job_id>/`). **Needs sign-off.**
5. **Master resume: JSON Resume JSON + `bullets.yaml` bullet bank** (bullet IDs = provenance). **Needs sign-off.**
6. **Matching: model2vec default (MIT, ~30 MB, CPU) with fastembed as a config option** — no torch, no GPU. **Needs sign-off.**
7. **Tailoring: deterministic bank selection/reorder; optional local Ollama rewording constrained to bank bullets; gap report only** — no fabricated claims, every line traceable. **Needs sign-off.**
8. **Rendering: RenderCV for PDF (verified) + `docxtpl`/`python-docx` template for DOCX (unverified, Phase 1 spike).** **Needs sign-off.**
9. **Config: TOML/YAML file** holding sources + params, filters, resume path, output dir, LLM provider (local Ollama default, API optional/off), rate limits ≤1 req/s. **Needs sign-off.**
10. **Scheduling: Windows Task Scheduler daily `jt fetch`** (P1). **Needs sign-off.**
11. **Prior-art reuse decision: 1 deep-dive session on career-ops (+ ResumeForge)** before writing any code — choose **ADAPT** (wrap/reuse providers or workbench) vs **build thin**. **Needs sign-off.**

---

## 8. Gaps — what still has to be built

| # | Gap | Why nothing existing covers it | Rough size |
| --- | --- | --- | --- |
| 1 | **Bullet-bank-constrained tailoring with provenance validation** (every output line maps to `source_bullet_id`; validator blocks new numbers/skills; gap report never fills gaps) | career-ops tailors via AI CLI free-form; ResumeForge's approach unverified; no verified tool implements closed-world bullet provenance | M |
| 2 | **Thin CLI orchestration (`jt`) of fetch→list→score→tailor→packet→track** | End-to-end repos found are Docker/web dashboards (job-ops, Dossier, JobSync) or AI-CLI agent plugins (career-ops); none is a plain CLI-first local pipeline matching §7 | M (glue only, per stage S) |
| 3 | **DOCX renderer from tailored JSON** | RenderCV is PDF-only; JSON Resume DOCX exporters not verified | S |
| 4 | **Public-ATS fetcher module (Greenhouse/Lever/Ashby) with cache/backoff/seed-list config** | No standalone maintained public-endpoints-only library verified; career-ops providers exist but coupled to its app (and may be lifted, MIT) | S–M |
| 5 | **Free-feed connectors** (Remotive/RemoteOK/Arbeitnow/HN Algolia/WWR RSS) | Not verified this pass; likely trivial JSON/RSS fetchers once endpoints confirmed | S (after verification) |
| 6 | **Hybrid score (embeddings + keyword coverage) with stored matched/missing keywords** | No verified existing tool stores per-job matched/missing keyword sets against a personal resume as a library | S–M |
| 7 | **Resume parsing (only if you don't hand-author `master.json`)** | Existing parsers unverified/stale; manual one-time conversion avoids accuracy risk | S |

---

## 9. Open questions for the user

**From the spec (`00-gather-info.md` §10) — still unanswered, needed before Phase 1:**
1. **Target roles** — exact titles or title families? (e.g. "Backend Engineer", "Data Analyst")
2. **Locations** — countries/cities, or remote-only? Any visa/work-auth constraints?
3. **Seniority** — junior / mid / senior? Any hard exclusions?
4. **Salary floor** — filter out below X, or ignore?
5. **Source priorities** — which boards actually matter for your field? Are you OK skipping LinkedIn/Indeed/Glassdoor entirely (recommended)?
6. **Resume format today** — `.docx`, `.pdf`, or plain text? Do you have one master version with everything in it?
7. **Bullet bank** — willing to maintain a YAML/Markdown list of achievement bullets that tailoring draws from? (This is what prevents fabrication.)
8. **LLM** — local-only (slower, free, private) or is a cheap API acceptable as an optional plug-in? What are your laptop's CPU/RAM (and GPU, if any)?
9. **Volume** — how many applications per week realistically? (Sets scale + rate limits.)
10. **Output** — is `.docx` required, or is PDF enough? Any ATS you've been rejected by that we should target?

**New, from this research:**
11. **Seed company list** — ATS-direct APIs need company board names (Greenhouse/Lever/Ashby). Do you have target companies, or should Phase 1 start with a small seed list you approve and grow it from there?
12. **career-ops / ResumeForge** — do you want me to spend one short session deep-diving them (read source/features) before deciding ADAPT vs build-thin? Are AI-coding-CLI dependencies (Claude Code/Codex etc.) and any cloud "shared map" features acceptable to you, or must everything stay 100% local?
13. **API keys** — are you willing to create any free API-key account (e.g. Adzuna, USAJobs) if coverage needs it, or strictly no accounts at all?
14. **DOCX** — if the docxtpl/python-docx path checks out, do you have a preferred existing resume `.docx` template we should mirror (fonts/layout)?
15. **Scheduling** — OK with Windows Task Scheduler running `jt fetch` automatically (daily/weekday), or run-on-demand only for now?

---

## 10. Parking lot

- Verify remaining free feeds/aggregators: Remotive, RemoteOK, Arbeitnow, Himalayas, WWR RSS, HN Algolia, Jooble, JSearch/RapidAPI, USAJobs (skipped — budget).
- Verify other ATS public APIs: Workable widget endpoint, SmartRecruiters `/v1/companies/{company}/postings`, Recruitee, Personio.
- Deep-dive ResumeForge, career-ops source (providers, Map backend, licence/telemetry), job-ops feature list, Dossier, JobSync.
- Reactive Resume, `resume-cli`, Typst/LaTeX templates as alternative rendering paths.
- Keyword extraction libraries (KeyBERT, YAKE, spaCy) for the gap report.
- Small local generation model evaluation on the user's actual hardware.
- Cover-letter templates (P1), follow-up email drafts (P2), browser autofill assist (P2), analytics on response rate (P2).
- Expose the pipeline as an MCP server (all prior-art tools seem to do this) — only after CLI works.
- Multi-language resumes / multi-country boards (P1).
- Update `00-gather-info.md` §1 budget line (says 5; actual agreed cap 25).
