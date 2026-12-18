# 02 — Make It a Functional CLI App (menu-driven terminal app)

**Status:** DONE — implemented 2026-12-18
**Owner:** user · **Executor:** agent
**Depends on:** Phase 1 done (working pipeline). This phase changes UX + packaging only; the engine stays the same.

### Implementation notes (deviations from the plan)

- **argparse kept, typer dropped:** the CLI engine already worked and is tested (44 tests); the
  menu layer provides the requested UX, so rewriting the parser into typer was dropped as pure
  risk with no user-visible gain. `jt --help` / all flags behave exactly as before.
- New deps actually added: `questionary` + `tomli-w` only (both pure-Python, small).
- Config resolution implemented as: `--config` flag > `JT_CONFIG` env var > project-folder
  `config.toml` > `%USERPROFILE%\JobTuiner\config.toml` fallback.
- The Settings editor rewrites `config.toml` without its comments; a `.backup` copy of the
  previous file is written on every save.
- Verified: `jt.exe` runs from a foreign directory, menu fallback works without a TTY, settings
  save/discard paths tested against a `JT_CONFIG` copy (real config untouched).

---

## 0. What you asked for

1. No more `.\jt.cmd ...` every time — a real installed command that works from any terminal.
2. A **menu system** — run `jt` (or open it) and choose things with arrow keys instead of remembering flags.
3. Configure basics from inside the app: sources on/off (LinkedIn stays off — it is already
   excluded by design; the settings screen will show that as a locked-out item, not a hidden one),
   cities, salary floor, LLM settings, etc.
4. It should feel like a terminal app, not a script collection.

## 1. What we will use (and why)

| Choice | Pick | Why |
| --- | --- | --- |
| Menu / prompts | **`questionary`** | Arrow-key select/confirm/checkbox prompts; pure-Python (prompt_toolkit underneath); Windows-safe; tiny. |
| Tables / output | **`rich`** (already installed) | Aligned tables, spinners, colors; used by questionary's ecosystem too. |
| Config writing | **`tomli-w`** | Write TOML back to `config.toml` safely (Python only reads TOML natively). Tiny, pure-Python. |
| CLI core | **`typer`** (already installed) | `argparse` stays for compatibility, but the installed entrypoint switches to typer: nicer help, same commands. |
| Packaging | **`pip install -e .`** (editable) + PATH fix | Standard for a personal tool: edit code → changes apply instantly. Console script `jt` lands in `%APPDATA%\Python\Python313\Scripts`; we add that one dir to the **user PATH** once (a `fix-path.cmd` will do it automatically). |

Explicitly NOT used: Textual / curses full-screen TUIs (overkill, fragile on Windows terminals),
Docker, Node, Electron. Zero heavyweight additions: three small pure-Python deps total
(`questionary`, `tomli-w`, and nothing else new — `rich`/`typer` are already present).

## 2. How it will be launched

- `jt` from any directory → opens the **main menu**.
- `jt menu` → same thing (explicit).
- Every existing command stays available: `jt fetch`, `jt list --min-score 80`, etc.
- Optional: `jt.cmd` in the project folder keeps working as a fallback if PATH isn't fixed.

### Where config/data lives (important after install)

The app must find its config even when run from another directory. Resolution order:

1. `--config path` flag, or `JT_CONFIG` environment variable if set
2. The project folder `F:\Personal Work\JobTuiner\config.toml` (current setup — default)
3. Fallback: `%USERPROFILE%\JobTuiner\` (auto-created with a default config on first run)

So `jt` works from any terminal, but all your data stays in the project folder unless you move it.

## 3. The menu tree (what you'll see)

```
┌─ JobTuiner ────────────────────────────────────────────┐
│  ▸ Fetch jobs                 (all sources, ~2 min)    │
│    Browse jobs                                         │
│    Today (3/day target, follow-ups)                    │
│    Applications & tracker                              │
│    Settings                                            │
│    Sources status                                      │
│    Health check (doctor)                               │
│    Quit                                                │
└────────────────────────────────────────────────────────┘
```

- **Browse jobs** → ranked list as a selectable table (filter submenu: min score / remote / family /
  source) → pick a job → **job menu**: Show details · Tailor + PDF · Build packet · Mark status
  (prepared/applied/interview/offer/rejected/ghosted/skipped) · Back.
- **Today** → progress line, due follow-ups, then "top suggestions" you can select straight into a job menu.
- **Applications & tracker** → list of all applications with statuses; change status; export CSV
  (asks for path, default `out\applications.csv`).
- **Settings** (writes `config.toml` via tomli-w, shows current values, asks before saving):

```
Sources        [x] greenhouse  [x] lever  [x] ashby  [x] remotive
               [x] remoteok    [x] arbeitnow  [x] himalayas  [x] wwr
               [ ] linkedin    <- LOCKED: never scraped (policy, not a setting)
Location       onsite cities  (edit list; current: Mumbai, Navi Mumbai, Thane, Nagpur, Pune)
Salary floor   8 LPA (annual INR)
Max age        45 days
Roles          [x] SWE  [x] DevOps  [x] Linux admin
Daily target   3 applications/day
LLM            [x] enabled   model: qwen2.5vl:7b   (pick from installed Ollama models)
Resume theme   engineeringresumes (PDF styling)
Filters        title exclusions (advanced — opens the TOML in notepad on request)
Save / Discard
```

- Every settings change prompts: `Apply now? -> runs jt refilter + rescoring for changed rules`
- **Fetch** shows a live spinner per source and a summary table at the end.

## 4. Files that change

| File | Change |
| --- | --- |
| `pyproject.toml` | console script `jt` → typer app; add `questionary`, `tomli-w` deps |
| `jobtuiner/cli.py` | becomes typer app (same commands, same behavior); `jt` with no args → menu |
| `jobtuiner/menu.py` | NEW — menu system (main menu + browse + job menu + tracker) |
| `jobtuiner/settings_ui.py` | NEW — interactive settings editor (reads/writes `config.toml`) |
| `jobtuiner/config.py` | path resolution upgrade (flag → env → project folder → user-home fallback) |
| `fix-path.cmd` | NEW — one-time: adds `%APPDATA%\Python\Python313\Scripts` to the user PATH |
| `README.md` | updated usage |
| tests | menu logic kept thin (wraps CLI functions); existing 44 tests must stay green |

Nothing in `sources/`, `db.py`, `filters.py`, `scoring.py`, `tailor.py`, `render.py` changes
(except none — menu calls the same functions the CLI already calls).

## 5. Execution plan (phases, ~2–3 h total)

- [x] **P1 — installable command.** entrypoint, config path resolution, `pip install -e .`,
      `fix-path.cmd`, verify `jt` works from `C:\` with no cwd dependency.
- [x] **P2 — main menu.** questionary menus wrapping existing CLI functions (fetch/browse/today/tracker).
- [x] **P3 — settings screen.** checkbox toggles + numeric/choice editors + tomli-w save + "apply now" hook.
- [x] **P4 — polish.** numbered fallback without a TTY, Ctrl+C handling, README update,
      full smoke test from a foreign directory.

## 6. Risks / notes

- Windows terminal compatibility: questionary+rich are fine on Windows Terminal, conhost, and VS Code terminal.
- Arrow-key menus break in some non-TTY contexts (piped output) — menus auto-fall back to numbered
  input when not a real terminal.
- `pip install -e .` must not pull heavy transitive upgrades — we pin nothing new beyond the 3 small libs.
- LinkedIn note: there is no LinkedIn source and there never will be one (ban-risk policy from
  Phase 0). The settings screen shows it as locked so it's visible, not hidden.

## 7. Open questions (answer before/with build)

1. Menu-first default OK? (i.e. bare `jt` opens the menu; flags still work)
2. Settings edits should live-edit `config.toml` in the project folder — confirm that's where you
   want config to stay (vs `%USERPROFILE%\JobTuiner`).
3. Do you want a desktop/Start-menu shortcut that opens a terminal running `jt` (one double-click launch)?
