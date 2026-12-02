# Session-Level Registration — QA Test Documentation

| | |
|---|---|
| **Feature** | Session-level registration: a portal registers and logs in visitors **per session** instead of once per portal |
| **Jira** | Feature epic [CONST-2308](https://mediafrontier.atlassian.net/browse/CONST-2308). Bugs CONST-2345 – CONST-2366 and CONST-2332. Every title starts with `BE'` or `FE'`; see [`SESSION_REGISTRATION_JIRA_AUDIT.md`](SESSION_REGISTRATION_JIRA_AUDIT.md) |
| **Code under test** | Admin `wtv.sharestudio2.0` PR #980 (`develop` @ `4289f161`). Portal `wtv.sharestudio-portal` PR #1104 (`develop` @ `6f00198c`) |
| **Spec** | `wtv.sharestudio2.0/docs/session-level-registration-backend-contract.md` |
| **Environment** | dev: `connectstudio-admin-dev`, `connectstudio-portal-dev`, `api-dev.world-television.com` |
| **Test date** | 1 Dec 2026 (Jira/TestRail audit 2 Dec 2026) |
| **Defect report** | [`SESSION_REGISTRATION_DEFECTS.md`](SESSION_REGISTRATION_DEFECTS.md): steps, evidence and fixes for every defect |
| **Status** | **Not ready to release.** 1 critical and 8 high-severity defects are open; 12 defects are reproduced in the browser |

---

## 1. Summary

The feature works end to end for the main path:
- An admin can put a portal at Session level and gate a session.
- A visitor sees the lock on the session card.
- The visitor can register for the session and watch it.
- Other gated sessions stay locked.
- A second registration offers "Log in instead".

Portal-level login, registration and forgot-password showed no regressions in the three themes.

The blocking problems are around **state and access**:

| # | Problem | Impact | Jira |
|---|---|---|---|
| 1 | After a Session→Portal→Session switch, a session the admin shows as protected is **open to anyone** | Security / content exposure | CONST-2345 (Critical) |
| 2 | Opening any custom page **removes the visitor's session access** | Registered attendees get locked out | CONST-2356 |
| 3 | Session register page **re-renders ~3,000 times a second** while its fields load | CPU pinned, flicker; endless if the request hangs | CONST-2357 |
| 4 | A failed field load followed by Save **deletes the session's custom fields** | Data loss | CONST-2346 |
| 5 | A Password-only session saves **without a password** | Nobody can enter | CONST-2347 |
| 6 | Portal and session saves don't refresh the registration level; the portal **flips level silently** | Admin misconfiguration | CONST-2348, CONST-2349 |

Overall results:

| Source | Executed | Passed | Failed | Other |
|---|---:|---:|---:|---|
| Code review (R27 admin, R28 portal) | 18 cases | 4 | 12 | 2 retest |
| Browser, `08_` portal session tests (R29) | 8 cases | 7 | 0 | 1 blocked (no required field) |
| Browser, `10_` new suite (R30 admin, R31 portal) | 10 cases | 4 | 6 | — |
| Portal unit tests (feature suites) | 273 tests | 273 | 0 | — |

---

## 2. Scope

**In scope**
- **Admin › Registration Access:** the registration-level switch (Portal / Session) and its cascade.
- **Admin › Session › Registration Access tab:** rules, fields, session password and the Invitees sub-tab.
- **Portal › Session level:**
  - session cards (lock and call to action);
  - `/session/{id}/register`, `/login`, `/forgot-password` and `/reset-password`;
  - the guards, the token and grant handling, and the 403 handling;
  - the portal `/registration` and `/login` pages being closed.
- **Regression:** portal-level Login, Registration and ForgotPassword in the Default, Material and Modern themes.

**Out of scope / not covered**
- Backend services, except where the UI depends on their behaviour.
- Session-mode reporting and export (CONST-2324). Prod.
- Load testing.
- Email delivery: test addresses are `@example.com`.

---

## 3. Approach

| Layer | What was done | Output |
|---|---|---|
| 1. Code review | Two parallel reviews, one for the admin diff and one for the portal diff, each checked against the backend contract. Each finding was re-traced by hand before reporting | 21 defects. TestRail R27/R28 marked "code review, not executed in a browser" |
| 2. Unit tests | Ran the portal jest suites on Node 24. The admin suites couldn't run: no working Node on this machine | 273/273 feature tests pass |
| 3. Jira | 21 bugs filed under CONST-2308 with steps, cause, fix and TestRail links | CONST-2345 – CONST-2365 |
| 4. Browser automation | A new suite, `10_session_registration_test.py`, gives every code-review defect a concrete test on a dedicated dev portal. The existing `08_` session tests were run for the first time | R29, R30, R31. 7 defects reproduced, 1 disproved |
| 5. Corrections | Withdrew SA10 (false positive); fixed a test bug in `08_` (C1387); added browser evidence to Jira | CONST-2350 cancelled, labels `browser-verified` |

**Measurement techniques used by `10_`:**
- **API setup and assertions.** The admin's own token, read from `/api/auth/get-token`, is used to set rules, fields and passwords. Assertions read the backend state, so they don't rely on the UI alone.
- **Network control through Chrome DevTools Protocol (CDP).** `Network.setBlockedURLs` simulates a failed field load (SA2). `Fetch.enable` holds a request pending forever (SP2).
- **React render counter.** A stub `__REACT_DEVTOOLS_GLOBAL_HOOK__` is injected before page scripts run. It counts commits through `onCommitFiberRoot`, which makes a render loop measurable (SP2).
- **Token inspection.** The `<portalID>__access_token` cookie is compared before and after a navigation. Its JWT payload shows `sessionGrants` (SP1).
- **Isolated visitors.** A fresh Chrome profile per test means no cookies or grants carry over.

---

## 4. Test environment and data

The suite owns **one** dev portal, so the portal-wide level switch never touches a shared portal.

| Item | Value |
|---|---|
| Org / client | Automated Test ORG `689486e0b03abd51eb5b44ec` / client `6894aa5bb03abd51eb5b44ed` |
| Portal | **Automated Session Reg Portal** `6b0efc2bf59323690e73168b`. Registration level **SESSION**. Open 2026-11-24 → 2027-12-01 |
| Attendee URL | https://connectstudio-portal-dev.world-television.com/6b0efc2bf59323690e73168b |
| Session A | `6b0efc88c801796f334e2790` "SR A email-only": Registration on, `EMAIL_ONLY`, custom field **Company** |
| Session B | `6b0efc9fc801796f334e2796` "SR B password-only": Login on, `PASSWORD_ONLY`; the password is set by the suite's baseline (`B_PASSWORD` in `10_`) |
| Session C | `6b0efcb4c801796f334e279c` "SR C open": no access rules. Scenario tests use C as scratch and reset it |
| State file | `session_reg_state.json`: ids and API base URLs, so later runs reuse the portal |
| APIs | branding `…/branding/api/v1/branding`; session-management `…/session_management/api/v1`; attendees `…/atnd/api/v1`; homepage `…/homepage/api/v1` |

**Baseline.** Every scenario restores A, B and C to the state above in a `finally` block, and `test_99` restores it again at the end.

**Test data left behind:**
- `qa-sessreg-*@example.com` registrations on session A, about 4 per run.
- The portal and its 3 sessions. They are kept on purpose for reruns. Delete `session_reg_state.json` to have the suite create a fresh portal.

---

## 5. How to run

From `PyTestBasics/`, with the venv and `.env` (`URL_ORG`, `EMAIL_ORG`, `PASSWORD_ORG`, `HEADSHOT_PATH` or `PORTAL_LOGO_PATH`):

```bat
:: New end-to-end suite (admin + attendee). Reuses or creates the dev portal; publishes to TestRail S7 + S8
..\venv\Scripts\pytest -v -s 10_session_registration_test.py --env=dev

:: Existing portal session-level tests, pointed at session A
set SESSION_REG_URL=https://connectstudio-portal-dev.world-television.com/6b0efc2bf59323690e73168b/session/6b0efc88c801796f334e2790
set REG_EMAIL=qa-sessreg-{id}@example.com
..\venv\Scripts\pytest -v 08_registration_test.py --env=dev -k "test_2"
```

**Notes**
- **Dev only.** Both suites skip on `--env=prod`.
- `--no-testrail` is only for debugging. Every real run publishes a TestRail run per suite (`TESTRAIL_REPORTING.md`).
- **Optional environment variables:**
  - `SESSION_PORTAL_HOST`: attendee host (default `https://connectstudio-portal-dev.world-television.com`).
  - `SESSION_REG_EMAIL`: e-mail template for registrations.
  - `HEADLESS=1`.
- **Run time:** about 10 minutes for `10_` once the portal exists; the first run adds about 4 minutes to create the portal and sessions.
- **Intermittent failures:** a `net::ERR_CONNECTION_TIMED_OUT` or `JWT_MALFORMED` on every test after one failure means the dev network dropped. Just rerun.

---

## 6. Test inventory — `10_session_registration_test.py`

| Test | TestRail | What it does | Expected (correct behaviour) | Result 1 Dec | Defect |
|---|---|---|---|---|---|
| test_01–05, 04b | — | Log in; reuse or create the portal; capture endpoints; set Session level; open the portal dates; create A/B/C | Setup | ✅ | — |
| test_10_agenda_locks | C1374 (S8) | Anonymous visitor on `/session`; finds which cards carry `.locked-session-icon` | A and B locked, C not | ✅ Pass | — |
| test_11_register_email_only_session | C1375, C1379 (S8) | Register page shows title and Company; register; open A; open B | Success; A plays; B redirects to login | ✅ Pass | — |
| test_12_custom_page_keeps_session_grant | C1385 (S8) | Register for A, then open `/custom-page/<any id>`, then open A | Token unchanged, A still plays | ❌ Fail | SP1 / CONST-2356 |
| test_13_register_page_render_loop | C1375 (S8) | C with no fields; the field request is held pending; count React commits over 5 s | Fewer than 20 commits | ❌ Fail (12,819–15,021) | SP2 / CONST-2357 |
| test_14_portal_pages_closed | C1387 (S8) | `/registration` and `/login` on a Session portal | Visitor leaves those pages | ✅ Pass | — |
| test_20_level_round_trip_flag | C1358, C1353 (S7) | Level PORTAL→SESSION by API; anonymous visitor opens A; admin opens A's tab | Admin must not show ON while A is open | ❌ Fail | SA1 / CONST-2345 |
| test_21_all_off_keeps_rules | C1357 (S7) | API: flag=false keeps rules; UI: registration off then Save | Rules kept (PUT with flag false) | ❌ Fail (DELETE) | SA6 / CONST-2351 |
| test_22_failed_field_load_then_save | C1356 (S7) | Block the field GET, toggle Login, Save, read the fields | Save blocked or fields kept | ❌ Fail (Company lost) | SA2 / CONST-2346 |
| test_23_password_only_without_password | C1356 (S7) | C › Login › Single Password, empty password, Save | Save refused | ❌ Fail (saved) | SA5 / CONST-2347 |
| test_24_portal_save_then_session_tab | C1353 (S7) | No gated sessions; portal Registration on, Save & Next; SPA to C's tab | Tab shows the portal-level notice | ❌ Fail | SA4 / CONST-2349 |
| test_25_edit_session_invitee | C1355 (S7) | Invite-only on C; add an invitee by API; edit in the UI | Saved, no console error | ✅ Pass | SA10 disproved |
| **Added 2 Dec (results R34/R35)** | | | | **Result 2 Dec** | |
| test_15_grant_scoped_to_session | C1407 (S8) | Register for A; open B; call `GET session/A` and `session/B` with the visitor token | B locked; API B=403, A=200 | ✅ Pass | — |
| test_16_session_password_login | C1408 (S8) | C = PASSWORD_ONLY_WITHOUT_REGISTRATION; wrong then right password | Error, then C opens; A stays locked | ✅ Pass | — |
| test_17_email_and_password_optional_password | C1380 (S8) | C = EMAIL_AND_PASSWORD; register with the password left empty | Optional field; registration succeeds | ✅ Pass | — |
| test_18_forgot_reset_password_messages | C1409 (S8) | Register with a password; reset-password, then forgot-password | A success message after each | ❌ Fail (API 200, no message) | SP7 / CONST-2362 |
| test_19_failed_refresh_keeps_visitor_id | C1410 (S8) | Control registration, then the same with corrupt token cookies; compare JWT `userSessionId` | Visitor id kept | ❌ Fail (id changed; control kept it) | SP9 / CONST-2364 |
| test_19b_no_redirect_loop_two_tabs | C1412 (S8) | Tab 1 registers for A; tab 2 registers for C; tab 1 reloads A; URL watched for 25 s | At most one redirect | ✅ Pass (one redirect; grant for A replaced) | — |
| test_26_level_switch_refreshes_settings | C1397 (S7) | PORTAL + Registration on; switch to Session in the UI; then Save & Next without a reload | Registration shown off; level stays SESSION | ❌ Fail (shown ON; back to PORTAL) | SA3 / CONST-2348 |
| test_27_session_load_error_message | C1400 (S7) | Block `access-rules`; open the tab; Save | Save disabled or a load error; no "another session" message | ❌ Fail | SA8 / CONST-2353 |
| test_28_session_users_list | C1401 (S7) | Users of A from the API; look for them in the admin tab | Registered users listed | ❌ Fail (0 of 18) | SA11 / CONST-2355 |
| test_29_admin_setup_needed | C1402–C1404 (S7) | Skipped → Blocked | Needs Metrics, session IP/domain and Live Registration setup | ⏸ Blocked | — |
| test_30_ip_restricted_access_pages | C1411 (S8) | Skipped → Blocked | Needs an IP-restricted portal | ⏸ Blocked | — |
| test_99_restore_baseline | — | Restore A/B/C | — | ✅ | — |

`08_registration_test.py` session tests (R29):

| Test | Case(s) | Result |
|---|---|---|
| test_20 | C1375, C1377 | ✅ Pass |
| test_21 | C1378 | ⏸ Blocked: A has no required custom field |
| test_22 | C1379, C1382 | ✅ Pass |
| test_23 | C1386 | ✅ Pass |
| test_24 | C1387 | ✅ Pass, after the test fix (§9) |
| test_25 | C1388 | ✅ Pass |

---

## 7. TestRail runs (project 2)

| Run | Suite | What | Result |
|---|---|---|---|
| [R27](https://ferdus.testrail.io/index.php?/runs/view/27) | S7 Admin | Code review, admin | 3 passed, 7 failed |
| [R28](https://ferdus.testrail.io/index.php?/runs/view/28) | S8 Portal | Code review, portal | 1 passed, 5 failed, 2 retest |
| [R29](https://ferdus.testrail.io/index.php?/runs/view/29) | S8 Portal | Browser, `08_` session tests | 7 passed, 1 blocked (C1387 corrected to Pass after the test fix) |
| [R30](https://ferdus.testrail.io/index.php?/runs/view/30) | S7 Admin | Browser, `10_` admin scenarios | 1 passed, 4 failed |
| [R31](https://ferdus.testrail.io/index.php?/runs/view/31) | S8 Portal | Browser, `10_` attendee scenarios | 3 passed, 2 failed |
| [R32](https://ferdus.testrail.io/index.php?/runs/view/32) | S7 Admin | New gap cases C1394–C1404: R30 browser evidence + code review | 8 failed, 1 retest, 2 untested |
| [R33](https://ferdus.testrail.io/index.php?/runs/view/33) | S8 Portal | New gap cases C1405–C1412: R31 browser evidence + code review | 4 failed, 3 retest, 1 untested |
| [R34](https://ferdus.testrail.io/index.php?/runs/view/34) | S7 Admin | Browser, full `10_` incl. new tests (2 Dec) | 1 passed, 12 failed, 3 blocked |
| [R35](https://ferdus.testrail.io/index.php?/runs/view/35) | S8 Portal | Browser, full `10_` incl. new tests (2 Dec) | 7 passed, 6 failed, 1 blocked |

Each failed result carries its reason and Jira key. Reports are in `testrail_reports/run27_*` … `run35_*` (HTML and Markdown).

On 2 Dec 2026, 19 cases were added for gaps (`testrail_session_registration_cases.py`): defects that were only mapped to a nearby case, and delivered tickets with no case (CONST-2322/2323/2324/2326). `10_` now reports to C1394–C1401, C1405–C1410 and C1412, plus C1380 and C1407/C1408. Cases still never executed in any run: C1351, C1352, C1354, C1376, C1389–C1392. Blocked for setup: C1402–C1404, C1411. The full matrix is in `SESSION_REGISTRATION_JIRA_AUDIT.md`.

---

## 8. Defects

All are children of CONST-2308. The full write-ups are in `SESSION_REGISTRATION_DEFECTS.md`.

| ID | Jira | Title | Sev. | Status of evidence |
|---|---|---|---|---|
| SA1 | [CONST-2345](https://mediafrontier.atlassian.net/browse/CONST-2345) | Open session shown as protected after a level round-trip | Critical | **Browser-verified** |
| SA2 | [CONST-2346](https://mediafrontier.atlassian.net/browse/CONST-2346) | Failed field load → Save wipes custom fields | High | **Browser-verified** |
| SA5 | [CONST-2347](https://mediafrontier.atlassian.net/browse/CONST-2347) | Password-only session saved without a password | High | **Browser-verified** |
| SA3 | [CONST-2348](https://mediafrontier.atlassian.net/browse/CONST-2348) | Level switch leaves stale portal settings | High | **Browser-verified** (2 Dec) |
| SA4 | [CONST-2349](https://mediafrontier.atlassian.net/browse/CONST-2349) | Portal saves don't reload branding; level flips silently | High | **Browser-verified** |
| SA6 | [CONST-2351](https://mediafrontier.atlassian.net/browse/CONST-2351) | All-off deletes the rules instead of flag=false | Medium | **Browser-verified** |
| SA7 | [CONST-2352](https://mediafrontier.atlassian.net/browse/CONST-2352) | Unsaved-changes warning wrong both ways | Medium | Source |
| SA8 | [CONST-2353](https://mediafrontier.atlassian.net/browse/CONST-2353) | Misleading errors on the session tab | Low | **Browser-verified** (2 Dec) |
| SA9 | [CONST-2354](https://mediafrontier.atlassian.net/browse/CONST-2354) | Iberdrola exclusion never applies | Low | Source |
| SA11 | [CONST-2355](https://mediafrontier.atlassian.net/browse/CONST-2355) | Contract items missing (session users UI, report filter) | Low | **Browser-verified** (users part, 2 Dec) |
| SP1 | [CONST-2356](https://mediafrontier.atlassian.net/browse/CONST-2356) | Custom page removes the session grant | High | **Browser-verified** |
| SP2 | [CONST-2357](https://mediafrontier.atlassian.net/browse/CONST-2357) | Register page render loop | High | **Browser-verified** |
| SP3 | [CONST-2358](https://mediafrontier.atlassian.net/browse/CONST-2358) | Register vs. login relies on a non-contract field | Low | Not triggered on dev |
| SP4 | [CONST-2359](https://mediafrontier.atlassian.net/browse/CONST-2359) | Possible redirect loop on 403 | Medium | Possible |
| SP5 | [CONST-2360](https://mediafrontier.atlassian.net/browse/CONST-2360) | 403 redirect drops the language | Medium | Source |
| SP6 | [CONST-2361](https://mediafrontier.atlassian.net/browse/CONST-2361) | Session-access texts untranslated (11 locales) | Medium | Script-verified |
| SP7 | [CONST-2362](https://mediafrontier.atlassian.net/browse/CONST-2362) | No success message on session forgot/reset password | Low | **Browser-verified** (2 Dec) |
| SP8 | [CONST-2363](https://mediafrontier.atlassian.net/browse/CONST-2363) | `missingFields` not highlighted; 409 only a toast | Low | Source |
| SP9 | [CONST-2364](https://mediafrontier.atlassian.net/browse/CONST-2364) | Failed refresh wipes the visitor id on some session pages | Low | **Browser-verified** (2 Dec) |
| SP10 | [CONST-2365](https://mediafrontier.atlassian.net/browse/CONST-2365) | Session access guard skips the IP and custom-event checks | Low | Possible |
| SA12 | [CONST-2366](https://mediafrontier.atlassian.net/browse/CONST-2366) | Only the default language's session fields load; a save can wipe others | High | Source (was A12, filed 2 Dec) |
| R6 | [CONST-2332](https://mediafrontier.atlassian.net/browse/CONST-2332) | PASSWORD_ONLY password not required in the register form | Medium | Source (moved into the epic 2 Dec) |
| ~~SA10~~ | [CONST-2350](https://mediafrontier.atlassian.net/browse/CONST-2350) | ~~Invitee edit throws `toLower`~~ | — | **Cancelled: disproved in browser** |

A12 had no Jira ticket and is now CONST-2366. CONST-2332 was under the QA Portal Bugs epic (CONST-2335) and is now under CONST-2308.

---

## 9. Corrections made during testing

| What | Why | Action |
|---|---|---|
| SA10 / CONST-2350 withdrawn | The admin polyfills `String.prototype.toLower` (`custom/prototypes/StringPrototype.js`); the browser edit worked | Ticket cancelled with evidence; report updated; `test_25` kept as a regression check |
| `08_` test_24 (C1387) | It expected `/home`, but a portal with its homepage off forwards `/home` to `/session`. That is correct product behaviour (`HomePageGuard` L93-102) | Test now checks that the visitor *left* the registration/login page; R29 C1387 re-posted as Pass |
| `09_` test_62 (C1357) | It **asserts** the DELETE that SA6 reports as a contract violation, which is why C1357 passed in R20 | Leave as is until CONST-2351 is fixed, then flip the assertion to "PUT with `sessionLevelRegistration:false`" |
| SP3 / CONST-2358 | Dev sends the non-contract fields today, so it is not triggered | Jira note; severity lowered to Low in the report |

---

## 10. Risks and open items

1. **Release risk:** SA1 (content exposure) and SP1 (attendees locked out) need fixing before production. SP2 is a performance defect on every session whose fields aren't inline.
2. **Not yet browser-verified:** SA7, SA9, SA12, SP4 (the two-tab case passed), SP5, SP6 (script-verified), SP8, SP10, R6. See the checklist in the defect report.
   - SP5 needs a second language enabled on the test portal.
   - SP10 needs IP restriction.
3. **No dev coverage for:**
   - CLIENT_ADMIN and PORTAL_ADMIN roles (contract §2.4: 403 on the password and invitee endpoints);
   - the OPEN_PORTAL_PASSWORD_ONLY session type on the attendee side (EMAIL_AND_PASSWORD and PASSWORD_ONLY_WITHOUT_REGISTRATION are now covered by test_16–18);
   - Material and Modern themes on a Session portal (the test portal uses the default theme).
4. **Admin unit tests** were not run here, because there is no working Node. Run them on CI.
5. **Test data:** about 20 `qa-sessreg-*@example.com` registrations exist on session A. Clean them up when convenient.

## 11. Re-test after fixes

Rerun `10_session_registration_test.py`. Each fixed defect turns its test green:

| When this is fixed | This test passes |
|---|---|
| SA1 | test_20 |
| SA6 | test_21 (also update `09_` test_62) |
| SA2 | test_22 |
| SA5 | test_23 |
| SA4 | test_24 |
| SP1 | test_12 |
| SP2 | test_13 |
| SA3 | test_26 |
| SA8 | test_27 |
| SA11 | test_28 (users part) |
| SP7 | test_18 |
| SP9 | test_19 |

Then move each Jira ticket to QA Testing → Done, citing the new TestRail run.

---

## 12. Files

| File | Purpose |
|---|---|
| `SESSION_REGISTRATION_TESTING.md` | This document |
| `SESSION_REGISTRATION_DEFECTS.md` | Bug report: every defect with steps, evidence, fix and Jira |
| `10_session_registration_test.py` | New end-to-end suite (admin + attendee) |
| `session_reg_state.json` | The suite's dev portal, session ids and API bases (reused between runs) |
| `08_registration_test.py` | Portal registration suite; session tests test_20–25 |
| `SESSION_REGISTRATION_JIRA_AUDIT.md` | Epic CONST-2308 ticket list (BE'/FE'), duplicate check, TestRail coverage |
| `testrail_session_registration_cases.py` | Creates the gap cases C1394–C1412 (re-runnable, skips existing titles) |
| `session_registration_*_review_20261201.json` | Code-review results uploaded to R27/R28 |
| `testrail_results/10_session_registration_test_dev_*.json`, `testrail_reports/run27…33_*` | Run results and reports |
