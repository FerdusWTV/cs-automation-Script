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
  - General QA bugs go under CONST-2060 (admin) or CONST-2335 (portal). All Speakers bugs (admin and portal) have their own epic, CONST-2413. All Agenda bugs (admin and portal) go under CONST-2414.
- **Prod:** only on the allowlisted orgs. Feature tests that switch portal-wide settings are **dev only**: use a skip guard on `--env=prod`.
- **Code review comes before the browser.** Read the source and the spec first; the browser confirms the findings.
- **Every test run ends with a TestRail run and report.** This includes manual and code-review "runs".
  - Each failed, blocked or retest result states **why** and carries the **Jira key**.
  - A result from code review says: **"Code review, not executed in a browser"**.
- **No secrets in docs, memory or Jira.** Session passwords stay only as constants in test code.
- **Shared files with parallel sessions:** another session may be working on the same feature in the other app. Before writing a memory file or creating an epic, check whether it already exists (and was changed in the last few minutes). Never overwrite a memory file with `cat >` or Write without reading it first; edit only your own section.
- Use `@example.com` emails for registrations, e.g. `qa-<feature>-{id}@example.com`.
- Don't commit unless the user asks.

## Step 0: share the plan before starting

Before any review, send the user a short plan and wait for their go-ahead. The plan must cover the **whole** flow, not just the code review:
- **Scope:** repo(s), SHA, components, and whether the portal is included.
- **Prior work:** any earlier `<feature>_*_review_<date>.json`, what it found, and whether it ever got TestRail cases, a run and a report.
- **TestRail cases:** which existing cases you will reuse (from the feature's suite section) and which new cases you expect to add, with suite and section.
- **TestRail run and report:** the run name, the status mapping, the "Code review, not executed in a browser" comment, and that you will give the run URL and counts at the end.
- **Jira:** the duplicate check, then BE'/FE' drafts for approval.
- **Open questions:** e.g. fresh review vs. second pass, admin only vs. admin and portal, whether the earlier findings were already filed.
- **Scope words:** "registration" alone means the normal **portal-level** registration (`08_`, `09_`, `ADMIN_REGISTRATION_*`, `REGISTRATION_*`), not session-level registration (`10_`, CONST-2308). On 8 Dec 2026 the first plan took the session-level work by mistake and the user corrected it. If the request could mean either, ask.

**Why:** on 2026-12-07 the first Speakers plan left out the TestRail cases and the report, and the user had to ask "but what about testrail test cases and the report?".

**Order of work:** code review → user approves findings → Jira (duplicate check, drafts, post) → TestRail cases (dry-run, approve, create) → TestRail run with the Jira keys in `defects` → report. The run comes last because its results need the Jira keys. If the user wants the run sooner, post it and add the keys to the results later.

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
- **A review is not finished when the JSON exists.** If the feature has no cases yet, do Step 3 first, then post the run (`testrail_upload.py <results.json> --name ... --suite-id <7|8>`), then generate the report (`testrail_report.py` → `testrail_reports/run<N>_*.html/.md`). The speaker review of 2 Dec 2026 stopped at the JSON, so it had no cases and no report; don't repeat that.
- Status mapping for code-review results:
  - **Failed:** the defect is confirmed in source. Give the reason and the Jira key in `defects`.
  - **Passed:** the code path is correct.
  - **Retest:** a "Possible" finding.
  - **Blocked:** only a browser can settle it.
  - **Untested:** not looked at.

### Re-reviewing a feature that was already reviewed

1. Find the earlier `<feature>_*_review_<date>.json` and its `meta.ref` SHA.
2. Fetch, and review the latest `origin/develop` with `git show origin/develop:<path>` or a `git worktree`. Never switch the user's WIP branch.
3. Re-check every old finding: **still present**, **fixed (cite the SHA)** or **withdrawn (wrong)**.
4. Look for new findings, especially in areas the first pass skipped (e.g. themes or templates it didn't cover).
5. Write a new dated JSON. Keep the old ids and add new ids after them.
6. Check whether the earlier pass ever produced TestRail cases, a run and a report. If not, close that gap in this round.

## Step 3: TestRail cases

- Write a re-runnable script `testrail_<feature>_cases.py`. Copy `testrail_session_registration_cases.py`:
  - `case(title, pre, steps, expected, type, priority, jira=..., automated=...)`;
  - `--dry-run`;
  - skip titles that already exist; never edit or delete.
- **Match before you create.** Pull every case in the feature's section first and map each finding to an existing case where one already covers it. Record the map in the review JSON as `meta.existing_cases` (finding id → case ids). Create new cases only for findings with no coverage.
- Titles start with "Check …".
- Put the Jira key in the preconditions text, not in `refs`.
- Every defect needs a case that fails exactly on it, and every delivered task needs at least one case.
- Also add **regular behaviour cases** per theme (Default / Modern / Material) where the portal renders the feature differently by theme.
- If the feature has no section, create one under the right suite and note its id below.
- Show the user the `--dry-run` output before creating anything, unless they have already approved creation for this feature.
- Known section ids:
  - S7 Speakers: *Create Portal / Speakers / Functional* and *UI* (ids not recorded yet; note them here when you look them up).
  - S7 Agenda: section 54 (170 Functional / 171 UI). S8 Agenda: 62 (140 Functional / 141 UI).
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
- **Slow dev:** when the dev admin serves `_next/static` chunks slowly (8 Dec 2026: 23–36 s each, about 150 s to the login form), every `driver.get` hits the 120 s client timeout. `PAGE_LOAD=eager` (09_, registration_flow) is not enough then. Time one chunk with `curl -w %{time_total}` before a long run; if it's slow, post the code-review run now and the browser run later.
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
  - After an EMAIL_AND_PASSWORD registration the visitor gets no token and is sent to the session login page, where they wait for the emailed password. This is by design (user, 10 Dec 2026), even though contract §3.5 says otherwise. When a test needs that emailed password, ask the user for it; they will provide it.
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

**Round 5 (10 Dec 2026, R44–R50):** new tests test_43 (C1521, login page bounce with Login Required off, CONST-2454), test_44 (C1522, no "null" image), test_45 (C1359, second-language fields kept; passes), test_46 (C1363, advisory, CONST-2457), test_47 (C1413, Download List "undefined", CONST-2456), test_48 (C1523, Portal round trip keeps rules, CONST-2455). test_35/36 now also check that the visitor lands on the session login page with no token (d173a854). test_13 forces the fetch path and is skipped as Blocked when the fields come inline with the rules. Lesson: a test that "passes" because its precondition wasn't met is not a fix. Check the printed evidence (test_13, test_20) before closing a ticket.

`08_registration_test.py` test_20–25 also cover the session register page (C1375, C1377–C1379, C1382, C1386–C1388).

**Not automated yet (next work):**
- C1351, C1352, C1354 (admin tab visibility and copy; `09_` has checks for 1352 and 1354);
- C1376, C1389 – C1392 (languages, themes, domain rules, zh_TW);
- C1360 / SA7 (unsaved-changes prompt);
- SP5 (locale on the 403 redirect);
- SA12 / CONST-2366 (second-language fields).

They need a second language and the other themes on the dev portal. When a defect is fixed, its ❌ test turns ✅. Then move the Jira ticket on and cite the new run.

## Speakers: what exists (reference)

- **Earlier reviews (code only, 2 Dec 2026, Jira parent CONST-2060):**
  - `speaker_portal_review_2026-12-02.json`: portal at `6f00198c`, SPK-P1–P16. Hand-retraced: P1 and P2. P16's cause is admin-side and the same as SPK-A2 (one ticket).
  - `speaker_admin_review_2026-12-02.json`: admin at `4289f161`, SPK-A1–A20. Existing cases: A4 → C461/C563, A17 → C467/C564, A2 → C468/C803, A1 → C471/C473.
- **Portal: done 7 Dec 2026** (origin/develop still `6f00198c`):
  - `speaker_portal_review_2026-12-07.json`: SPK-P1–P19. P1–P16 still present and re-traced by hand; new P17 (agenda labels untranslated), P18 (a11y), P19 (Material hard-coded hide from CONST-1385). Rejected candidates are listed in its meta.
  - TestRail S8 section 63 Speakers (142 Functional / 143 UI): new C1423–C1451 from `testrail_speaker_portal_cases.py` (18 defect + 11 behaviour); old generic cases C357–C365.
  - Jira: CONST-2367…2385 = SPK-P1…P19 in order, parent epic **CONST-2413** "Speakers – QA Bugs (Dec 2026)" (moved from CONST-2335; kept in the backlog, no sprint), labels `qa-bug`, `speakers`, `needs-browser-verification`. Each has a comment linking run R38.
  - Run **R38** (code review): 9 passed, 19 failed, 5 retest, 5 untested. Report `testrail_reports/run38_*`. Results file `speaker_portal_review_results_2026-12-07.json`.
  - `SPEAKER_PORTAL_DEFECTS.md` rows use **`SPK<n>`**, not `SP<n>`: `SP<n>` is already used by SESSION_REGISTRATION_DEFECTS.md, and the report parser needs `[A-Z]{0,3}\d{1,3}`.
  - Open: C359 describes a feature no theme has (confirm with product); SPK-P3 needs an API check (page size, soft delete); SPK-P19 needs a product decision. Next: a browser pass on a dev portal in each theme, then swap the labels to `browser-verified`.
- **Portal speaker code** (`wtv.sharestudio-portal`):
  - guards: `custom/guards/SpeakersPageGuard.js`, `AgendaSpeakerPageGuard.js`, `AgendaPageGuard.js`, `HomePageGuard.js`;
  - Default theme: `Theme/Default/AgendaSpeaker/*` (cards, `PresenterExpandCard`), `TopBar`, `pages/[portalID]/agenda-speakers.js`;
  - Material theme: `Theme/Material/Speakers/*`, `Agenda/SpeakerModal.js`, `MuiSidebar`;
  - Modern theme: `Theme/Modern/Speakers/*`, `Agenda/SpeakerModal.js`, `ModernHeader`;
  - also `iberdrola-event/template-one|two`, `NewEvent/VideoSlidesContainer.js` (not covered on 2 Dec), `SaveUserAnalyticActions.js`, `Theme/utils/commonFunctions.js`;
  - Jest: `jest/__test__/components/Theme/*/Speakers|AgendaSpeaker`.
- **Admin speaker code** (`wtv.sharestudio2.0`, S7 *Create Portal / Speakers / Functional* and *UI*):
  - `components/OurSpeaker/` (index.js, the Add/Edit modals, the crop modal, `Utils/helper.js` validation);
  - the Agenda speaker picker and the branding `speakerActive` toggle.
  - Ideas for a second pass (bug types the 2 Dec review didn't cover): API error handling, roles and permissions, second-language and RTL content, accessibility, XSS through the bio and URLs, stale-state races, and deleting a speaker that is still assigned to a session.
- **Jira:** all Speakers bugs, admin and portal, go under their own epic **CONST-2413** "Speakers – QA Bugs (Dec 2026)" (user request 2026-12-07; kept in the backlog, no sprint). Two sessions each created an epic at the same moment; the duplicate CONST-2412 was cancelled. Other QA bugs still go under CONST-2060 (admin) or CONST-2335 (portal). **Lesson:** when two sessions work on the same feature, check for an epic created in the last few minutes before creating one. The portal's ordering mix-up (old SPK-P16 part) is filed only as admin SPK-A2 = CONST-2387; the portal SPK-P16 ticket is just the loading flash.
- **Admin: done 7 Dec 2026** (a separate session, develop still `4289f161`):
  - `speaker_admin_review_2026-12-07.json`: SPK-A1–A26. All of A1–A20 re-traced and still present. A9 lowered to Low (timing window only). New: A21 delete with no usage warning (Possible), A22 unsaved drag lost, A23 Edit size error never shown, A24 512px minimum not checked, A25 a11y, A26 page-click race (Possible). Ruled-out candidates are listed in its meta.
  - TestRail S7 section 53 Speakers (168 Functional / 169 UI / 179 Known Defects): new C1452–C1469 from `testrail_speaker_admin_cases.py`. Existing matches: A1 → C471/C473, A2 → C468/C803, A4 → C461/C563, A5 → C464, A13 → C477, A16 → C462, A17 → C467/C564, A19 → C460.
  - Jira: **CONST-(2385+n) = SPK-An**, i.e. CONST-2386…2411, parent epic CONST-2413 (moved from CONST-2060), backlog, labels `qa-bug`, `speakers`, `needs-browser-verification` (plus `multi-language` on A12/A18 and `accessibility` on A25).
  - Run **R39** (code review): 15 passed, 28 failed, 2 retest (C1464, C1469), 1 untested (C475). Report `testrail_reports/run39_*`. Results file `speaker_admin_review_results.json`.
  - `SPEAKER_ADMIN_DEFECTS.md` rows use **`SPA<n>`** (`SA` is taken by session registration). The report parser reads the 2nd cell as the title, so keep the columns `ID | Title | Severity | TestRail`.
  - Next: a browser pass on a dev portal, then swap the labels to `browser-verified`. Each admin ticket has a comment linking run R39 with its case ids and result.

## Agenda: what exists (reference)

- **Epic:** CONST-2414 "Agenda – QA Bugs (Dec 2026)", backlog, no sprint. Admin and portal share it. Older open agenda tickets: CONST-2263 (webcast not linked) and CONST-1338 (sorting). Agenda bugs filed under Speakers: CONST-2395 (speaker picker paging), CONST-2406 (speaker deleted while used).
- **Admin: done 7 Dec 2026** (develop `4289f161`):
  - Code: `components/Agenda/` (index.js page and Save & Next, AgendaContainer tabs, AgendaPoint rows, Add/Edit Agenda and Agenda Point modals, `Utils/helper.js` validation and `validUrl`). Shared: `custom/functions/OpenToNewWindow.js`, `Timezones.js`.
  - `agenda_admin_review_2026-12-07.json`: AGA1–AGA23 (2 High: the visibility toggle re-enables a hidden page; the delete leaves the tab and the add-point target out of sync). AGA19 and AGA23 are Possible. Ruled-out candidates are listed in its meta.
  - Jira **AGA<n> = CONST-(2414+n)**, i.e. CONST-2415…2437. Labels `qa-bug`, `agenda`, `needs-browser-verification` (plus `multi-language` on AGA5/AGA10 and `accessibility` on AGA21). Each ticket has an R40 comment.
  - TestRail S7 section 54: new C1470–C1489 (`testrail_agenda_admin_cases.py`). Existing matches: AGA11 → C497, AGA14 → C499, AGA15 → C494.
  - Run **R40**: 12 passed, 21 failed, 3 retest (C490, C1485, C1489), 2 untested (C495, C498). Report `testrail_reports/run40_*`. Results file `agenda_admin_review_results.json`. Defects `AGENDA_ADMIN_DEFECTS.md` (row ids `AGA<n>`).
  - Next: a browser pass on a dev portal, then swap the labels to `browser-verified`.
- **Portal:** another session is reviewing it (`agenda_portal_review_2026-12-07.json`, AGP-1…10, row ids `AGP<n>`, S8 section 62). It files under CONST-2414 too. See the memory file `agenda-review-status.md`.

## Portal-level registration: what exists (reference)

- **Files:**
  - Admin, S7: `09_admin_registration_test.py` + `admin_registration_flow.py` (Access Level radio helpers `click_level`, `selected_level`, `level_hint`). It builds and deletes its own portals.
  - Attendee form, S8: `08_registration_test.py` + `registration_flow.py`. Use dev approval portal `68dbad0d…` with `REG_PORTAL_URL`, `REG_LANGUAGES=en`, `REG_EMAIL=qa-reg-{id}@example.com`, and `-k "not test_2"`.
  - Defect files: `ADMIN_REGISTRATION_DEFECTS.md` (A1–A20), `REGISTRATION_DEFECTS.md` (R1–R7, rows now carry `[CONST-x]` and case ids), `REGISTRATION_ACCESS_LEVEL_DEFECTS.md` (RL1–RL5, 8 Dec).
- **8 Dec 2026 retest** after admin PR #981 (develop `847c9532`, Access Level radio Whole Portal / Each Session) and portal PR #1109 (`b114fd28`, caret / remount fix):
  - Cases: rewrote C1285 and C1322–C1331, and added S7 C1490–C1498 and S8 C1499–C1500 (`testrail_registration_access_level_cases.py`, which updates existing titles).
  - Runs: **R42** (S8 browser): caret fix verified; R1 (CONST-1889) and R7 (CONST-2333) still fail. **R43** (S7 code review). The S7 browser run is pending: the dev admin was too slow.
  - Jira: CONST-2450 (RL2, login type reset to Email only, under CONST-2060). CONST-2451/2452/2453 (RL3–RL5, Each Session only) were moved by the session owner to CONST-2308. RL1 is CONST-2348.
  - A1–A14 from 1 Dec were never filed in Jira (only A15–A20 = CONST-2337…2342, and A9 now via CONST-2453). Ask the user before filing the rest.
- **Ownership split (8 Dec):**
  - This work owns portal level: `08_`, `09_`, the flow files, S7 C1266–C1349 + C1490–C1498, S8 Registration Functional/UI/Language/Field Validation.
  - The session-registration session owns `10_`, S7 C1350+ (section 323), S8 section 325 and CONST-2308. Its `10_` test_41 also reports to C1491–C1494.
