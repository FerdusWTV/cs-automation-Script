# Bug Report — Portal-level registration after admin PR #981 and portal PR #1109

| | |
|---|---|
| **Scope** | Normal (portal-level) registration only. Session-level registration is reviewed separately (`SESSION_REGISTRATION_DEFECTS.md`, epic CONST-2308) |
| **Admin (studio)** | `wtv.sharestudio2.0` develop @ `847c9532` (PR #981, `5de45d6e`, "access level control for portal and session registration"), compared with `4289f161` |
| **Attendee portal** | `wtv.sharestudio-portal` develop @ `b114fd28` (PR #1109). The portal-level changes are `6fd23836` (caret kept in registration fields, all 3 themes) and `10264e53` (registration/login pages no longer remount their theme) |
| **Environment** | dev (`connectstudio-admin-dev`, `connectstudio-portal-dev`, portal `68dbad0d…` for `08_`) |
| **Test type** | Code review of the new fixes, then browser runs on dev: `08_` (S8) done; `09_` (S7) is pending because the dev admin is degraded, see "Browser runs" |
| **Date** | 8 Dec 2026 |
| **TestRail** | Project 2. Cases rewritten: C1285, C1322–C1331 (old switch → Access Level radio). New: C1490–C1498 (S7), C1499–C1500 (S8). Script: `testrail_registration_access_level_cases.py`. Runs: see below |
| **Jira** | New: CONST-2450 – CONST-2453, labels `qa-bug`, `registration`, `needs-browser-verification`. CONST-2450 is under CONST-2060 (admin QA). CONST-2451/2452/2453 only show at Each Session, so the session-registration owner moved them to epic CONST-2308 (8 Dec) and also covers them with `10_` test_41. RL1 is the same bug as CONST-2348 (session epic) and is not filed separately |

## What changed and what it fixed

**Admin PR #981:**
- The "Portal-level registration" switch is now an **Access Level** radio: *Whole Portal* / *Each Session*, each with a hint. The confirm dialogs have a title only. The toasts are unchanged.
- At *Each Session* the portal's Registration Required section is hidden. The button reads **Next** and saves nothing, so the old "enable portal registration → 409" path (C1331) can't be reached from this page any more.
- Saving Registration Access now reloads branding, which fixes this page's part of CONST-2349.
- Invite Attendees and Access Management are greyed out in the sidebar at *Each Session*.
- Login types and registration are now paired:
  - Email only, Email and Password and Single Password switch registration on (unless invite-only is on).
  - The two no-registration types switch it off.
  - Login Required can now be switched off from a no-registration type (it used to switch itself back on).
  - Invite-only replaces a no-registration type with Email only.

**Portal PR #1109:** the caret stays in a registration field while typing (first key and emptying backspace). Login and registration pages no longer rebuild their theme on every render. **Browser-verified 8 Dec**: C1499 and C1500 pass.

**Not touched by either PR (still present, re-checked in source):**
- Admin builder defects A1–A8 and A15–A20 (CONST-2337…2342). `Registration.js` only changed its login-type pairing and CSS class order.
- A9 (Live Registration toggle error handling), now filed as part of CONST-2453.
- A10, A11 (Live Registration table and CSV), A13 (the password-only password request is not awaited, `Utils/helper.js:83`), A14 (`BrandingCheckUpdateMode.js:137`). See `ADMIN_REGISTRATION_DEFECTS.md`.
- Portal R1–R5 and R7 (CONST-1889, 2329, 1878, 2330, 2331, 2333). The portal's validation and request code is unchanged. See `REGISTRATION_DEFECTS.md`.

## Summary

| ID | Title | Severity | TestRail |
|---|---|---|---|
| RL1 | [CONST-2348] Switching back to Whole Portal shows Registration Required ON while the backend has it off; Save & Next re-enables it | High | C1490 |
| RL2 | [CONST-2450] Turning Registration Required (or Login Required) on always resets the login type to Email only | High | C1495 |
| RL3 | [CONST-2451] Invite Attendees and Access Management open by URL with full controls at Each Session | Medium | C1494 |
| RL4 | [CONST-2452] "Your portal will be publicly accessible" warning is shown at Each Session | Low | C1491 |
| RL5 | [CONST-2453] Live Registration tab stays usable at Each Session; toggle has no error handling (A9) | Medium | C1492, C1336 |

All five are **confirmed in source**. Browser confirmation is pending (`09_` test_31, test_54, test_65), so the tickets keep `needs-browser-verification`.

---

## RL1 — Stale Registration Required after Each Session → Whole Portal ([CONST-2348](https://mediafrontier.atlassian.net/browse/CONST-2348))

**Where:** `components/UserManagement/Utils/useRegistrationLevel.js:67`. After the level PUT only `setBrandingForm({ registrationLevel })` is dispatched.
**Steps:**
1. Whole Portal with Registration Required on, saved.
2. Choose Each Session and confirm.
3. Without a reload, choose Whole Portal and confirm.
**Expected:** Registration Required shows OFF (the backend turned it off on the SESSION switch, contract §1), together with the public-access warning.
**Actual:** the section shows ON, and Save & Next silently switches portal registration back on.
**Fix:** reload branding (`BrandingCheckUpdateMode`) after the level PUT.
**Not filed again:** CONST-2348 already reports this cause for the other direction. The session-registration owner has been asked to add this direction to it.

## RL2 — Registration/Login on resets the login type ([CONST-2450](https://mediafrontier.atlassian.net/browse/CONST-2450))

**Where:** `components/UserManagement/Registration/Registration.js:77` and the Login switch in `Login/Login.js`: `turningOn ? { authType: EMAIL_ONLY } : {}`.
**Steps:**
1. Access Management: Login on, "Login via Email and Password", Save & Next.
2. Registration Access: Registration Required off, Save & Next.
3. Switch it on again, Save & Next.
**Expected:** EMAIL_AND_PASSWORD is kept.
**Actual:** EMAIL_ONLY is sent. The admin's tooltip says a type change deletes registered users. This is a regression: before PR #981 the type was kept.
**Fix:** `turningOn && !allowsRegistration(authType)`, as in `InviteOnly.js`.

## RL3 — Disabled pages reachable by URL at Each Session ([CONST-2451](https://mediafrontier.atlassian.net/browse/CONST-2451))

**Where:** `components/Common/Layout.js:316-331` refuses only the sidebar click. `AccessManagement/index.js:42` and `InviteUser/index.js:33` still read `isSessionLevel` but don't use it, because `PortalSessionLevelNotice` was deleted.
**Steps:** at Each Session, open `/{portalId}/access-management` or `/{portalId}/inviteuser` directly, then Save & Next.
**Expected:** a redirect, or a read-only page with a notice.
**Actual:** full controls; the save writes stale portal rules (409, or a silent move back to PORTAL).
**Related:** CONST-2349.

## RL4 — Public-access warning at Each Session ([CONST-2452](https://mediafrontier.atlassian.net/browse/CONST-2452))

**Where:** `components/UserManagement/index.js:107-113`, which doesn't check `isSessionLevel`.
**Steps:** at Each Session, reload Registration Access.
**Actual:** "If no option is selected, your portal will be publicly accessible." is shown.

## RL5 — Live Registration ignores the level; no error handling ([CONST-2453](https://mediafrontier.atlassian.net/browse/CONST-2453))

**Where:** `components/UserManagement/index.js:94-102` and `:141-172`: an optimistic redux write and an un-awaited PUT with no catch.
**Steps:**
1. At Each Session, open the Live Registration tab and toggle it.
2. At Whole Portal, block `*/live-registration` and toggle.
**Expected:** the tab is hidden or disabled at Each Session; an error shows and the switch reverts.
**Actual:** the tab is usable; the failure is silent and the switch shows a state that was never saved (A9, reproduced 1 Dec).

---

## Decisions (user, 8 Dec 2026)

These are by design and not filed:
- Session registration asks no password for any login type, including Single Password.
- Sessions don't offer the two no-registration login types.

Both are session-level and are recorded in the session-registration docs.

## TestRail runs

| Run | Suite | Type | Result |
|---|---|---|---|
| [R42](https://ferdus.testrail.io/index.php?/runs/view/42) | S8 | Browser, `08_registration_test.py` portal-level tests (test_01–13) on dev portal `68dbad0d…` | 8 passed, 3 failed (C265, C1364 → R1 / CONST-1889; C1365 → R7 / CONST-2333), 6 blocked (the portal has no conditional or number fields). **Caret fix verified: C1499 and C1500 passed** |
| [R43](https://ferdus.testrail.io/index.php?/runs/view/43) | S7 | Code review at `847c9532`, not executed in a browser | 14 passed, 6 failed (C1490 CONST-2348, C1491 CONST-2452, C1492 and C1336 CONST-2453, C1494 CONST-2451, C1495 CONST-2450), 1 blocked (C1326, the backend cascade) |
| pending | S7 | Browser, `09_admin_registration_test.py` (new tests test_31–33, test_54, test_65) | **Not run.** On 8 Dec the dev admin served each `_next/static` chunk in 23–36 s, so the login page took about 150 s and every `driver.get` hit the 120 s client timeout, even with `PAGE_LOAD=eager`. Rerun when dev is back to normal: `PAGE_LOAD=eager ./venv/Scripts/python -m pytest -v 09_admin_registration_test.py --env=dev` |

Reports: `testrail_reports/run42_*`, `testrail_reports/run43_*`. Results file for R43: `registration_access_level_review_results.json`. Review notes: `registration_portal_level_review_2026-12-08.json`.

Note from R42: on 8 Dec the backend refuses an invalid email ("Registration failed!!" toast), whereas on 1 Dec it accepted one. The form still has no client-side email format check, so R1 stays open.
