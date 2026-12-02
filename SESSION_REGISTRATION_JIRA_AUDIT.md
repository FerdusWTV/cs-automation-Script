# Session-Level Registration — Jira and TestRail Audit

| | |
|---|---|
| **Epic** | [CONST-2308](https://mediafrontier.atlassian.net/browse/CONST-2308) Session Level Registration (status: QA Testing) |
| **Jira site** | mediafrontier.atlassian.net, project CONST |
| **TestRail** | Project 2. Suite 7 Admin Panel (section 323), suite 8 Portal Panel (section 325) |
| **Audit date** | 2 Dec 2026 |
| **Related docs** | [`SESSION_REGISTRATION_TESTING.md`](SESSION_REGISTRATION_TESTING.md) (QA documentation), [`SESSION_REGISTRATION_DEFECTS.md`](SESSION_REGISTRATION_DEFECTS.md) (bug report) |

---

## 1. What was done

1. Read every ticket in CONST-2308: 42 tickets after the changes below.
   - 19 development tasks: 10 backend, 9 frontend.
   - 23 QA bugs, one of them cancelled.
2. Checked for duplicates inside the epic and against the rest of CONST. **No duplicates were found.** Related tickets are listed in §4.
3. Gave every ticket title a `BE'` or `FE'` prefix, using the convention the development tasks already had.
   - The 10 backend tasks (CONST-2309 – 2318) already started with `BE'`.
   - The 9 frontend tasks (CONST-2319 – 2327) already started with `FE'`.
   - All 23 QA bugs are in admin or portal client code. They were renamed from `Admin | …` / `Portal | …` to `FE' Admin | …` / `FE' Portal | …`.
4. Added the session-registration bugs that were not yet in the epic:
   - **CONST-2366 (new):** only the default language's session fields are loaded. This was A12 in `ADMIN_REGISTRATION_DEFECTS.md` and had no ticket. It was re-checked on admin `develop` @ `4289f161` before filing.
   - **CONST-2332 (moved):** PASSWORD_ONLY password not validated in the register form. It was under the QA Portal Bugs epic (CONST-2335).
5. Filled the TestRail gaps: added 19 cases (C1394 – C1412) and posted runs **R32** and **R33**. Reports were generated in `testrail_reports/run32_*` and `run33_*`.

---

## 2. Tickets in CONST-2308

### Backend tasks (`BE'`), all Ready for Testing

| Key | Title |
|---|---|
| [CONST-2309](https://mediafrontier.atlassian.net/browse/CONST-2309) | BE' [Branding-api] Add registrationLevel (PORTAL / SESSION) configuration and validation to Branding |
| [CONST-2310](https://mediafrontier.atlassian.net/browse/CONST-2310) | BE' [Session-management] Store and expose session-level access rules |
| [CONST-2311](https://mediafrontier.atlassian.net/browse/CONST-2311) | BE' [Session-management] Retire legacy session registration flow and JWT generation |
| [CONST-2312](https://mediafrontier.atlassian.net/browse/CONST-2312) | BE' [Attendees-api] Create session-scoped user/access tables and repository store abstractions |
| [CONST-2313](https://mediafrontier.atlassian.net/browse/CONST-2313) | BE' [Attendees-api] Implement AccessRuleResolver and migrate auth/registration flows to session mode |
| [CONST-2314](https://mediafrontier.atlassian.net/browse/CONST-2314) | BE' [Attendees-api] Add scopeSessionId claim to JWTs and scope-aware refresh token resolution |
| [CONST-2315](https://mediafrontier.atlassian.net/browse/CONST-2315) | BE' [Session-management] Enforce scopeSessionId authorization on attendee session endpoints |
| [CONST-2316](https://mediafrontier.atlassian.net/browse/CONST-2316) | BE' [Attendees-api] Include sessionId in stat events for session-scoped users |
| [CONST-2317](https://mediafrontier.atlassian.net/browse/CONST-2317) | BE' [Realtime-stat] Enforce session scope on heartbeats, track email/prefixed user IDs, and remove unused endpoint |
| [CONST-2318](https://mediafrontier.atlassian.net/browse/CONST-2318) | BE' [Realtime-report-api] Support session-mode filtering, cross-session deduplication, and CSV export column |

### Frontend tasks (`FE'`), all Ready for Testing

| Key | Title |
|---|---|
| [CONST-2319](https://mediafrontier.atlassian.net/browse/CONST-2319) | FE' Admin \| Registration Access \| Add Registration Level (Portal / Session) setting |
| [CONST-2320](https://mediafrontier.atlassian.net/browse/CONST-2320) | FE' Admin \| Registration \| Extract reusable access-rules components (no behaviour change) |
| [CONST-2321](https://mediafrontier.atlassian.net/browse/CONST-2321) | FE' Admin \| Session \| Add "Registration & Access" tab for session-level access rules |
| [CONST-2322](https://mediafrontier.atlassian.net/browse/CONST-2322) | FE' Admin \| Live Registration & Invite Attendees \| Session-scoped attendee lists and approvals in SESSION mode |
| [CONST-2323](https://mediafrontier.atlassian.net/browse/CONST-2323) | FE' Admin \| Access Management \| Session-scoped domain / IP restrictions and special access tokens |
| [CONST-2324](https://mediafrontier.atlassian.net/browse/CONST-2324) | FE' Admin \| Metrics \| Session-mode registration reporting and export |
| [CONST-2325](https://mediafrontier.atlassian.net/browse/CONST-2325) | FE' Portal \| Session \| Session-level registration and login gate (SESSION mode) |
| [CONST-2326](https://mediafrontier.atlassian.net/browse/CONST-2326) | FE' Portal \| Session \| Store session-scoped tokens and handle 403 on cross-session access |
| [CONST-2327](https://mediafrontier.atlassian.net/browse/CONST-2327) | FE' Portal \| Session \| Remove legacy session register-user calls |

### QA bugs: all `FE'` (renamed 2 Dec 2026)

| Key | QA ID | Title (after the prefix) | Status | Evidence | Feature task |
|---|---|---|---|---|---|
| [CONST-2345](https://mediafrontier.atlassian.net/browse/CONST-2345) | SA1 | Admin \| Session Registration \| Open session shown as protected after a level round-trip | Todo | Browser | 2319, 2321 |
| [CONST-2346](https://mediafrontier.atlassian.net/browse/CONST-2346) | SA2 | Admin \| Session Registration \| Failed field load + Save overwrites custom fields | Todo | Browser | 2321 |
| [CONST-2347](https://mediafrontier.atlassian.net/browse/CONST-2347) | SA5 | Admin \| Session Registration \| Password-only session saved without a password | Todo | Browser | 2321 |
| [CONST-2348](https://mediafrontier.atlassian.net/browse/CONST-2348) | SA3 | Admin \| Registration Level \| Level switch leaves stale settings in the UI | Todo | Source | 2319 |
| [CONST-2349](https://mediafrontier.atlassian.net/browse/CONST-2349) | SA4 | Admin \| Registration Access \| Portal saves don't reload branding | Todo | Browser | 2319 |
| [CONST-2350](https://mediafrontier.atlassian.net/browse/CONST-2350) | SA10 | Admin \| Invite User \| `toLower` is not a function | **Cancelled** (false positive) | Disproved | 2322 |
| [CONST-2351](https://mediafrontier.atlassian.net/browse/CONST-2351) | SA6 | Admin \| Session Registration \| All options off deletes the rules | Todo | Browser | 2321 |
| [CONST-2352](https://mediafrontier.atlassian.net/browse/CONST-2352) | SA7 | Admin \| Session Registration \| Unsaved-changes warning wrong both ways | Todo | Source | 2321 |
| [CONST-2353](https://mediafrontier.atlassian.net/browse/CONST-2353) | SA8 | Admin \| Session Registration \| Misleading load/save errors | Todo | Source | 2321 |
| [CONST-2354](https://mediafrontier.atlassian.net/browse/CONST-2354) | SA9 | Admin \| Session \| Iberdrola exclusion never applies | Todo | Source | 2321 |
| [CONST-2355](https://mediafrontier.atlassian.net/browse/CONST-2355) | SA11 | Admin \| Session Registration \| Contract items missing | Todo | Source | 2322, 2324 |
| [CONST-2366](https://mediafrontier.atlassian.net/browse/CONST-2366) | SA12 | Admin \| Session Registration \| Only the default language's fields load | Todo (**new**) | Source | 2321 |
| [CONST-2356](https://mediafrontier.atlassian.net/browse/CONST-2356) | SP1 | Portal \| Session Registration \| Custom page removes session access | Todo | Browser | 2326 |
| [CONST-2357](https://mediafrontier.atlassian.net/browse/CONST-2357) | SP2 | Portal \| Session Registration \| Register page render loop | Todo | Browser | 2325 |
| [CONST-2358](https://mediafrontier.atlassian.net/browse/CONST-2358) | SP3 | Portal \| Session Registration \| Register-vs-login relies on a non-contract field | Todo | Not triggered on dev | 2325 (+ BE contract) |
| [CONST-2359](https://mediafrontier.atlassian.net/browse/CONST-2359) | SP4 | Portal \| Session Registration \| Possible 403 redirect loop | Todo | Possible | 2326 |
| [CONST-2360](https://mediafrontier.atlassian.net/browse/CONST-2360) | SP5 | Portal \| Session Registration \| 403 redirect drops the language | Todo | Source | 2326 |
| [CONST-2361](https://mediafrontier.atlassian.net/browse/CONST-2361) | SP6 | Portal \| Session Registration \| Texts untranslated in 11 locales | Todo | Script | 2325 |
| [CONST-2362](https://mediafrontier.atlassian.net/browse/CONST-2362) | SP7 | Portal \| Session Registration \| No success message on forgot/reset password | Todo | Source | 2325 |
| [CONST-2363](https://mediafrontier.atlassian.net/browse/CONST-2363) | SP8 | Portal \| Session Registration \| `missingFields` not highlighted; 409 only a toast | Todo | Source | 2325 |
| [CONST-2364](https://mediafrontier.atlassian.net/browse/CONST-2364) | SP9 | Portal \| Session Registration \| Failed refresh wipes the visitor id | Todo | Source | 2326 |
| [CONST-2365](https://mediafrontier.atlassian.net/browse/CONST-2365) | SP10 | Portal \| Session Registration \| Access-page guard skips IP/custom-event checks | Todo | Possible | 2325 |
| [CONST-2332](https://mediafrontier.atlassian.net/browse/CONST-2332) | R6 | Portal \| Session Registration \| PASSWORD_ONLY password not validated in the form | Todo (**moved in**) | Source | 2325 |

All 23 bugs are FE. CONST-2358 needs a backend decision: either add `registrationRequired` and `invited` to the contract, or have the portal derive them. The fix itself is on the portal side, so it stays `FE'`. No backend bug was found: every backend call checked in the browser behaved as the contract says. For example, a PUT with `sessionLevelRegistration:false` keeps the rules (CONST-2351).

---

## 3. Duplicate check

Two searches were run:
- every child of CONST-2308;
- CONST tickets outside the epic that mention session registration, `registrationLevel` or `sessionLevelRegistration`, or that are bugs created since 20 Nov 2026.

**Result: no duplicates.** No two tickets share the same root cause and fix. Nothing was closed or merged.

| Checked against | Outcome |
|---|---|
| QA bugs vs. each other | Distinct causes and code locations (see §4 for related pairs) |
| QA bugs vs. the 19 dev tasks | Bugs are defects in delivered tasks, not repeats of them. CONST-2355's report part may be covered by CONST-2324; the ticket asks the developer to confirm |
| CONST-2332 (outside the epic) | Not a duplicate of CONST-2347. 2332 is the portal register form; 2347 is the admin save. Moved into the epic |
| CONST-2341 (portal-level multi-language clear, epic CONST-2335) | Different screen and code path from CONST-2366 (session-level fields). Stays where it is |
| CONST-2329 – 2331, 2333, 2337 – 2342 | Portal-level registration bugs; not session-level. Stay where they are |
| CONST-1990 "Legacy Session fails registration" (2025) | Legacy flow that CONST-2311/2327 retire; not a duplicate. Re-check it once those tasks are done |
| CONST-2245, 2037, 2039, 2047, 1667 (Done) | Earlier access-control work; no overlap with open bugs |

---

## 4. Related tickets (not duplicates; good to fix together)

| Group | Tickets | Why they are separate |
|---|---|---|
| Stale registration level in the admin | CONST-2345, 2348, 2349 | 2345: the session flag is never read. 2348: the level switch doesn't re-hydrate branding. 2349: portal saves don't refetch branding. One "refetch branding + read the flag" change may close all three |
| Session field loss | CONST-2346, 2366 | 2346: a failed load followed by Save. 2366: other languages are never loaded |
| Password without a password | CONST-2347, 2332 | Admin save (2347) vs. portal form validation (2332) |
| 403 redirect in `custom/apis/index.js` | CONST-2359, 2360 | Loop guard (2359) vs. missing locale (2360); same lines 201-215 |
| Portal guards | CONST-2356, 2365 | Wrong cookie key (2356) vs. missing IP check (2365) |

---

## 5. TestRail coverage

**Cases.** Before 2 Dec there were 34 cases for the feature: C1350 – C1363 (S7) and C1374 – C1393 (S8). Several defects were only mapped to a nearby case, and four delivered tasks had no case. Nineteen cases were added with `testrail_session_registration_cases.py`:

| Case | Suite | Title | Jira |
|---|---|---|---|
| C1394 | S7 | Session tab shows it as open after a Session-Portal-Session round-trip | CONST-2345 |
| C1395 | S7 | Saving blocked when the session's fields failed to load | CONST-2346 |
| C1396 | S7 | Password-type session cannot be saved without a password | CONST-2347 |
| C1397 | S7 | Switching the level refreshes the other portal settings | CONST-2348 |
| C1398 | S7 | Portal access-rule save updates the level shown on the session tab | CONST-2349 |
| C1399 | S7 | Turning every session option off keeps the stored rules | CONST-2351 |
| C1400 | S7 | Session load and save errors show a correct message | CONST-2353 |
| C1401 | S7 | Session registered-users list and removing a user | CONST-2355 |
| C1402 | S7 | Registered-users report filters and exports by session | CONST-2324, 2355 |
| C1403 | S7 | Session-scoped domain/IP restrictions and special access tokens | CONST-2323 |
| C1404 | S7 | Live Registration approvals for a session in SESSION mode | CONST-2322 |
| C1405 | S8 | Opening a custom page keeps the session access | CONST-2356 |
| C1406 | S8 | Session register page renders once while its fields load | CONST-2357 |
| C1407 | S8 | A session grant does not open another gated session | CONST-2326 |
| C1408 | S8 | Logging in to a session with the session password | CONST-2325 |
| C1409 | S8 | Session forgot/reset password show a success message | CONST-2362 |
| C1410 | S8 | Failed token refresh on a session access page keeps the visitor id | CONST-2364 |
| C1411 | S8 | Session access pages blocked for a non-allowlisted IP | CONST-2365 |
| C1412 | S8 | A 403 not reflected in the sessions list does not loop | CONST-2359 |

`10_session_registration_test.py` now reports to C1394 – C1396, C1398, C1399, C1405 and C1406 as well as to the original cases.

**Runs.**

| Run | Suite | What | Result |
|---|---|---|---|
| [R27](https://ferdus.testrail.io/index.php?/runs/view/27) | S7 | Code review, admin | 3 passed, 7 failed |
| [R28](https://ferdus.testrail.io/index.php?/runs/view/28) | S8 | Code review, portal | 1 passed, 5 failed, 2 retest |
| [R29](https://ferdus.testrail.io/index.php?/runs/view/29) | S8 | Browser, `08_` session tests | 7 passed, 1 blocked |
| [R30](https://ferdus.testrail.io/index.php?/runs/view/30) | S7 | Browser, `10_` admin | 1 passed, 4 failed |
| [R31](https://ferdus.testrail.io/index.php?/runs/view/31) | S8 | Browser, `10_` attendee | 3 passed, 2 failed |
| [R32](https://ferdus.testrail.io/index.php?/runs/view/32) | S7 | New cases: R30 browser evidence + code review | 8 failed, 1 retest, 2 untested |
| [R33](https://ferdus.testrail.io/index.php?/runs/view/33) | S8 | New cases: R31 browser evidence + code review | 4 failed, 3 retest, 1 untested |
| [R34](https://ferdus.testrail.io/index.php?/runs/view/34) | S7 | Browser, full `10_` incl. new automated tests | 1 passed, 12 failed, 3 blocked |
| [R35](https://ferdus.testrail.io/index.php?/runs/view/35) | S8 | Browser, full `10_` incl. new automated tests | 7 passed, 6 failed, 1 blocked |

Each failed or retest result says why and carries its Jira key. A result taken from code review says "Code review, not executed in a browser".

**Latest status per case** (P passed, F failed, B blocked, RT retest, U untested, – not in any run):

| Case | Status | Case | Status | Case | Status | Case | Status |
|---|---|---|---|---|---|---|---|
| C1350 | F (R27) | C1363 | P (R27) | C1385 | F (R31) | C1401 | F (R32) |
| C1351 | – | C1374 | P (R31) | C1386 | P (R29) | C1402 | RT (R32) |
| C1352 | – | C1375 | F (R31) | C1387 | P (R31) | C1403 | U (R32) |
| C1353 | F (R30) | C1376 | – | C1388 | P (R29) | C1404 | U (R32) |
| C1354 | – | C1377 | P (R29) | C1389 | – | C1405 | F (R33) |
| C1355 | P (R30) | C1378 | B (R29) | C1390 | – | C1406 | F (R33) |
| C1356 | F (R30) | C1379 | P (R31) | C1391 | – | C1407 | RT (R33) |
| C1357 | F (R30) | C1380 | – | C1392 | – | C1408 | U (R33) |
| C1358 | F (R30) | C1381 | F (R28) | C1393 | F (R28) | C1409 | F (R33) |
| C1359 | F (R27) | C1382 | P (R29) | C1394 | F (R32) | C1410 | F (R33) |
| C1360 | F (R27) | C1383 | F (R28) | C1395 | F (R32) | C1411 | RT (R33) |
| C1361 | P (R27) | C1384 | RT (R28) | C1396 – C1400 | F (R32) | C1412 | RT (R33) |
| C1362 | P (R27) | | | | | | |

**Still not executed:**
- **Never in any run:** C1351, C1352, C1354 (admin); C1376, C1380, C1389 – C1392 (portal: languages, themes, domain, zh_TW).
- **Untested in R32/R33:** C1403, C1404, C1408.
- **Retest:** C1384, C1402, C1407, C1411, C1412.

Most of these need setup the dev test portal doesn't have yet: a second language, the Material/Modern themes, an IP allowlist, Live Registration approval, an EMAIL_AND_PASSWORD session, and a two-tab run.

---

### Update after automation (2 Dec 2026, R34/R35)

New tests in `10_session_registration_test.py` now cover the gap cases. Their latest status replaces the table above:

| Case | Latest | Note |
|---|---|---|
| C1380 | P (R35) | EMAIL_AND_PASSWORD registers without a password |
| C1397 | F (R34) | CONST-2348 **now browser-verified** |
| C1400 | F (R34) | CONST-2353 **now browser-verified** |
| C1401 | F (R34) | CONST-2355 (users part) **now browser-verified** |
| C1402 – C1404 | B (R34) | Blocked: setup needed |
| C1407 | P (R35) | Grant scoped to its session; API 403 on another session |
| C1408 | P (R35) | Session-password login (PASSWORD_ONLY_WITHOUT_REGISTRATION) |
| C1409 | F (R35) | CONST-2362 **now browser-verified** |
| C1410 | F (R35) | CONST-2364 **now browser-verified** |
| C1411 | B (R35) | Blocked: needs an IP-restricted portal |
| C1412 | P (R35) | No redirect loop with two tabs |

The labels on CONST-2348, 2353, 2355, 2362 and 2364 were changed to `browser-verified`, with evidence comments. That makes **12 browser-verified bugs** in the epic.

## 6. Next steps

1. Developers: fix the 7 browser-verified bugs first (CONST-2345, 2346, 2347, 2349, 2351, 2356, 2357), then rerun `10_session_registration_test.py`. Each fix turns its test green and posts to the cases above.
2. QA: extend the dev portal (second language, IP allowlist, Live Registration, EMAIL_AND_PASSWORD session) and run the cases still marked untested or retest.
3. Backend: answer CONST-2358, i.e. whether `registrationRequired` and `invited` belong in the contract.
4. Admin: confirm whether CONST-2324 delivers the session filter/column asked for in CONST-2355.
