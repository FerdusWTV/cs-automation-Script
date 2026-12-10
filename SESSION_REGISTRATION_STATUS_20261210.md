# Session-Level Registration: status, 10 Dec 2026 (round 5)

Epic **[CONST-2308](https://mediafrontier.atlassian.net/browse/CONST-2308)**. The work tested here: admin `wtv.sharestudio2.0` develop `442fb6be` (PR #982) and portal `wtv.sharestudio-portal` develop `d2479b31` (PR #1111). Environment: dev, using the suite's own portal "Automated Session Reg Portal" `6b0efc2bf59323690e73168b`.

**Verdict:** not ready to release. Two High bugs are open: CONST-2454 (visitor can never get in) and CONST-2455 (backend wipes session rules).

---

## 1. Done today

- Full browser run of `10_session_registration_test.py` on dev: 13 failed, 26 passed, 2 skipped.
- New tests test_43–48; test_13, test_35 and test_36 updated.
- Code review of the whole feature, admin and portal (two independent reviewers, then re-traced by hand).
- Jira: duplicate check, then **13 new bugs, CONST-2454 to 2466**, under CONST-2308.
- Retest comments on the existing tickets. CONST-2349 is **Done**; CONST-2332 is **Cancelled** (by design).
- TestRail: new cases C1521–C1532; C1420 and C1421 updated; runs R44–R50 with reports in `testrail_reports/`.
- `SESSION_REGISTRATION_DEFECTS.md` (round 5 section), the feature-qa skill and my memory notes are updated.

### TestRail runs

| Run | What | Result |
|---|---|---|
| [R44](https://ferdus.testrail.io/index.php?/runs/view/44) | Admin (S7), full `10_` | 9 passed, 11 failed, 3 blocked |
| [R45](https://ferdus.testrail.io/index.php?/runs/view/45) | Portal (S8), full `10_` | 15 passed, 7 failed, 1 blocked |
| [R46](https://ferdus.testrail.io/index.php?/runs/view/46) | Admin, tests 43–47 | 1 passed, 2 failed |
| [R47](https://ferdus.testrail.io/index.php?/runs/view/47) | Portal, tests 43–47 | 1 passed, 1 failed |
| [R48](https://ferdus.testrail.io/index.php?/runs/view/48) | Re-run of the loop test (test_13) plus the round-trip check (test_48) | loop test blocked, round-trip check failed |
| [R49](https://ferdus.testrail.io/index.php?/runs/view/49) | Admin code review (not executed in a browser) | 7 failed |
| [R50](https://ferdus.testrail.io/index.php?/runs/view/50) | Portal code review (not executed in a browser) | 3 failed |

### New Jira bugs

| Key | Bug | Priority | How it was found |
|---|---|---|---|
| [CONST-2454](https://mediafrontier.atlassian.net/browse/CONST-2454) | With Login Required off, the session login page bounces to register, so the visitor can never get in. "Log in instead" (SP12) has the same cause. | High | Browser |
| [CONST-2455](https://mediafrontier.atlassian.net/browse/CONST-2455) | BE': switching to Whole Portal and back wipes every session's registration and login settings | High | API check on dev |
| [CONST-2456](https://mediafrontier.atlassian.net/browse/CONST-2456) | The session invitee download writes "undefined" as the password; no CSV upload | Medium | Browser |
| [CONST-2457](https://mediafrontier.atlassian.net/browse/CONST-2457) | Invite-only session with no invitees: no "nobody can join" advisory | Low | Browser |
| [CONST-2458](https://mediafrontier.atlassian.net/browse/CONST-2458) | Admin field named "Password" shown in clear text and used as the account password (NP2) | Medium | Browser |
| [CONST-2459](https://mediafrontier.atlassian.net/browse/CONST-2459) | IP and email-domain restriction can't be edited at Each Session | Medium | Code review |
| [CONST-2460](https://mediafrontier.atlassian.net/browse/CONST-2460) | Access Level confirm dialogs don't say what gets turned off | Medium | Code review |
| [CONST-2461](https://mediafrontier.atlassian.net/browse/CONST-2461) | Editing a session invitee's email can't work | Medium | Code review |
| [CONST-2462](https://mediafrontier.atlassian.net/browse/CONST-2462) | Saved single-password session reopens with a red password error; password typed in clear text | Low | Code review |
| [CONST-2463](https://mediafrontier.atlassian.net/browse/CONST-2463) | Settings can be changed while loading; the Invitees tab follows the unsaved invite-only switch | Low | Code review |
| [CONST-2464](https://mediafrontier.atlassian.net/browse/CONST-2464) | Accessibility: the session-level switch has no name; the session form links don't work with the keyboard | Low | Code review |
| [CONST-2465](https://mediafrontier.atlassian.net/browse/CONST-2465) | Portal with one gated session: "Back to sessions" loops back to the gate | Low | Code review |
| [CONST-2466](https://mediafrontier.atlassian.net/browse/CONST-2466) | Session sign-ins record no IP and no visit duration | Low | Code review |

### Fixed and confirmed in the browser
- CONST-2366 (other-language fields lost on save): C1359 passed.
- CONST-2348 (stale settings after a level switch): C1397 passed.
- CONST-2349 (portal save flips the level back): C1398 passed. **Done.**
- SP11 ("Something went wrong" after registering) and SB3 (logged straight in after registering): fixed by the portal's new flow, d173a854.
- The "null" background image request (cc30b01f): C1522 passed.

### Decisions
- **Email and Password registration:** the visitor waits for the emailed password, then logs in. This is by design (your answer on 10 Dec). When a test needs that emailed password, I'll ask you for it.
- **By design since 8 Dec:** session registration asks for no password; sessions don't offer the two no-registration login types. CONST-2332 was cancelled for this reason.

---

## 2. Still open

1. **Move two tickets to Done.** The permission check stopped me from moving **CONST-2366** and **CONST-2348**. Both passed the retest and have their evidence comment. Move them yourself, or allow the Jira transition tool.
2. **File SP13.** The session page still loads twice on a direct open (C1422 failed in R45). There is no Jira ticket yet; the 7 Dec draft was never filed.
3. **Check the 8 code-review bugs (CONST-2459 to 2466) in a browser**, then swap `needs-browser-verification` for `browser-verified`, or cancel any false positives.
4. **Five "possible" findings are not filed.** They need a browser or backend check first:
   - PX1: an expired token is sent on session register/login, so the visitor gets a new id;
   - PX2: the server writes cookies that last 1 day, the client 30 days;
   - AX7: removing the last field of a language drops that language from the save;
   - AX8: session tooltips reuse the portal's "users will be deleted" text;
   - AX10: the portal single-password save is not awaited and races the branding reload.
5. **Not tested in the browser yet:**
   - **Blocked:** C1402–C1404 need Metrics, IP/domain and Live Registration setup on the dev portal; C1411 needs an IP-restricted portal.
   - **Can't be exercised:** CONST-2357 (re-render loop). Dev now sends the fields with the session settings, so the code path never runs. The bug is still in the code, and the ticket stays open.
   - **Kept open, though the test passes:** CONST-2345. Its test passes only because of CONST-2455.
   - **Never automated:** C1376 and C1389–C1392 (languages, themes, domain rules); they need a second language and the other themes on the dev portal.
6. **Documents not updated this round:** `SESSION_REGISTRATION_TESTING.md` and `SESSION_REGISTRATION_JIRA_AUDIT.md`.
7. **Committed on 11 Dec** to branch `fix/org-search-and-branding` (not pushed): `1ccef60` portal-level registration retest plus the shared Access Level helpers, and `608523e` session registration rounds 3–5. The Speakers and Agenda files are still uncommitted.

---

## 3. Files changed today (committed in 608523e)

- `10_session_registration_test.py`: tests 43–48 new; tests 13, 35 and 36 updated.
- `testrail_session_registration_updates_20261210.py`: C1521 and C1522 created; C1420 and C1421 updated.
- `testrail_session_registration_round5_20261210.py`: C1523–C1532 created, Jira keys attached to runs R44–R47, code-review runs R49 and R50 posted.
- `session_registration_round5_cases.json`: the new case ids.
- `SESSION_REGISTRATION_DEFECTS.md`: the round 5 section.
- `.claude/skills/feature-qa/SKILL.md`: round 5 notes and the Email and Password decision.
- `testrail_reports/run44`–`run50` (`.html` / `.md`).

## 4. How to rerun

```
HEADLESS=1 ./venv/Scripts/python -m pytest -v -s 10_session_registration_test.py --env=dev
```
The full run takes about 19 minutes on dev and publishes its own TestRail runs. For a subset, always include the setup tests: `-k "test_01 or test_02 or test_03 or test_04 or test_05 or test_43 ..."`.
