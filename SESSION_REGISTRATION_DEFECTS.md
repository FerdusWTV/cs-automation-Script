# Bug Report — Session-Level Registration

| | |
|---|---|
| **Feature** | Session-level registration: a portal registers and logs in visitors per session instead of per portal |
| **Admin (studio)** | `wtv.sharestudio2.0`, PR #980, `develop` @ `4289f161` |
| **Attendee portal** | `wtv.sharestudio-portal`, PR #1104, `develop` @ `6f00198c` |
| **Spec** | `wtv.sharestudio2.0/docs/session-level-registration-backend-contract.md` |
| **Environment** | dev (`connectstudio-admin-dev`, `connectstudio-portal-dev`) |
| **Test type** | Code review + unit tests (R27/R28), then automated browser runs on dev (R29 `08_`, R30/R31 `10_`) |
| **Reported by / date** | QA, 1 Dec 2026 |
| **TestRail** | Project 2. Code review: **R27** (S7), **R28** (S8). Browser: **R29** (S8, `08_`), **R30** (S7), **R31** (S8, `10_`). Gap cases C1394–C1412 added 2 Dec: **R32** (S7), **R33** (S8). Full `10_` run incl. gap tests: **R34** (S7), **R35** (S8) |
| **Jira** | 10 Dec: +CONST-2454…2466 (round 5, below). 23 Bugs: **CONST-2345 – CONST-2366** plus **CONST-2332** (CONST-2350 cancelled: false positive), children of feature epic **[CONST-2308](https://mediafrontier.atlassian.net/browse/CONST-2308) Session Level Registration**; labels `qa-bug`, `session-level-registration`, `needs-browser-verification` (code-review findings) |

**Confidence levels**
- **Confirmed in source**: the failing code path was traced end to end and re-checked by hand.
- **Possible**: the outcome depends on backend or runtime behaviour that the source doesn't show.

**Severity scale**
- **Critical**: security or data loss with no workaround.
- **High**: wrong access, data loss, or a broken main flow.
- **Medium**: a broken secondary flow or wrong state.
- **Low**: cosmetic or minor.

Defects from earlier reviews that belong to this feature are now listed here too:
- **SA12 / CONST-2366** (was A12 in ADMIN_REGISTRATION_DEFECTS.md, had no Jira ticket): filed 2 Dec 2026.
- **R6 / CONST-2332** (REGISTRATION_DEFECTS.md): moved from epic CONST-2335 into CONST-2308 on 2 Dec 2026.
- A9 (Live Registration toggle has no error handling) is a portal-level admin bug, not part of this feature; it stays in ADMIN_REGISTRATION_DEFECTS.md.

All Jira titles in the epic start with `BE'` (backend) or `FE'` (frontend), matching the epic's development tasks. Every bug in this report is `FE'`. See SESSION_REGISTRATION_JIRA_AUDIT.md.

---

## Summary

| ID | Title | App | Severity | Priority | Confidence | TestRail | Jira |
|---|---|---|---|---|---|---|---|
| SA1 | [CONST-2345] Session shows as protected while it is open to everyone after a level round-trip | Admin | Critical | Highest | **Browser-verified** on dev (R30) | C1358, C1353, C1394 | [CONST-2345](https://mediafrontier.atlassian.net/browse/CONST-2345) |
| SP1 | [CONST-2356] Opening a custom page removes the visitor's session access | Portal | High | High | **Browser-verified** on dev (R31) | C1385, C1405 | [CONST-2356](https://mediafrontier.atlassian.net/browse/CONST-2356) |
| SA2 | [CONST-2346] Session custom fields are overwritten with defaults when the field load fails | Admin | High | High | **Browser-verified** on dev (R30) | C1356, C1395 | [CONST-2346](https://mediafrontier.atlassian.net/browse/CONST-2346) |
| SA5 | [CONST-2347] Password-only session can be saved without a password | Admin | High | High | **Browser-verified** on dev (R30) | C1356, C1396 | [CONST-2347](https://mediafrontier.atlassian.net/browse/CONST-2347) |
| SA3 | [CONST-2348] Registration-level switch leaves stale portal settings in the UI | Admin | High | High | **Browser-verified** on dev (R34, 2 Dec) | C1353, C1397 | [CONST-2348](https://mediafrontier.atlassian.net/browse/CONST-2348) |
| SA4 | [CONST-2349] Portal saves don't reload branding; a session save silently flips the portal level | Admin | High | High | **Browser-verified** on dev (R30) | C1353, C1398 | [CONST-2349](https://mediafrontier.atlassian.net/browse/CONST-2349) |
| SP2 | [CONST-2357] Session register page re-renders in a loop while its fields load | Portal | High | High | **Browser-verified** on dev (R31) | C1375, C1406 | [CONST-2357](https://mediafrontier.atlassian.net/browse/CONST-2357) |
| SA10 | ~~[CONST-2350] Editing an invitee throws `toLower is not a function`~~ **WITHDRAWN: false positive.** The admin polyfills `String.prototype.toLower` (`custom/prototypes/StringPrototype.js`); browser check passed | Admin | — | — | Disproved in browser | — | [CONST-2350](https://mediafrontier.atlassian.net/browse/CONST-2350) (Cancelled) |
| SP3 | [CONST-2358] Register vs. login decision relies on a field the contract doesn't guarantee | Portal | Low | Medium | Possible. **Not triggered on dev**: the list does send the field today | C1374, C1384 | [CONST-2358](https://mediafrontier.atlassian.net/browse/CONST-2358) |
| SP4 | [CONST-2359] Possible endless redirect between the session page and the access page | Portal | High | Medium | Possible | C1412 | [CONST-2359](https://mediafrontier.atlassian.net/browse/CONST-2359) |
| SA6 | [CONST-2351] Turning all session options off deletes the stored rules | Admin | Medium | Medium | **Browser-verified** on dev (R30) | C1357, C1399 | [CONST-2351](https://mediafrontier.atlassian.net/browse/CONST-2351) |
| SA7 | [CONST-2352] Unsaved-changes warning is wrong in both directions | Admin | Medium | Medium | Confirmed in source | C1360 | [CONST-2352](https://mediafrontier.atlassian.net/browse/CONST-2352) |
| SP5 | [CONST-2360] 403 redirect to the session access page drops the visitor's language | Portal | Medium | Medium | Confirmed in source | C1393 | [CONST-2360](https://mediafrontier.atlassian.net/browse/CONST-2360) |
| SP6 | [CONST-2361] Session-access strings are untranslated in 11 locales | Portal | Medium | Medium | Confirmed (script) | C1393, C1374 | [CONST-2361](https://mediafrontier.atlassian.net/browse/CONST-2361) |
| SA8 | [CONST-2353] Misleading errors after a failed load or save on the session tab | Admin | Low | Low | **Browser-verified** on dev (R34, 2 Dec) | C1356, C1400 | [CONST-2353](https://mediafrontier.atlassian.net/browse/CONST-2353) |
| SA9 | [CONST-2354] Iberdrola exclusion for the Registration Access tab never applies | Admin | Low | Low | Confirmed in source | C1350 | [CONST-2354](https://mediafrontier.atlassian.net/browse/CONST-2354) |
| SA11 | [CONST-2355] Contract items missing: session users list/delete, report session filter | Admin | Low | Low | **Browser-verified** on dev (R34, 2 Dec) | C1401, C1402 | [CONST-2355](https://mediafrontier.atlassian.net/browse/CONST-2355) |
| SP7 | [CONST-2362] Session forgot/reset password gives no success message | Portal | Low | Low | **Browser-verified** on dev (R35, 2 Dec) | C1409 | [CONST-2362](https://mediafrontier.atlassian.net/browse/CONST-2362) |
| SP8 | [CONST-2363] Backend `missingFields` not highlighted; the 409 "not session level" case only shows a toast | Portal | Low | Low | Confirmed in source | C1383 | [CONST-2363](https://mediafrontier.atlassian.net/browse/CONST-2363) |
| SP9 | [CONST-2364] Failed token refresh on session register/forgot/reset pages wipes the visitor id | Portal | Low | Low | **Browser-verified** on dev (R35, 2 Dec) | C1410 | [CONST-2364](https://mediafrontier.atlassian.net/browse/CONST-2364) |
| SP10 | [CONST-2365] Session access page guard skips the IP-restriction and custom-event checks | Portal | Low | Low | Possible | C1411 | [CONST-2365](https://mediafrontier.atlassian.net/browse/CONST-2365) |
| SA12 | [CONST-2366] Only the default language's session fields are loaded; a save can wipe the other languages' fields | Admin | High | High | Confirmed in source (re-checked 2 Dec) | C1359 | [CONST-2366](https://mediafrontier.atlassian.net/browse/CONST-2366) |
| R6 | [CONST-2332] PASSWORD_ONLY session password is not required in the register form | Portal | Medium | Medium | Confirmed in source (filed 1 Dec, moved into the epic 2 Dec) | C1381 | [CONST-2332](https://mediafrontier.atlassian.net/browse/CONST-2332) **Cancelled** 10 Dec (by design) |
| SB1 | Session login types "No-registration single password" and "Password only" are refused by the backend (400) | Backend | High | High | **Browser-verified** on dev (7 Dec) | C1416, C1417, C1408, C1414 | by design (user, 8 Dec); not filed |
| SB2 | Single-password registration accepts a wrong session password and creates the user | Backend | High | High | **Browser-verified** on dev (7 Dec) | C1421 | by design (user, 8 Dec); not filed |
| SB3 | Email & password registration logs the visitor straight in; product wants a login after registration | Backend | Medium | Medium | **Fixed**, browser-verified 10 Dec | C1420 | fixed in the portal (d173a854: no token kept, login page next); C1420 passed R45 |
| SP11 | Single-password registration works but shows "Something went wrong" | Portal | High | High | **Fixed**, browser-verified 10 Dec | C1421 | fixed (portal d173a854); C1421 passed R45, 10 Dec |
| SP12 | [CONST-2454] "Log in instead" on the "already registered" message sends the visitor back to the register page | Portal | High | High | **Browser-verified** on dev (7 Dec) | C1419 | [CONST-2454](https://mediafrontier.atlassian.net/browse/CONST-2454) (same cause as NP3) |
| SP13 | Session page loads twice when a visitor enters a session | Portal | Medium | Medium | **Browser-verified** on dev (7 Dec) | C1422 | pending |
| SA13 | [CONST-2456] Session Invitees tab: no CSV upload, unstyled Download List / Send Invitations buttons, "undefined" in the downloaded list | Admin | Medium | Medium | **Browser-verified** on dev (7 Dec; CSV content from source) | C1413 | [CONST-2456](https://mediafrontier.atlassian.net/browse/CONST-2456) (buttons now styled; upload + 'undefined' remain) |
| SA14 | Invite-only can be switched on for the two login-only password types | Admin | Low | Low | Confirmed in source (hidden while SB1 refuses those types) | C1414 | pending |

### Round 5: 10 Dec 2026 (admin develop `442fb6be` PR #982, portal `d2479b31` PR #1111)

Browser runs on dev: **R44** (S7) / **R45** (S8) full `10_`; **R46** (S7) / **R47** (S8) new tests 43–47; **R48** test_13/test_48. Code review of the whole feature (two independent reviewers, re-traced by hand): **R49** (S7) / **R50** (S8). Cases: `testrail_session_registration_updates_20261210.py` (C1521, C1522; C1420/C1421 updated) and `testrail_session_registration_round5_20261210.py` (C1523–C1532).

| ID | Title | App | Severity | Priority | Confidence | TestRail | Jira |
|---|---|---|---|---|---|---|---|
| NP3 | [CONST-2454] With Login Required off the session login page bounces to register; after registering (and on "Log in instead") the visitor can never get in | Portal | High | High | **Browser-verified** (R47, R45) | C1521, C1419 | [CONST-2454](https://mediafrontier.atlassian.net/browse/CONST-2454) |
| SB4 | [CONST-2455] Portal round trip wipes every session's registration/login flags (contract: rules stay stored) | Backend | High | High | **API-verified** on dev (test_48) | C1523, C1394 | [CONST-2455](https://mediafrontier.atlassian.net/browse/CONST-2455) |
| NP2 | [CONST-2458] Admin field named "Password" shown in clear text and used as the account password | Portal | Medium | Medium | **Browser-verified** (R45) | C1504 | [CONST-2458](https://mediafrontier.atlassian.net/browse/CONST-2458) |
| NA7 | [CONST-2457] Invite-only with no invitees: no "nobody will be able to join" advisory | Admin | Low | Low | **Browser-verified** (R46) | C1363 | [CONST-2457](https://mediafrontier.atlassian.net/browse/CONST-2457) |
| AX1 | [CONST-2459] IP / email-domain restriction not editable at Each Session (Access Management disabled) | Admin | Medium | Medium | Confirmed in source | C1524 | [CONST-2459](https://mediafrontier.atlassian.net/browse/CONST-2459) |
| AX2 | [CONST-2460] Access Level confirm dialogs don't warn what is turned off | Admin | Medium | Medium | Confirmed in source | C1525 | [CONST-2460](https://mediafrontier.atlassian.net/browse/CONST-2460) |
| AX3 | [CONST-2461] Session invitee email "edit" can't work (PATCH finds by email) | Admin | Medium | Medium | Confirmed in source | C1526 | [CONST-2461](https://mediafrontier.atlassian.net/browse/CONST-2461) |
| AX5 | [CONST-2462] Saved single-password session reopens with a red password error; password typed in clear text | Admin | Low | Low | Confirmed in source | C1527 | [CONST-2462](https://mediafrontier.atlassian.net/browse/CONST-2462) |
| AX4 | [CONST-2463] Controls editable while rules load; Invitees follows the unsaved invite-only toggle (incl. AX6) | Admin | Low | Low | Confirmed in source | C1528 | [CONST-2463](https://mediafrontier.atlassian.net/browse/CONST-2463) |
| AX9 | [CONST-2464] Session-level switch has no accessible name / saving state; session form links not keyboard-usable (incl. PX5) | Admin+Portal | Low | Low | Confirmed in source | C1529, C1530 | [CONST-2464](https://mediafrontier.atlassian.net/browse/CONST-2464) |
| PX4 | [CONST-2465] Single gated session: "Back to sessions" / browser Back loop to the gate | Portal | Low | Low | Confirmed in source | C1531 | [CONST-2465](https://mediafrontier.atlassian.net/browse/CONST-2465) |
| PX3 | [CONST-2466] Session sign-ins record no IP and no visit duration | Portal | Low | Low | Confirmed in source | C1532 | [CONST-2466](https://mediafrontier.atlassian.net/browse/CONST-2466) |

**Retest results 10 Dec:** CONST-2366 (C1359), CONST-2348 (C1397), CONST-2349 (C1398) pass in the browser, so the fixes are verified. CONST-2349 is Done. The move to Done for 2366 and 2348 was blocked by a permission check and still needs doing. CONST-2345 passes only because of SB4 and stays open. CONST-2357 can't be exercised on dev (fields now come inline with the rules) and stays open. SP13 (C1422) still fails: the session GET runs twice on a direct open. SP11, SB3 and cc30b01f (C1522) are fixed.

**Not filed (Possible, need a browser or backend check):** PX1 expired token sent to session register/login, so the visitor gets a new id; PX2 SSR cookies last 1 day vs 30 days on the client; AX7 removing the last field of a language drops the key; AX8 session tooltips copy portal "users will be deleted"; AX10 portal single-password POST not awaited and races the branding reload.

**Totals:** 23 filed, **1 withdrawn** (SA10), **22 open**. 12 of the open ones are **browser-verified** on dev (7 on 1 Dec in R30/R31, 5 more on 2 Dec in R34/R35); the rest are confirmed in source.

| App | Open | Critical | High | Medium | Low | Browser-verified |
|---|---:|---:|---:|---:|---:|---:|
| Admin | 11 | 1 | 5 | 2 | 3 | 8 (SA1–SA6, SA8, SA11) |
| Portal | 11 | 0 | 3 (1 possible) | 3 | 5 (1 possible) | 4 (SP1, SP2, SP7, SP9) |

No regressions were found in portal-level login, registration or forgot-password in the three themes.

---

# Admin defects (`wtv.sharestudio2.0` @ `4289f161`)

`SR/` = `components/Session/WebcastManagement/CustomEvent/SessionRegistration/`

## SA1 — Session shows as protected while it is open to everyone after a level round-trip  ([CONST-2345](https://mediafrontier.atlassian.net/browse/CONST-2345))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| Critical (security) | Highest | Confirmed in source | Admin › Session › Registration Access | C1358, C1353 |

**Description**

The admin works out whether a session is gated only from `registrationRequired`, `loginRequired` and `invited`. It never reads the session's own `sessionLevelRegistration` flag that `GET /session/{id}/access-rules` returns.

The contract says (§1, §2.1):
- Switching the portal to PORTAL turns the flag **off** on every session, and their rules stay stored.
- After switching back to SESSION, sessions "stay open until their own flag is on".

**Preconditions:** a portal at Session level, and a session A.

**Steps to reproduce**
1. On session A › Registration Access, turn **Registration** and **Login** on. Save.
2. In Registration, switch the portal to **Portal** level and confirm.
3. Switch the portal back to **Session** level and confirm.
4. Open session A › Registration Access.
5. In a private window, open session A on the attendee portal.

**Expected:** step 4 shows that session A's registration is **off**, or shows a per-session toggle that is off. The contract's §5 checklist asks for one.
**Actual (per code):** step 4 shows Registration and Login **ON**, with no unsaved changes. In step 5, the backend serves session A to anyone without registration until someone presses Save.

**Evidence**
- `SR/Utils/helper.js:129`: `hasSessionAccessRules = form => !!(form?.registrationRequired || form?.loginRequired || form?.invited)`.
- `SR/useSessionAccessRules.js:82`: the response is spread into the slice, and `sessionLevelRegistration` is never read. Its only uses are the derived write at `helper.js:149`.

**Suggested fix:** show `sessionLevelRegistration` from GET as its own toggle. Show the rules as inactive when it is false.

## SA2 — Session custom fields are overwritten with defaults when the field load fails  ([CONST-2346](https://mediafrontier.atlassian.net/browse/CONST-2346))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| High (data loss) | High | Confirmed in source | Admin › Session › Registration Access | C1356 |

**Preconditions:** a session with saved custom fields, such as Company and Job title.

**Steps to reproduce**
1. In DevTools › Network, block the request URL `*/additional-fields*` (this simulates a transient 5xx or timeout).
2. Open the session › Registration Access.
3. Change any toggle and click **Save**.
4. Unblock the URL and reload.

**Expected:** a load error, and Save blocked, so the saved fields are not touched.
**Actual:** the field list is reset to First Name, Last Name and Email, and Save writes it over the session's custom fields.

**Evidence**
- `SR/useSessionAccessRules.js:76`: `readSessionFields(sessionId, defaultLanguage).catch(() => [])`. A failure is treated like "never saved", so the 3 default fields stay (`:86`).
- `:146-149` always PUTs `additional-fields-multilanguage` while the session is gated.

**Same outcome:** if `webcast.data.defaultLanguage` is empty, the fields are never read, and they are saved under `en` (`helper.js:230`).

**Suggested fix:** let the field-read error reach `setError`, disable Save until fields load, and never fall back to `'en'` silently.

## SA5 — Password-only session can be saved without a password  ([CONST-2347](https://mediafrontier.atlassian.net/browse/CONST-2347))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| High | High | Confirmed in source (login effect per contract) | Admin › Session › Registration Access | C1356 |

**Steps to reproduce**
1. Create a new session › Registration Access › **Login** on.
2. Pick **Password only** (or Open portal + password).
3. Leave the password empty and **Save**.
4. Open the session on the portal and try to get in.

**Expected:** Save is blocked: "Set a session password".
**Actual:** the save succeeds. No password exists, so no visitor can enter the session. The hint says *"Leave it blank to keep the current one"* even though there is none.

**Evidence**
- `SR/Utils/helper.js:88-91` validates the length only when `typed.length > 0`.
- `:114-115` is the advisory text.
- `SR/useSessionAccessRules.js:162` skips the password PUT when it is empty.

**Related (possible):** the password PUT runs after the rules PUT. Contract §2.4 says CLIENT_ADMIN and PORTAL_ADMIN get **403** on it, so those roles leave a password-type session with no password.

**Suggested fix:**
- Require a password when the session has never had one. The GET could expose a `hasPassword` flag.
- Save the password before or with the rules.
- Hide password types from roles that can't set them.

## SA3 — Registration-level switch leaves stale portal settings in the UI  ([CONST-2348](https://mediafrontier.atlassian.net/browse/CONST-2348))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| High | High | Confirmed in source | Admin › Registration Level | C1353 |

**Description**

Switching to SESSION makes the backend turn off portal registration and login, live registration, SSO, session tracking and the custom event. The UI updates only `registrationLevel`.

**Steps to reproduce (A)**
1. Use a portal at Portal level with Registration Required on.
2. On the Registration page, switch to **Session** level and confirm.
3. Without reloading, change any option on the portal Registration page and **Save**.
4. Read `registrationLevel` from the branding API.

**Expected:** the portal stays SESSION. Portal registration shows as off after the switch.
**Actual:** step 3 re-sends `registrationRequired:true`. Per the contract, that moves the portal back to PORTAL, while the UI still says Session.

**Steps to reproduce (B)**
1. Use a portal with **session tracking** on.
2. Switch it to Session level from a session's Registration Access tab.
3. Open Login.

**Actual:** the PASSWORD_ONLY auth types are hidden. `Login.js` reads the stale `enableSessionTracking` until a full reload.

**Evidence:** `components/UserManagement/RegistrationLevelSwitch.js:84` does `dispatch(setBrandingForm({ registrationLevel: applied }))`, though the response has the whole branding. `BrandingCheckUpdateMode` runs only when `!brandingForm.isUpdate`.

**Suggested fix:** after the switch, refetch branding and re-hydrate `brandingForm` and `userManagementForm`.

## SA4 — Portal saves don't reload branding; a session save silently flips the portal level  ([CONST-2349](https://mediafrontier.atlassian.net/browse/CONST-2349))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| High | High | Confirmed in source (outcome per contract) | Admin › Registration Access / Access Mgmt / Invite User | C1353 |

**Steps to reproduce**
1. Use a portal at Session level with **no** gated sessions.
2. Registration › turn **Registration Required** on › Save. The backend moves the portal to PORTAL, per contract §1.
3. The app routes to Sessions. Open a session › Registration Access.
4. Turn Registration on and Save.

**Expected:**
- After step 2 the UI shows Portal level.
- Step 4 shows the "Switch this portal to session-level registration?" warning (contract §2.2).

**Actual:**
- `brandingForm.registrationLevel` stays SESSION, so the session tab shows the full config UI.
- Step 4 sends `sessionLevelRegistration:true`, which silently switches the portal back to SESSION and turns off the registration just enabled in step 2.

**Evidence:** `components/UserManagement/index.js` `saveParticipantAccess` (L51-84), the AccessManagement save and the InviteUser save never refetch branding. Contract §2.1 says: *"Reload the branding after these saves."*

**Suggested fix:** refetch branding after every portal access-rule, live-registration, SSO or session-tracking save.

## SA10 — WITHDRAWN: editing an invitee does not throw  ([CONST-2350](https://mediafrontier.atlassian.net/browse/CONST-2350), Cancelled)

The code review flagged `EditUserModal.js:62,64`, which calls `values.email.toLower()`, as a TypeError. **That was wrong.** The admin defines a polyfill in `custom/prototypes/StringPrototype.js:12-13`:

```js
if (!String.prototype.toLower) { String.prototype.toLower = function() { ... } }
```

The browser check `10_…::test_25_edit_session_invitee` edited a session invitee on dev. The PATCH succeeded, the first name was updated, and there was no console error. The ticket is cancelled with this evidence.

**Lesson for reviews:** search for prototype extensions before calling a method undefined.


## SA6 — Turning all session options off deletes the stored rules  ([CONST-2351](https://mediafrontier.atlassian.net/browse/CONST-2351))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| Medium | Medium | Confirmed in source | Admin › Session › Registration Access | C1357 |

**Steps to reproduce**
1. On a session, turn Login on with auth type **Email and password** and Invite-only on. Save.
2. Turn Registration, Login and Invite-only off. Save.
3. Turn Login on again.

**Expected (contract §2.2):** `PUT access-rules` with `sessionLevelRegistration:false`. *"keeps the rules stored (turning it on again restores them)"*.
**Actual:** `DELETE /session/{id}/access-rules`, so authType and the other settings are gone. Step 3 starts from defaults.

**Evidence:** `SR/useSessionAccessRules.js:132-138`. The code comment *"a row of falses would still mark the session as gated"* contradicts the contract.

## SA7 — Unsaved-changes warning is wrong in both directions  ([CONST-2352](https://mediafrontier.atlassian.net/browse/CONST-2352))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| Medium | Medium | Confirmed in source | Admin › Session › Registration Access | C1360 |

**Steps (false warning)**
1. Open a session that has invitees.
2. Open the **Invitees** sub-tab.
3. Reload the page.

The browser shows "Leave site? Changes may not be saved", though nothing was edited.

**Steps (lost edits)**
1. Change a field on Registration Access.
2. Click another webcast tab, such as Language & eCDN, then come back.

The edit is gone and there was no warning.

**Evidence**
- `SR/useSessionAccessRules.js:53-56` compares the whole slice. `setSessionInviteeLists` (`redux/actions/main.js:640-646`) and `addMoreRegistrationInput` write into the same slice.
- `CustomEvent/index.js:232-246`: `TabPanel` unmounts hidden tabs, and only `beforeunload` is guarded.

## SA8 — Misleading errors after a failed load or save  ([CONST-2353](https://mediafrontier.atlassian.net/browse/CONST-2353))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| Low | Low | Confirmed in source | Admin › Session › Registration Access | C1356 |

- If `GET access-rules` fails with something other than a 404, Save stays enabled (`SR/index.js:156`). Clicking it says *"These settings belong to another session. Reopen this session before saving."* (`useSessionAccessRules.js:115-118`). That message is wrong.
- The save-failure toast uses `e?.message` (`SR/index.js:73`), so it shows "Request failed with status code 409" instead of the backend's sentence.

## SA9 — Iberdrola exclusion for the Registration Access tab never applies  ([CONST-2354](https://mediafrontier.atlassian.net/browse/CONST-2354))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| Low | Low | Confirmed in source | Admin › Session | C1350 |

`CustomEvent/index.js:47` passes `isIberdrola: webcast?.isIberdrola`, but the state is `{ id, data, loading }`, so the value is always undefined. Hiding the tab relies only on the `isNewSession` URL query.
**Fix:** use `webcast?.data?.isIberdrola`.

## SA11 — Contract items missing  ([CONST-2355](https://mediafrontier.atlassian.net/browse/CONST-2355))

| Severity | Priority | Confidence | Component |
|---|---|---|---|
| Low | Low | Confirmed in source | Admin › Session / Reports |

The contract's §5 checklist has items with no UI:
- **Session users list and delete:** `readSessionUsers` and `deleteSessionUser` are exported but never used.
- **Registered-users report:** no session filter or session column, in the report or the export.

---

## SA12 — Only the default language's session fields are loaded  ([CONST-2366](https://mediafrontier.atlassian.net/browse/CONST-2366))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| High | High | Confirmed in source (A12, re-checked on `4289f161` on 2 Dec 2026) | Admin › Session › Registration Access | C1359 |

**Steps** (portal at Session level; a session with en + es):
1. Registration Access: Registration Required on. Select **es**, add `Empresa`. Save.
2. Reload, open Registration Access, select **es**.
3. Select **en**, add `Company`. Save. Reload and select **es** again.

**Expected:** step 2 shows `Empresa`, and it is still saved after step 3.
**Actual (source):** step 2 shows no es fields, because they are never read. Step 3 sends `additional-fields-multilanguage` with only `en`. If that endpoint replaces rather than merges, `Empresa` is deleted.

**Cause:** `SR/useSessionAccessRules.js:76` reads only `readSessionFields(sessionId, defaultLanguage)`. `SR/Utils/helper.js:225-231` (`buildSessionFieldsByLanguage`) sets only `[defaultLanguage]`; the other languages come from `registrationInputForLanguage`, which is never loaded from the backend.

**Fix:** read the fields for every session language, and confirm with the backend whether the multilanguage PUT replaces or merges.

---

# Portal defects (`wtv.sharestudio-portal` @ `6f00198c`)

## SP1 — Opening a custom page removes the visitor's session access  ([CONST-2356](https://mediafrontier.atlassian.net/browse/CONST-2356))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| High | High | Confirmed in source | Portal › Custom pages / auth | C1385 |

**Preconditions:** a portal at Session level with a custom page, and session A requiring registration.

**Steps to reproduce**
1. Open session A → register (or log in) → the session plays.
2. Click the custom page tab.
3. Go back to Sessions and open session A again.

**Expected:** session A plays.
**Actual (per code):**
- Session A is locked again, and the visitor is sent to A's register page.
- The visitor id also changes, which breaks analytics continuity.

**Evidence**
- `custom/guards/CustomPageGuard.js:52` (and `:71`): `const cachedToken = cookies?.access_token;`. The real cookie name is `<portalID>__access_token` (`CustomCookiesKey`). Every other guard reads it through `GetServerSideCookies.js:29`.
- With no token, `OpenPortalAPi` (`custom/guards/externalApis/BrandingApi.js:41`) mints an anonymous token, and its `Set-Cookie` overwrites the visitor's token pair.
- On SESSION portals `GetAccessRule` returns `toHomePage:true` (`GetAccessRule.js:24`), so this branch always runs.

**Suggested fix:** read the token with `GetServerSideCookies(req, portalID)`.

## SP2 — Session register page re-renders in a loop while its fields load  ([CONST-2357](https://mediafrontier.atlassian.net/browse/CONST-2357))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| High | High | Confirmed in source | Portal › Session register (all 3 themes) | C1375 |

**Steps to reproduce**
1. Use a session at Session level whose agenda entry has no inline fields (the contract path, §3.3).
2. Throttle the network to Slow 3G.
3. Open `/<portal>/session/<id>/register` with React DevTools › Profiler running.

**Expected:** a single render while the fields load.
**Actual:**
- The page renders continuously until the fields request settles, and forever if it hangs.
- This causes high CPU and form flicker.
- In dev, React warns "Maximum update depth exceeded".

**Evidence**
- `custom/hooks/useSessionAccess.js:104` returns `fields: inline || fetched || []`, which is a **new** array on every render while `fetched === null`.
- That array is a dependency of `sessionFields` (`components/Theme/Shared/AuthScope/useRegistrationScope.js:98`), which feeds `renderFields`.
- Each theme runs `useEffect(() => setSchema(...), [registrationInputs, …])`, at Default `Registration/index.js:114-116`, Material `:119` and Modern `:127`.

**Suggested fix:** return a module-level `const EMPTY_FIELDS = []`.

## SP3 — Register vs. login decision relies on a field the contract doesn't guarantee  ([CONST-2358](https://mediafrontier.atlassian.net/browse/CONST-2358))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| High (if triggered) | Medium | Possible: needs backend confirmation | Portal › Session access | C1374, C1384 |

`custom/functions/GetSessionAccessRule.js:32-41` computes `canRegister` from `accessRules.registrationRequired`. The code comment says it is *"observed, not in the contract"*. Contract §3.3 promises only `accessRequired`, `hasAccess` and `authType` in the agenda list.

**If the field is missing:**
- Every locked session routes to Login.
- The register page redirects to Login.
- "Not registered?" disappears, so visitors to an EMAIL_ONLY session can never register.
- `invited` is lost the same way.

**Action:** either the backend team adds `registrationRequired` and `invited` to the contract, or the portal derives them from `authType`.

## SP4 — Possible endless redirect between the session page and the access page  ([CONST-2359](https://mediafrontier.atlassian.net/browse/CONST-2359))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| High (if triggered) | Medium | Possible | Portal › Session access | — |

- The 403 interceptor (`custom/apis/index.js:135, 201-215`) sends **any** 403 on `/session_management/api/v1/session/{id}` with a SESSION token to the access page.
- The access page (`components/Theme/Shared/SessionAccess/index.js:57-61`) sends the visitor straight back when the agenda list says the session is not locked.
- Neither side has a loop guard. `useAuthLevelConsistency`, by contrast, has a reload flag.

**Trigger:** a 403 that the list doesn't reflect. Examples are an IP rule, a grant replaced in another tab, or propagation lag.

**Browser check:**
1. Tab 1: watch session A.
2. Tab 2: log in to session B.
3. Tab 1: navigate.

Expect a single redirect and no loop.

## SP5 — 403 redirect to the session access page drops the visitor's language  ([CONST-2360](https://mediafrontier.atlassian.net/browse/CONST-2360))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| Medium | Medium | Confirmed in source | Portal › Session access | C1393 |

**Steps:**
1. Open `/es/<portal>/session/<id>` with no grant for a gated session.
2. Watch where the redirect lands.

**Expected:** `/es/<portal>/session/<id>/register`.
**Actual:** `/<portal>/session/<id>/register`, which is the default language.

**Evidence:** `custom/apis/index.js:213` `redirectTo(sessionAccessPath(portalId, sessionId))` goes through `window.location` with no locale prefix.

## SP6 — Session-access strings are untranslated in 11 locales  ([CONST-2361](https://mediafrontier.atlassian.net/browse/CONST-2361))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| Medium | Medium | Confirmed (locale-file script) | Portal › i18n | C1393, C1374 |

- All 13 `sessionAccess.*` keys hold the English text in de, es, fi, fr, it, ja, pt, sv, tr, zh and zh_TW. For example es `"Log in instead": "Log in instead"`.
- The same is true of `session.Register or Log in`, `session.Register` and `session.Log in`.
- `session.Back to sessions` exists only in `en/common.json`.
- `AuthScopeNotice` shows the backend's English error sentence as it is.

## SP7 — Session forgot/reset password gives no success message  ([CONST-2362](https://mediafrontier.atlassian.net/browse/CONST-2362))

| Severity | Priority | Confidence | Component |
|---|---|---|---|
| Low | Low | Confirmed in source | Portal › Session forgot / reset password (all themes) |

**Steps:** session login › Forgot password › submit a registered email.
**Expected:** "A new password has been emailed to you".
**Actual:** the page silently goes back to the login screen. In Default, Material and Modern, `ForgotPassword/index.js` (about L38-44) calls `scope.goToLogin()` with no toast, though the translation keys exist.

## SP8 — Backend `missingFields` not highlighted; 409 case only shows a toast  ([CONST-2363](https://mediafrontier.atlassian.net/browse/CONST-2363))

| Severity | Priority | Confidence | Component | TestRail |
|---|---|---|---|---|
| Low | Low | Confirmed in source | Portal › Session register | C1383 |

Contract §3.8 asks for two things the portal doesn't do:
- **Missing fields:** `parseSessionAccessError` extracts `missingFields`, and `useSessionAuthOutcome.js:70` stores them, but no theme outlines those inputs.
- **409:** on "portal does not use session-level registration", the visitor gets only a toast instead of being switched to the portal flow.

## SP9 — Failed token refresh on some session pages wipes the visitor id  ([CONST-2364](https://mediafrontier.atlassian.net/browse/CONST-2364))

| Severity | Priority | Confidence | Component |
|---|---|---|---|
| Low | Low | Confirmed in source | Portal › auth / token refresh |

`ENTRY_PAGES` (`custom/apis/index.js:180`) lacks `register`, `forgot-password` and `reset-password`. When a refresh fails for good on those session pages, `redirectToPortalEntry` → `removeDataFromCookies` runs and the visitor id is lost. Everywhere else, session scope keeps the visitor id.

## SP10 — Session access page guard skips IP-restriction and custom-event checks  ([CONST-2365](https://mediafrontier.atlassian.net/browse/CONST-2365))

| Severity | Priority | Confidence | Component |
|---|---|---|---|
| Low | Low | Possible | Portal › guards |

`custom/guards/SessionAccessPageGuard.js:65-74`:
- It skips `isIpRestricted` / `CheckIsUserIpRestricted` and the `customEvent` redirect.
- It still mints an open-portal token.

A visitor from a non-allowlisted IP gets a token cookie there, and later guards only test `!cachedToken && isIpRestricted`. The backend still IP-checks register and login.

---

## Test evidence

### Browser runs on dev, 1 Dec 2026

The test portal is **"Automated Session Reg Portal"** `6b0efc2bf59323690e73168b`, in Automated Test ORG, at Session level. Its sessions:
- **A** `6b0efc88c801796f334e2790`: registration, EMAIL_ONLY, field Company.
- **B** `6b0efc9fc801796f334e2796`: login, PASSWORD_ONLY.
- **C** `6b0efcb4c801796f334e279c`: open.

Details are in `SESSION_REGISTRATION_TESTING.md`.

| Defect | Test | Observed on dev |
|---|---|---|
| SA1 | C1358, C1353, C1394 | After SESSION→PORTAL→SESSION, an anonymous visitor opened session A with no redirect; the admin showed Registration **ON** |
| SA2 | C1356, C1395 | With `additional-fields?` blocked, Save succeeded ("Session access rules updated successfully"). The fields became `[firstName,lastName,email]` (run 1) and `[]` (run 2); **Company lost** |
| SA4 | C1353, C1398 | The portal save moved the backend to PORTAL. Without a reload, the session tab still showed the session controls and no portal-level notice |
| SA5 | C1356, C1396 | Password-only saved with an empty password, no password PUT, and a success toast |
| SA6 | C1357, C1399 | The UI sent DELETE, so the rules became `null`. A PUT with `sessionLevelRegistration:false` **keeps** them, so the backend already supports the contract |
| SP1 | C1385, C1405 | The token with `sessionGrants:{A}` was replaced by `sessionGrants:{}` after `/custom-page/…`; A then redirected to `/register` |
| SP2 | C1375, C1406 | **15,021** and **12,819** React commits in 5 s while the field request was pending. A with inline fields: 8 |
| SA10 | `10_::test_25` | **Disproved**: invitee edit saved, no error (polyfill) |
| SP3 | probe | The list does inline `accessRules.registrationRequired/invited` today, so the defect is not triggered |

**Feature flows that passed in the browser:**
- C1374: lock icons on A and B only.
- C1375: register page with title and Company field (when the fields are inline).
- C1377: no duplicate identity fields.
- C1379: registration succeeds, A opens, B stays locked.
- C1382: a second registration offers "Log in instead", which leads to the session login.
- C1386: unknown session id.
- C1387: portal `/registration` and `/login` leave on a Session portal.
- C1388: register page links.

### Browser runs on dev, 2 Dec 2026 (R34 admin, R35 portal)

New automated tests in `10_session_registration_test.py` (test_15 – test_30). Each defect below was reproduced in a debug run and again in the final run.

| Defect | Test | Observed on dev |
|---|---|---|
| SA3 | C1397 `test_26` | After switching to Session level on the Registration page, the backend had `registrationRequired=false`, but the page still showed Registration **ON**. Save & Next without a reload put the portal back at **PORTAL** |
| SA8 | C1400 `test_27` | With `access-rules` blocked: only a "Network Error" alert, **Save enabled**, and Save said "These settings belong to another session…" |
| SA11 | C1401 `test_28` | The API lists 18 registered users on session A; the admin lists none |
| SP7 | C1409 `test_18` | reset-password and forgot-password API returned 200; the visitor went to login with **no message** (10 s watched) |
| SP9 | C1410 `test_19` | Control registration kept the visitor id (`userSessionId`); with a failed refresh it **changed** (cookies wiped) |

**Passed on 2 Dec:**
- C1407 `test_15`: a grant for A doesn't open B; `GET session/B` returns 403 and A returns 200.
- C1408 `test_16`: PASSWORD_ONLY_WITHOUT_REGISTRATION — a wrong password shows "Bad Credentials"; the right one shows "Login success!!", opens C, and A stays locked.
- C1380 `test_17`: EMAIL_AND_PASSWORD registers without a password; the field is optional.
- C1412 `test_19b`: no redirect loop. Note: registering for C in a second tab **replaced** the grant for A, and tab 1 was sent once to A's register page. Tokens hold one session's grant at a time (`scopeSessionId`). This looks like the design, not a bug; confirm with the backend.

**Blocked (setup needed):** C1402, C1403, C1404 (`test_29`) and C1411 (`test_30`).

### Other evidence

- **Portal unit tests** (Node 24): the 15 feature suites pass **273/273**. Across the wider run, 407 passed and 31 failed; the 31 failures are pre-existing and unrelated.
- **Admin unit tests:** not run, because there is no working Node on this machine.
- **Coverage gaps:** none of SA1, SA2, SA4, SA5, SA6, SA7, SP1 or SP2 has a unit test.

## Still to verify in a browser

| # | Check | Covers |
|---|---|---|
| 1 | Invitees sub-tab, then reload (false "unsaved" prompt); edit, switch webcast tab, return | SA7 |
| 2 | `/es/…` gated session with no grant (needs es enabled on the portal) | SP5 |
| 3 | A 403 that the sessions list doesn't reflect (IP rule or propagation lag); the two-tab case passed | SP4 |
| 4 | IP-restricted Session portal | SP10 |
| 5 | Session fields in a second language | SA12 |
| 6 | Material and Modern themes for SP7 | SP7 |

---

# Round 3 (7 Dec 2026): tester notes and the registration matrix

Source: `images/bug image.jpg` (tester notes) and `images/registration matrix.png`. Code: admin `develop` @ `4289f161`, portal `develop` @ `6f00198c` (unchanged since round 2). Browser runs on the suite's dev portal, `10_session_registration_test.py` test_31–test_39.

Matrix rows to `authType`: Email only = `EMAIL_ONLY`; Email & Password = `EMAIL_AND_PASSWORD`; Single Password = `PASSWORD_ONLY`; No Reg Single Password = `PASSWORD_ONLY_WITHOUT_REGISTRATION`; Password only [new] = `OPEN_PORTAL_PASSWORD_ONLY`. "Invitee" rows = `invited: true`.

| Tester note | Result | Defect |
|---|---|---|
| Invitee CSV upload → Download list / Send invite buttons (FE) | Confirmed | SA13 |
| Session entry double load (FE+BE) | Confirmed: GET session ×2–3, webcast-layout ×2 | SP13 |
| Login via email & pass → direct entry; need login after registration (BE) | Confirmed: registration returns a token and opens the session | SB3 |
| Registration page password field → single pass shows bad error | Confirmed: success shows "Something went wrong"; wrong password is accepted | SP11, SB2 |
| Login (email & pass) → sorry page (single password) | **Not reproduced**: email + password and email + session password logins both said "Login success!!" and opened the session. Needs the exact URL and steps | — |
| Existing user shows wrong message | Confirmed: the message is right, but "Log in instead" loops back to register | SP12 |

**Matrix check (7 Dec):** Email only, Email & Password, Single Password and both invitee rows behave as the matrix says (invite-only sessions open on the login page, C1418 passed). The last two rows can't be set at session level at all (SB1), so they could not be tested end to end. test_16 (C1408), which passed on 2 Dec, now fails for the same reason.

## SB1 — Backend refuses the two login-only password types at session level
- **Steps:** `PUT session_management/api/v1/session/{id}/access-rules` with `loginRequired: true` and `authType` `PASSWORD_ONLY_WITHOUT_REGISTRATION` or `OPEN_PORTAL_PASSWORD_ONLY`.
- **Expected:** 200 (contract §2.2 lists both; the matrix has both rows; the admin offers both options).
- **Actual:** 400 *"PASSWORD_ONLY_WITHOUT_REGISTRATION is not available for a session: use EMAIL_ONLY, EMAIL_AND_PASSWORD or PASSWORD_ONLY"* (same for OPEN_PORTAL_PASSWORD_ONLY). It worked on 2 Dec (R35, test_16 passed).
- **Fix:** allow both types again, or, if the product dropped them, update the contract and remove the two options from the admin.

## SB2 — Wrong session password still registers the visitor
- **Steps:** session with Single Password (`PASSWORD_ONLY`), registration on. Register with a wrong session password.
- **Expected:** 403 and no user created.
- **Actual:** `POST atnd/api/v1/session/{id}/register` returns 200 and the user shows in `GET /session/{id}/users`.
- **Fix:** check the password against the session password before creating the user.

## SB3 — Email & password registration logs the visitor straight in
- **Steps:** session with Registration + Login, Email & Password. Register.
- **Expected (matrix, tester note):** registration only; then the visitor logs in.
- **Actual:** the register response carries a token, so the portal opens the session at once (contract §3.5 says this on purpose).
- **Fix:** product decision. If register should not grant access, stop returning a token for this type; the portal then sends the visitor to the login page.

## SP11 — Single-password registration works but shows "Something went wrong"
- **Steps:** session B (Single Password). Register with the right session password.
- **Expected:** a success message, then the login page (or the session).
- **Actual:** the API returns 200 and the user is created, but the page shows "Something went wrong, please try again" and stays on the register page. The password box is labelled just "Password*", not "Session password".
- **Cause:** `components/Theme/Shared/AuthScope/useSessionAuthOutcome.js:40-47`. A 200 with no token is treated as an error; for this type the backend returns no token.
- **Fix:** when the response has no token, show "Registration successful, please log in" and go to the session login page. Label the field "Session password".

## SP12 — "Log in instead" sends the visitor back to the register page
- **Steps:** register for session A (Email only). In a new browser, register again with the same email. Click "Log in instead".
- **Expected:** the visitor can get back into the session.
- **Actual:** the message "A user with this email address is already registered" is shown, but the button goes to `/login`, which sends the visitor straight back to `/register`. A returning visitor can't get in.
- **Cause:** `useSessionAuthOutcome.js:64-71` always offers the button; `GetSessionAccessRule.js:41` sets `canLogin` false for Email-only sessions without Login, and `SessionAccess/index.js:69-74` redirects back.
- **Fix:** allow login for Email-only sessions (the backend supports it, contract §2.2), or let a repeat registration grant access again; hide the button when login isn't possible.

## SP13 — Session page loads twice on entry
- **Steps:** register for session A, or open it with a grant. Watch the network.
- **Expected:** one request for each session API.
- **Actual:** `GET /session/{id}` ×2 after registering and ×3 on a direct open; `webcast-layout` ×2. The page visibly loads twice.
- **Cause:** `pages/[portalID]/session/[sessionId].js:42-71` declares `ThemeMemo` inside the render, so each re-render of the page (home page and branding loading) mounts the whole session view again.
- **Fix:** move the component out of the render function.

## SA13 — Session Invitees tab: no CSV upload, unstyled buttons, "undefined" in the list
- **Steps:** session C, Login + Invite only, one invitee. Open Registration Access › Invitees.
- **Expected:** the same tools as the portal Invite page.
- **Actual:**
  - There is no CSV upload: invitees can only be added one at a time (`SR/SessionInvitees.js:16-17`).
  - Download List and Send Invitations show as plain browser buttons. Their styles in `styles/components/inviteUser.scss` only apply under `.invite-user-root`.
  - The downloaded list has "undefined" in the Password column (`InviteUserTable.js:93-95`; session users have no password field). This was found in the code; the file itself was not downloaded.
- **Fix:** add the CSV dropzone to the session tab, using the session invitee API; apply the button styles there; leave the password empty.

## SA14 — Invite-only can be switched on for the login-only password types
- **Where:** `UserManagement/InviteOnly/InviteOnly.js:17-33`, `Login/Login.js:63-76`, `SR/helper.js:75-95`.
- **Actual:** nothing stops an admin from saving Invite only together with "Single Password and Email (no registration)" or "Password only (no email)". The matrix says both are login only with no invitees. "Password only" has no email, so no invitee can ever match.
- **Fix:** disable Invite only for these two types and reject the combination in `validateAccessRules`.
- **Note:** this can't be checked in the browser while SB1 makes the backend refuse these types.

**Code-review notes not filed (outside the tester notes):** opening the Invitees tab marks the session form as unsaved, because `invitees` sits in the compared slice (`useSessionAccessRules.js:52-55`); the "invitations sent" toast is shown for mail that is only queued; the session password input is `type='text'`.
