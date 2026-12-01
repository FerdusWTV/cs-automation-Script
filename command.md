# ConnectStudio E2E Suite — Commands

> Quick command cheat-sheet. For setup, `.env` reference, troubleshooting, and how the
> suite actually works, see **[README.md](README.md)**.

All commands are for **Windows PowerShell** and assume the repo root is
`C:\Users\User\selenium_project`. The pytest commands must be run from
`PyTestBasics/` (that's where `conftest.py`, which defines `--env`, lives).

---

## 1. Virtual environment

```powershell
# Activate the venv (run from repo root)
.\venv\Scripts\Activate.ps1

# From inside PyTestBasics/ the path is one level up
..\venv\Scripts\Activate.ps1

# Deactivate when done
deactivate

# (First-time setup only) install dependencies into the venv
.\venv\Scripts\python -m pip install -r requirements.txt
```

> If you activate the venv first, you can just call `pytest` / `python` directly.
> If you **don't** activate it, prefix every call with `..\venv\Scripts\` (as shown below)
> so the venv's interpreter and packages are used instead of any global install.

---

## 2. Commands

> **Every run is reported to TestRail automatically.** When a run covers TestRail cases,
> pytest ends by creating a TestRail run (one per suite) and writing an HTML + Markdown
> report to `testrail_reports/`; the console prints both. Name the run with
> `--testrail-name "..."`; use `--no-testrail` only for local debugging. The
> `testrail_upload.py` lines below are only needed to publish an old results file by hand.
> Details: [TESTRAIL_REPORTING.md](TESTRAIL_REPORTING.md).

```powershell
# Move into the test folder first (required for --env to be recognized)
cd PyTestBasics
```

```powershell
# Run the full suite against PROD
..\venv\Scripts\pytest -v --env=prod --html=report.html --self-contained-html
```

```powershell
# Run the full suite against DEV (default env)
..\venv\Scripts\pytest -v --env=dev --html=report.html --self-contained-html
```

```powershell
# Create only ONE webcast type instead of all five (PROD example)
..\venv\Scripts\pytest -v --env=prod --webcast-type=VxS --html=report.html --self-contained-html
```

```powershell
# Embedded sessions suite. Embedded is ALWAYS Video only, so there is no
# --webcast-type here: the suite creates a single session and never sets a type.
..\venv\Scripts\pytest -v 03_embedded_test.py --env=dev --testrail-out=embedded_results.json --html=embedded_report.html --self-contained-html

# Push that run into TestRail (project 2 / suite 7, Embedded Session)
python testrail_upload.py embedded_results.json --name "Embedded sessions - dev - automated"
```

```powershell
# Portal CRUD suite (create -> read -> clone -> delete, only its own portals)
..\venv\Scripts\pytest -v -s portal_test.py --env=dev --html=report.html --self-contained-html

# Same suite against a locally-running app (yarn dev in wtv.sharestudio2.0)
..\venv\Scripts\pytest -v -s portal_test.py --base-url=http://localhost:3000
```

```powershell
# Multi-language suite (client default language -> portal additional languages ->
# per-language home content -> per-language publish URLs).
..\venv\Scripts\pytest -v -s 04_language_test.py --env=dev --testrail-out=language_results.json --html=language_report.html --self-contained-html

# Include the session-level checks by pointing at an EXISTING session (read-only;
# without it those two cases are skipped, i.e. reported to TestRail as blocked)
$env:LANG_SESSION_URL = "https://<admin>/<portalId>/session/<webcastId>"

# Push that run into TestRail (project 2 / suite 7, Language)
python testrail_upload.py language_results.json --name "Language - dev - automated" --comment "Automated: 04_language_test.py"

# (Re)create the Language test cases in TestRail - --dry-run prints and sends nothing
..\venv\Scripts\python testrail_language_cases.py --dry-run          # suite 7, Admin Panel
..\venv\Scripts\python testrail_portal_language_cases.py --dry-run   # suite 8, Portal Panel
```

```powershell
# Registration in every portal language (portal side, TestRail suite 8 / section 309).
# Guards the bug where /en validated the default language's fields. Needs in .env
# (prod reads the *_PROD names):
#   REG_PORTAL_URL=https://<portal-host>/<portalID>   (no locale segment)
#   REG_LANGUAGES=es,en          (FIRST = portal default language)
#   REG_EMAIL=qa+reg-{id}@yourdomain.com
# !! Each passing run registers one real attendee per language.
..\venv\Scripts\pytest -v 07_registration_language_test.py --env=dev --testrail-out=registration_language_results.json --html=report_registration_language.html --self-contained-html
python testrail_upload.py registration_language_results.json --suite-id 8 --name "Registration languages - dev - automated"

# (Re)create its TestRail cases (C1254-C1265) - --dry-run prints and sends nothing
..\venv\Scripts\python testrail_registration_language_cases.py --dry-run
```

```powershell
# Registration feature suite: portal level + session level (TestRail suite 8,
# sections 128/129/324/325). Defects: REGISTRATION_DEFECTS.md. Uses REG_PORTAL_URL,
# REG_LANGUAGES and REG_EMAIL from above, plus (all optional, missing ones skip their tests):
#   REG_NUMBER_FIELD=<inputName of a required number field>
#   REG_OPTIONAL_NUMBER_FIELD=<inputName of an optional number field>
#   SESSION_REG_URL=https://<portal-host>/<portalID>/session/<sessionId>  (SESSION-mode portal,
#                                         EMAIL_ONLY session that requires registration)
#   SESSION_REG_LANG=en
# !! A passing run registers ~5 real attendees.
..\venv\Scripts\pytest -v 08_registration_test.py --env=dev --testrail-out=registration_results.json --html=report_registration.html --self-contained-html
python testrail_upload.py registration_results.json --suite-id 8 --name "Registration - dev - automated"

# (Re)create its TestRail cases (C1364-C1390) - --dry-run prints and sends nothing
..\venv\Scripts\python testrail_registration_cases.py --dry-run

# Re-check the defect claims against the portal's own yup (needs node + portal node_modules)
node verify_registration_rules.js
```

```powershell
# ADMIN Registration Access suite (TestRail suite 7, C1266-C1363): the Registration tab and
# field builder, Live Registration, the portal/session registration-level switch and the
# session Registration Access tab. DEV ONLY (skips on prod). Builds its own two portals and
# one session, deletes them at the end (REG_KEEP_PORTALS=1 keeps them). Optional: REG_CLIENT.
# Defects: ADMIN_REGISTRATION_DEFECTS.md.
# The TestRail run + report are created automatically at the end (see TESTRAIL_REPORTING.md).
$env:HEADLESS="1"; ..\venv\Scripts\pytest -v 09_admin_registration_test.py --env=dev --testrail-name "Registration Access (admin) - dev - automated" --html=report_admin_registration.html --self-contained-html

# (Re)sync its TestRail cases (run from the repo root)
.\venv\Scripts\python cs-testcase\sync_admin_updates.py --cases registration_admin_cases --dry-run
```

```powershell
# Run just the cleanup test by name
..\venv\Scripts\pytest -v --env=prod -k "cleanup"
```

```powershell
# Stop at the first failure, and show live print/debug output
..\venv\Scripts\pytest -v --env=prod -x -s
```

```powershell
# Standalone cleanup (delete leftover "Automated Webcast *" data, no test run)
..\venv\Scripts\python cleanup_webcasts.py
```

---

## 3. Definitions

### Command parts
| Part | Definition |
|------|------------|
| `.\venv\Scripts\Activate.ps1` | Activates the project virtualenv in the current PowerShell session, so `python`/`pytest` resolve to the venv's copies. |
| `..\venv\Scripts\pytest` | Runs `pytest` from the venv (one level up in `venv\`) without needing to activate it first — guarantees the correct interpreter and installed deps. |
| `-v` | **Verbose** — prints each test name with its PASS/FAIL, instead of just dots. |
| `--env=prod` \| `--env=dev` | **Custom option** (defined in `conftest.py`). Selects which credentials/URLs load from `.env`: `*_PROD` keys for prod, plain keys for dev. Default is `dev`. |
| `--webcast-type=<TYPE>` | **Custom option**, `session_test.py` only. Restricts the run to a single webcast type instead of all five. It does **nothing** for `03_embedded_test.py`, where a session is always `Video only`. |
| `--embed-client=<NAME>` | **Custom option**, `03_embedded_test.py` only. The embedded client to use (default `Automated Embedded`); reused when it exists, created otherwise. |
| `--embed-org=<NAME>` | **Custom option**, `03_embedded_test.py` only. Organization to work in. Defaults to the first on the list. |
| `--embed-portal-id=<ID>` | **Custom option**, `03_embedded_test.py` only. Portal whose sessions get embedded, used when the created client has none of its own. |
| `--testrail-out=<PATH>` | **Custom option**. Writes this run's results for every test carrying a `@pytest.mark.testrail` marker, ready for `testrail_upload.py`. |
| `--base-url=<URL>` | **Custom option**. Overrides the admin URL for the run (e.g. a locally-running `next dev` at `http://localhost:3000`). Falls back to the `--env` URL when omitted. |
| `HEADLESS=1` (env var) | Runs `portal_test.py` headless. Default is a visible browser. |
| `PORTAL_CLIENT` / `PORTAL_ORG` / `PORTAL_LOGO_PATH` (env vars) | Optional `portal_test.py` inputs: which client/org to create the portal under (`PORTAL_ORG` on dev, `PORTAL_ORG_PROD` on prod; the org is found with the Organizations search bar), and the header-menu logo image (must be < 200 KB; falls back to `HEADSHOT_PATH`). |
| `--html=report.html` | Writes a **pytest-html** report to `report.html` in the current folder. |
| `--self-contained-html` | Inlines all CSS/JS/images into that one HTML file so it can be shared/opened anywhere. |
| `-k "expr"` | Runs only tests whose name matches the expression (e.g. `-k "cleanup"`). |
| `-s` | Disables output capture — shows `print()`/debug output live in the console. |
| `-x` | Stops at the **first** failure instead of running the whole suite. |
| `--maxfail=N` | Stops after N failures. |
| `deactivate` | Exits the activated venv. |

### `--webcast-type` values

Applies to `session_test.py` only. An **embedded** session is always `Video only` — the app
filters the type list to a single option — so there is no type to choose there and no
embedded equivalent of this table.

| Value | Meaning | Underlying webcast type |
|-------|---------|-------------------------|
| `VxS` | Video & slides | `Video & slides (default)` |
| `AxS` | Audio & slides | `Audio & slides` |
| `V`   | Video only     | `Video only` |
| `A`   | Audio only     | `Audio only` |
| `AxE` | Audio-only edge-case webcast | `Audio only` |

### Prerequisites
- **`.env`** in `PyTestBasics/` with prod keys: `URL_PROD`, `EMAIL_PROD`, `PASSWORD_PROD`,
  `TARGET_PORTAL`, and asset paths `SLIDE_PATH`, `VIDEO_PATH`, `HEADSHOT_PATH`, `AUDIO_PATH`.
  (`HEADSHOT_PATHS` — comma-separated — uploads several headshots for the Audio / Audio & slides types.)
  (Org overrides `*_ORG_PROD` fall back to the plain prod values if unset.)
- **Virtualenv** at `..\venv\` with `selenium`, `pytest`, `pytest-html`, `python-dotenv`.
- **Chrome + matching chromedriver** (Selenium Manager resolves the driver automatically
  unless `DRIVER` is set). The webcast suite runs in a **visible** browser by default —
  only `test_00_cleanup` and `cleanup_webcasts.py` are headless.

### What a run does
- **`test_00_cleanup` runs first** — deletes leftover `Automated Webcast *` entries on the
  target env (its own short-lived headless browser) so the run starts clean.
- Then logs in, opens the target portal, and creates the webcast(s).
- Results are written to **`report.html`** (self-contained, shareable).

> ⚠️ `--env=prod` hits **real production** (`connectstudio-admin.world-television.com`)
> with real logins and creates real webcasts. Only run it when you intend to exercise prod.
