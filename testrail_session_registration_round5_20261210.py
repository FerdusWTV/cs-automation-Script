"""Session-level registration, round 5 (10 Dec 2026): cases for the bugs filed that day, Jira keys on
the automated runs R44-R47, and code-review runs for findings not executed in a browser.

    python testrail_session_registration_round5_20261210.py --dry-run
    python testrail_session_registration_round5_20261210.py

New cases are skipped when the title already exists in the section; ids are printed and written to
session_registration_round5_cases.json. Nothing is edited or deleted.
"""

import argparse
import json

from testrail_upload import call, load_credentials, upload

S7, S8 = 323, 325
FUNC, SECURITY, ACCESS = 6, 10, 6
LOW, MED, HIGH = 1, 2, 3
ADMIN = "Admin build from develop at 442fb6be (PR #982) or later. Portal at Session level (Each Session)."
PORTAL = "Portal build from develop at d2479b31 (PR #1111) or later. Portal at Session level."
CR_ADMIN = "Code review at wtv.sharestudio2.0 develop 442fb6be, not executed in a browser."
CR_PORTAL = "Code review at wtv.sharestudio-portal develop d2479b31, not executed in a browser."


def p(*xs):
    return "".join(f"<p>{x}</p>" for x in xs)


# key -> (section, title, priority, pre, steps, expected, jira)
NEW = {
    "SB4": (S7, "Check a session's access rules are kept across a Whole Portal round trip", HIGH,
            [ADMIN, "Session A: Registration Required on, Email only.", "Jira: CONST-2455.",
             "Automated by PyTestBasics/10_session_registration_test.py (test_48, API)."],
            ["1. Access Level: Whole Portal, confirm.", "2. Access Level: Each Session, confirm.",
             "3. Open session A's Registration Access tab (and GET its access-rules)."],
            ["A's Registration Required and login type are kept (contract 2.1: 'their rules stay stored'); "
             "only the session-level flag was off while at Whole Portal."], "CONST-2455"),
    "AX1": (S7, "Check IP and email-domain restrictions stay editable at Each Session", MED,
            [ADMIN, "Jira: CONST-2459."],
            ["1. Sidebar > Registration > Access Management.", "2. Change the email-domain list. Save."],
            ["Access Management opens with the IP and domain restriction tables (contract 2.1); portal Login and "
             "Session Tracking parts are hidden; the save writes only the IP/domain tables."], "CONST-2459"),
    "AX2": (S7, "Check the Access Level confirm dialogs warn what each switch turns off", MED,
            [ADMIN.replace(" Portal at Session level (Each Session).", ""),
             "A portal with registered users, and one whose sessions use session registration.", "Jira: CONST-2460."],
            ["1. Choose Each Session on the portal with users.", "2. Choose Whole Portal on the portal with gated "
             "sessions.", "3. Use the session tab's Session-level Configuration switch on a Whole Portal portal."],
            ["Each dialog states the consequences (contract 2.1/2.2): portal login stops working; every session's "
             "session-level registration is turned off; portal registration, live registration, SSO, session "
             "tracking and the custom event are turned off."], "CONST-2460"),
    "AX3": (S7, "Check a session invitee's email cannot be silently 'edited'", MED,
            [ADMIN, "Session with invite-only on and one invitee.", "Jira: CONST-2461."],
            ["1. Invitees > Edit: change the email. Update.", "2. Reload the list."],
            ["The email is read-only at session scope with a note (delete and re-add), or the change really "
             "applies. Never a success toast with the old email still listed."], "CONST-2461"),
    "AX5": (S7, "Check a saved single-password session reopens without a password error and masks the password",
            LOW, [ADMIN, "Session saved with Login via Single Password and a password.", "Jira: CONST-2462."],
            ["1. Reload and open the session's Registration Access tab.", "2. Type a new password."],
            ["No 'Enter Minimum 4 digit's Password' error on the blank field; a hint says blank keeps the current "
             "password. The typed password is masked."], "CONST-2462"),
    "AX4": (S7, "Check session access controls are locked while the rules load and Invitees follows the saved "
                "invite-only state", LOW,
            [ADMIN, "Network throttled (DevTools Slow 3G).", "Jira: CONST-2463."],
            ["1. Open an open session's tab; try to switch Registration Required on before the rules load.",
             "2. On a saved non-invite-only session, switch invite-only on without saving and open Invitees."],
            ["Controls are disabled until loaded.", "Invitees stays locked (with the reason shown) until "
             "invite-only is saved."], "CONST-2463"),
    "AX9": (S7, "Check the Session-level Configuration switch has an accessible name and is disabled while saving",
            LOW, [ADMIN.replace("Each Session", "Whole Portal"), "Screen reader (NVDA) on.", "Jira: CONST-2464."],
            ["1. Open a session's Registration Access tab and focus the switch.", "2. Click it twice quickly."],
            ["Announced as 'Session-level Configuration, switch'. Disabled while the level request runs; one PUT."],
            "CONST-2464"),
    "PX5": (S8, "Check the session login and register links work with the keyboard", LOW,
            [PORTAL, "Session with Registration + Login Required, Email and Password.", "Jira: CONST-2464."],
            ["1. On the session register and login pages, Tab through the form in each theme."],
            ["'Already registered?', 'Not registered?' and 'Forgot password?' get focus and open with Enter; inputs "
             "have labels."], "CONST-2464"),
    "PX4": (S8, "Check 'Back to sessions' on the gate of a single gated session does not loop back", LOW,
            [PORTAL, "Exactly one live session, gated (or onlySessionPortal with a gated first session).",
             "Jira: CONST-2465."],
            ["1. Open /<portalID>/session (it opens the gate).", "2. Click 'Back to sessions'; then browser Back."],
            ["The session list with the locked card is shown; the visitor is not sent back to the gate."],
            "CONST-2465"),
    "PX3": (S8, "Check a session sign-in records the device with the IP and a visit duration", LOW,
            [PORTAL, "DevTools open on the Network tab.", "Jira: CONST-2466."],
            ["1. Register on an Email only session.", "2. Close the tab."],
            ["A DEVICE_INFO call carries the visitor's IP; VISIT_DURATION is sent on unload."], "CONST-2466"),
}

# Jira keys for failing results of the automated runs (re-posted with the key).
RUN_DEFECTS = [
    (47, 1521, 5, "CONST-2454", "Browser, dev: /register -> /login -> /register for E&P and Single Password with "
                                "Login Required off."),
    (45, 1419, 5, "CONST-2454", "Browser, dev: 'Log in instead' lands on /register (same cause as C1521)."),
    (45, 1504, 5, "CONST-2458", "Browser, dev: the admin's Password field renders as type=text."),
    (44, 1413, 5, "CONST-2456", "Browser, dev: no CSV upload on the session Invitees tab."),
    (46, 1413, 5, "CONST-2456", "Browser, dev: Download List writes 'undefined' in the Password column."),
    (46, 1363, 5, "CONST-2457", "Browser, dev: no 'nobody will be able to join' advisory."),
    (44, 1394, 4, "CONST-2345, CONST-2455",
     "Retest: passes only because the backend wiped A's rules on the round trip (CONST-2455); the admin still "
     "never reads sessionLevelRegistration (CONST-2345)."),
    (45, 1406, 4, "CONST-2357",
     "Retest: the fields came inline with the rules, so no field request was pending and the loop path was "
     "not exercised. Still present in code (useSessionAccess.js fields: inline || fetched || [])."),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    url, user, key = load_credentials()

    ids = {}
    for qa, (section, title, prio, pre, steps, expected, jira) in NEW.items():
        suite = 7 if section == S7 else 8
        cases = call(url, user, key, f"get_cases/2&suite_id={suite}&section_id={section}")
        cases = cases.get("cases", cases) if isinstance(cases, dict) else cases
        hit = [c for c in cases if c["title"] == title]
        if hit:
            ids[qa] = hit[0]["id"]
            print(f"skip (exists) C{ids[qa]} {title}")
            continue
        print(f"NEW S{suite}/{section} [{qa}] {title}")
        if not args.dry_run:
            res = call(url, user, key, f"add_case/{section}", {
                "template_id": 1, "title": title, "type_id": FUNC, "priority_id": prio,
                "custom_preconds": p(*pre), "custom_steps": p(*steps), "custom_expected": p(*expected)})
            ids[qa] = res["id"]
            print(f"   created C{res['id']}")

    for run, case, status, defects, comment in RUN_DEFECTS:
        print(f"R{run} C{case} status {status} defects {defects}")
        if not args.dry_run:
            call(url, user, key, f"add_result_for_case/{run}/{case}",
                 {"status_id": status, "defects": defects, "comment": comment})

    if args.dry_run:
        print("--dry-run: nothing sent.")
        return
    json.dump(ids, open("session_registration_round5_cases.json", "w"), indent=1)

    # Code-review runs (and the API-verified SB4) for the new cases.
    results = {7: [], 8: []}
    for qa, (section, _t, _p, _pre, _s, _e, jira) in NEW.items():
        suite = 7 if section == S7 else 8
        how = ("API check on dev 10 Dec (test_48): registrationRequired true -> false after the round trip."
               if qa == "SB4" else (CR_ADMIN if suite == 7 else CR_PORTAL))
        results[suite].append({"case_id": ids[qa], "status_id": 5, "defects": jira,
                               "comment": f"{how} QA id {qa}."})
    for suite, rs in results.items():
        run = upload(rs, f"Session registration code review, admin 442fb6be / portal d2479b31, 2026-12-10 (S{suite})",
                     suite_id=suite, comment="Session-level registration round 5")
        print(f"code-review run R{run['id']} (S{suite}): {len(rs)} results")


if __name__ == "__main__":
    main()
