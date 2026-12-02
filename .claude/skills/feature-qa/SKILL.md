---
name: feature-qa
description: End-to-end QA of a new Connect Studio feature (admin wtv.sharestudio2.0 + attendee portal wtv.sharestudio-portal) in PyTestBasics. Covers code review first, then TestRail cases and runs, then Jira bugs under the feature epic with BE'/FE' titles and a duplicate check, then Selenium automation on a dedicated dev portal, and finally the docs. Use when asked to "test/verify a feature", "flag bugs as a senior QA / code reviewer", "create bug report / Jira tickets", "add TestRail cases", or "automate the tests" for a feature.
---

# Feature QA: from code review to automated regression

This is the process used for **session-level registration** (epic CONST-2308, Dec 2026). Repeat it for any new feature. The worked example lives in:
- `SESSION_REGISTRATION_TESTING.md`: the QA document.
- `SESSION_REGISTRATION_DEFECTS.md`: the bug report.
- `SESSION_REGISTRATION_JIRA_AUDIT.md`: the Jira and TestRail audit.
- `10_session_registration_test.py`: the automation.
- `testrail_session_registration_cases.py`: creates the TestRail cases.

## Fixed rules (never break)

- **TestRail:** project **2** only.
  - Suite **7** = Admin Panel (wtv.sharestudio2.0).
  - Suite **8** = Portal Panel (wtv.sharestudio-portal).
- **Jira:** **mediafrontier.atlassian.net**, project **CONST**. Never tuliptech.
  - Bugs in a feature go under **that feature's epic**.
  - General QA bugs go under CONST-2060 (admin) or CONST-2335 (portal).
- **Prod:** only on the allowlisted orgs. Feature tests that switch portal-wide settings are **dev only**: use a skip guard on `--env=prod`.
- **Code review comes before the browser.** Read the source and the spec first; the browser confirms the findings.
- **Every test run ends with a TestRail run and report.** This includes manual and code-review "runs".
  - Each failed, blocked or retest result states **why** and carries the **Jira key**.
  - A result from code review says: **"Code review, not executed in a browser"**.
- **No secrets in docs, memory or Jira.** Session passwords stay only as constants in test code.
- Use `@example.com` emails for registrations, e.g. `qa-<feature>-{id}@example.com`.
- Don't commit unless the user asks.

## Step 1: understand the feature

1. Find the PRs and commits on `develop` in both repos (`git log --oneline -20`, PR merge commits). Note the commit SHA you review, because every finding cites it.
2. Read the spec or contract doc (e.g. `wtv.sharestudio2.0/docs/<feature>-backend-contract.md`). It defines "expected".
3. Read the Jira epic and **every child ticket**. Use `searchJiraIssuesUsingJql`: `parent = CONST-xxxx ORDER BY key`. The tickets list what was delivered (BE and FE tasks), and every delivered task needs at least one TestRail case.
4. List the existing TestRail cases for the feature. Use `get_cases/2&suite_id=7|8`, or `get_case/<id>` over the expected id range. Note which cases have never run in any run.

## Step 2: code review (senior QA plus code reviewer)

- Review the admin diff and the portal diff separately. They can run in parallel, e.g. one agent each, each given the diff and the contract, not your conclusions.
- For each finding, **re-trace the code path by hand** before reporting. Record:
  - `file:line`, steps to reproduce, expected (with the contract §), actual, cause, suggested fix;
  - severity (Critical/High/Medium/Low) and confidence (Confirmed in source / Possible / Browser-verified).
- Look especially for:
  - stale redux state after a save;
  - errors swallowed by `.catch(() => [])`;
  - DELETE where the contract says PUT with a flag;
  - unawaited requests;
  - wrong cookie keys (portal cookies are `<portalID>__access_token`);
  - missing locale prefixes on redirects;
  - untranslated locale strings (check with a script over `public/locales/*/common.json`);
  - render loops (a new `[]` or `{}` returned every render used as an effect dependency);
  - guards that skip IP or custom-event checks.
- **Check for project polyfills before calling something a bug.** For example, the admin defines `String.prototype.toLower` in `custom/prototypes/StringPrototype.js`. The CONST-2350 false positive came from missing that.
- Save the results as JSON, e.g. `<feature>_admin_review_<date>.json`, and upload them as a TestRail run marked "code review".

## Step 3: TestRail cases

- Write a re-runnable script `testrail_<feature>_cases.py`. Copy `testrail_session_registration_cases.py`:
  - `case(title, pre, steps, expected, type, priority, jira=..., automated=...)`;
  - `--dry-run`;
  - skip titles that already exist; never edit or delete.
- Titles start with "Check …".
- Put the Jira key in the preconditions text, not in `refs`.
- Every defect needs a case that fails exactly on it, and every delivered task needs at least one case.
- Known section ids:
  - S7 session registration "Functional": 323.
  - S8 "Registration" (60) › "Session-Level Registration": 325.

## Step 4: Jira

1. **Duplicate check first.** Search:
   - all children of the epic;
   - CONST text searches on the feature's keywords and field names;
   - bugs created since the feature started.
   Only call something a duplicate when the root cause and the fix are the same. Related bugs (same area, different cause) get a "fix together" note.
2. **Title prefix:** every ticket in a feature epic starts with **`BE'`** or **`FE'`**.
   - Frontend bug: `FE' Admin | <Area> | <sentence>` or `FE' Portal | <Area> | <sentence>`.
   - Backend: `BE' [<Service>] <sentence>`.
   - Admin and portal client code is always `FE'`, even when it needs a backend decision; say that in the ticket.
3. **Body:** Summary / Steps to reproduce / Expected / Actual (from the code) / Cause / Suggested fix / Reference (repo + SHA + PR, TestRail case + run URL, QA defect id).
4. **Labels:**
   - `qa-bug` and `<feature>` on every bug;
   - `needs-browser-verification` while the finding is from code only;
   - `browser-verified` once reproduced in a browser;
   - add `translation` or `multi-language` when relevant.
5. **Parent:** the feature epic. Move older feature bugs that sit in other epics into it.
6. **After a browser run:**
   - add a comment with the evidence (run id, what was seen, numbers);
   - swap the labels;
   - cancel false positives (transition "Cancelled") with a comment explaining why.
7. Put the Jira keys in the TestRail results' `defects` field (`upload(..., defects="CONST-x")`).

## Step 5: automation (Selenium + pytest)

- Create **one numbered suite file per feature**, e.g. `10_session_registration_test.py`. It reuses the admin helpers from `09_admin_registration_test.py` (via `importlib` as `adm`) and the portal form helpers from `registration_flow.py` (`pf`).
- **Use a dedicated dev portal owned by the suite.** Never use a shared portal when the feature changes portal-wide settings.
  - Keep its ids in `<feature>_state.json` (portal, org, client, session ids, API bases) and reuse it between runs.
  - A new portal shows "not open yet" until the homepage `date` and `closingDate` are set: multipart PUT `homepage/api/v1/org/{org}/client/{client}/portal/{pid}` with `data` JSON, dates as YYYY-MM-DD.
- **Use a baseline.** Write a `baseline(driver)` that restores known state through the API, and call it in every test's `finally` and in `test_99`. Use a scratch session (C) for per-test configurations.
- **Use the API for setup.** `vl.api(driver, method, url, json_body=..., form=...)` uses the admin token. Discover API bases from the network log (`vl.requests(driver, fragment, method)`).
- **Soft checks per case:** `@pytest.mark.testrail(<ids>, suite=8)` plus the `tr` fixture.
  - Use `tr.check(case_id, ok, msg)` for each case id the test covers, then `tr.done()`.
  - A plain `assert` fails every case in the marker, so use it for **preconditions** only.
  - `pytest.skip("Blocked: <setup needed>")` is posted as **Blocked** with that reason.
- **Techniques that worked:**
  - Fresh attendee browser per test (`visitor` fixture).
  - Decode the portal JWT (`claims(v)`): `sessionGrants`, `userSessionId`, `mode`.
  - Call the API as the visitor: `visitor_api(v, url)` → status.
  - Block a request: `vl.block_urls(driver, ["*fragment*"])`, which simulates a failed load.
  - Hold a request pending forever: `Fetch.enable` with a `urlPattern`, never answered.
  - Count React re-renders: inject a stub `__REACT_DEVTOOLS_GLOBAL_HOOK__` with `onCommitFiberRoot` → `window.__commits` (`chrome(react_probe=True)`).
  - Read response statuses from the performance log: `responses(v, fragment)`.
  - Two tabs: `switch_to.new_window("tab")`, sharing cookies.
  - Corrupt a cookie: `add_cookie` with the same name and path.
  - Antd inputs: `clear()` bypasses React's onChange. Use Ctrl+A and then type.
- **Debug with `--no-testrail`.** Do the final run without it so conftest posts the run and writes the reports (`testrail_reports/run<N>_*.html/.md`).
- Commands:
  ```
  HEADLESS=1 ./venv/Scripts/python -m pytest -v -s 10_session_registration_test.py --env=dev --no-testrail -k "test_01 or ... "
  ./venv/Scripts/python -m pytest -v -s 10_session_registration_test.py --env=dev          # final, posts to TestRail
  ```
- Setup tests (`test_01`–`test_05`) must be selected in any `-k` run; the `ready` fixture skips scenarios when setup didn't run.

## Step 6: documents (all in `PyTestBasics/`)

| File | Content |
|---|---|
| `<FEATURE>_DEFECTS.md` | Bug report. Header table; summary table whose rows start with the QA id (`SA1`, `SP1`, …), titles prefixed `[CONST-xxxx]`, and a TestRail column. The reporter maps defects to cases from these rows: first cell `[A-Z]{0,3}\d{1,3}`, case ids `C\d+`. Then one section per defect. |
| `<FEATURE>_TESTING.md` | QA doc: summary and release verdict, scope, approach, environment, how to run, test inventory, TestRail runs, defects, corrections, risks, re-test mapping, files. |
| `<FEATURE>_JIRA_AUDIT.md` | Epic tickets split BE/FE, duplicate check, related groups, TestRail cases and latest status per case, still not executed. |
| `README.md` | The run command for the new suite. |

Also update memory: the suite and its portal, the Jira epic and keys, and gotchas.

## Step 7: close the loop

- **Withdraw false positives openly:** cancel the ticket, note it in the docs, and keep a regression test.
- **If the test was wrong, fix the test**, re-post the corrected result, and say so. Example: `08_` expected `/home`, but a portal whose homepage is off forwards to `/session`.
- **Check older suites:** they may assert a buggy behaviour (e.g. `09_` test_62 asserts the DELETE that CONST-2351 reports). Note them, and flip them when the fix lands.
- **Final message to the user:**
  - release verdict;
  - browser-verified bugs with their keys;
  - what passed;
  - corrections;
  - what is still unverified and why;
  - TestRail run links;
  - files changed (uncommitted).

## Session-level registration: what exists (reference)

- **Portal:** dev "Automated Session Reg Portal" `6b0efc2bf59323690e73168b`, ids in `session_reg_state.json`. Sessions:
  - A: registration, EMAIL_ONLY, custom field Company;
  - B: login, PASSWORD_ONLY;
  - C: open, used as scratch.
- **APIs:** `api-dev.world-television.com`:
  - `branding/api/v1/branding/{pid}` and `…/registration-level`;
  - `session_management/api/v1/session/{id}/access-rules` and `/additional-fields-multilanguage`;
  - `atnd/api/v1/session/{id}/password|invitees|users|register|login|forgot-password|reset-password`.
- **Contract facts the tests rely on:**
  - PASSWORD_ONLY login needs a **registered** email plus the session password. An unregistered visitor gets "Bad Credentials" by design. For login without registration, use PASSWORD_ONLY_WITHOUT_REGISTRATION.
  - Forgot and reset password exist only for EMAIL_AND_PASSWORD sessions.
  - Switching the portal to PORTAL turns `sessionLevelRegistration` off on every session but keeps the rules.
- **Bugs:** CONST-2345…2366 plus CONST-2332, all `FE'`. CONST-2350 was cancelled.

### Automation coverage, `10_session_registration_test.py`

Latest full run: 2 Dec 2026, TestRail **R34** (S7) and **R35** (S8).

| Test | Cases | What it checks | Status 2 Dec | Defect |
|---|---|---|---|---|
| test_01–05, 04b | — | Setup: login, reuse/create portal, endpoints, Session level, portal dates, sessions A/B/C | ✅ | — |
| test_10 | C1374 | Lock icons on gated sessions | ✅ | — |
| test_11 | C1375, C1379 | Register for A, A opens, B stays locked | ✅ | — |
| test_12 | C1385, C1405 | Custom page keeps the session grant | ❌ | CONST-2356 |
| test_13 | C1375, C1406 | Register page render loop (React commit counter) | ❌ | CONST-2357 |
| test_14 | C1387 | Portal /registration and /login closed on a Session portal | ✅ | — |
| test_15 | C1407 | Grant scoped to one session (UI and API 403) | ✅ | — |
| test_16 | C1408 | Session-password login (PASSWORD_ONLY_WITHOUT_REGISTRATION) | ✅ | — |
| test_17 | C1380 | EMAIL_AND_PASSWORD with an optional password | ✅ | — |
| test_18 | C1409 | Reset and forgot password success messages | ❌ | CONST-2362 |
| test_19 | C1410 | Failed refresh keeps the visitor id (with a control run) | ❌ | CONST-2364 |
| test_19b | C1412 | No redirect loop with two tabs | ✅ | — |
| test_20 | C1358, C1353, C1394 | Level round-trip: admin vs. what the visitor actually gets | ❌ | CONST-2345 |
| test_21 | C1357, C1399 | All options off keeps the rules (PUT, not DELETE) | ❌ | CONST-2351 |
| test_22 | C1356, C1395 | Failed field load + Save keeps the fields | ❌ | CONST-2346 |
| test_23 | C1356, C1396 | Password-only can't be saved without a password | ❌ | CONST-2347 |
| test_24 | C1353, C1398 | Portal save then session tab shows the right level | ❌ | CONST-2349 |
| test_25 | C1355 | Edit a session invitee (regression for the cancelled CONST-2350) | ✅ | — |
| test_26 | C1397 | Level switch refreshes the other portal settings | ❌ | CONST-2348 |
| test_27 | C1400 | Load-error message and Save state | ❌ | CONST-2353 |
| test_28 | C1401 | Session registered-users list in the admin | ❌ | CONST-2355 |
| test_29 | C1402–C1404 | **Blocked:** needs Metrics, session IP/domain and Live Registration setup | ⏸ | — |
| test_30 | C1411 | **Blocked:** needs an IP-restricted portal | ⏸ | — |
| test_99 | — | Restore the baseline | ✅ | — |

`08_registration_test.py` test_20–25 also cover the session register page (C1375, C1377–C1379, C1382, C1386–C1388).

**Not automated yet (next work):**
- C1351, C1352, C1354 (admin tab visibility and copy; `09_` has checks for 1352 and 1354);
- C1376, C1389 – C1392 (languages, themes, domain rules, zh_TW);
- C1360 / SA7 (unsaved-changes prompt);
- SP5 (locale on the 403 redirect);
- SA12 / CONST-2366 (second-language fields).

They need a second language and the other themes on the dev portal. When a defect is fixed, its ❌ test turns ✅. Then move the Jira ticket on and cite the new run.
