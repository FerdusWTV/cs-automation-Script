"""Add the session-level registration gap cases to TestRail (project 2).

Epic CONST-2308. Admin PR #980 (develop @4289f161) and portal PR #1104 (develop @6f00198c).
The first cases (suite 7 C1350-C1363, suite 8 C1374-C1393) left these open. Some defects
were only mapped to a nearby case (e.g. CONST-2356 on C1385), and some delivered tickets
(CONST-2322/2323/2324/2326) had no case at all.

  * Suite 7 (Admin Panel), section 323 'Functional' (session registration).
  * Suite 8 (Portal Panel), section 325 'Session-Level Registration'.

    python testrail_session_registration_cases.py --dry-run   # print, send nothing
    python testrail_session_registration_cases.py             # create the missing cases

Re-running skips any case whose exact title already exists in its section. Nothing is
ever edited or deleted. See SESSION_REGISTRATION_DEFECTS.md for the CONST-xxxx defects.
"""

import argparse

from testrail_upload import call, load_credentials

PROJECT_ID = 2
TEMPLATE_TEXT = 1
TYPE_FUNCTIONAL = 6
TYPE_REGRESSION = 9
TYPE_SECURITY = 10
PRIORITY_MEDIUM = 2
PRIORITY_HIGH = 3
PRIORITY_CRITICAL = 4


def p(*paragraphs):
    return "".join("<p>{}</p>".format(text) for text in paragraphs)


def case(title, pre, steps, expected, type_id=TYPE_FUNCTIONAL, priority=PRIORITY_MEDIUM,
         jira=None, automated=None):
    # Jira keys go in the text, not `refs`, like the other case scripts.
    pre_html = (p(*pre)
                + (p(f"Jira: {jira}. See PyTestBasics/SESSION_REGISTRATION_DEFECTS.md.") if jira else "")
                + (p(f"Automated by PyTestBasics/{automated}.") if automated else ""))
    return {
        "title": title,
        "type_id": type_id,
        "priority_id": priority,
        "custom_preconds": pre_html,
        "custom_steps": p(*steps),
        "custom_expected": p(*expected),
    }


ADMIN = ("Admin build from develop at 4289f161 (PR #980) or later. A portal of your own at "
         "Session registration level, with sessions created through the new-session wizard.")
PORTAL = ("A portal in SESSION registration mode with session A (registration, EMAIL_ONLY, "
          "custom field Company), session B (login, PASSWORD_ONLY) and session C (open).")
FRESH = "A fresh browser profile and an unused email address for every registration."
DEVTOOLS = "Browser DevTools open on the Network tab."

ADMIN_CASES = [
    case("Check a session's tab shows it as open after a Session-Portal-Session level round-trip",
         [ADMIN, "Session A has Registration and Login on, saved."],
         ["1. Registration page: switch the portal to Portal level and confirm.",
          "2. Switch it back to Session level and confirm.",
          "3. Open session A > Registration Access.",
          "4. In a private window, open session A on the attendee portal."],
         ["Step 3 shows session A's session-level registration as OFF (the backend turned the "
          "flag off and kept the rules), or a per-session toggle that is off.",
          "What the admin shows matches step 4: if the visitor can watch without registering, "
          "the admin must not show Registration ON."],
         TYPE_SECURITY, PRIORITY_CRITICAL, jira="CONST-2345",
         automated="10_session_registration_test.py::test_20_level_round_trip_flag"),
    case("Check saving is blocked when the session's registration fields failed to load",
         [ADMIN, "Session A has a saved custom field (Company).", DEVTOOLS],
         ["1. Block the request URL */additional-fields*.",
          "2. Open session A > Registration Access.",
          "3. Change any toggle and click Save.",
          "4. Unblock, reload and check the fields."],
         ["A load error is shown and Save is disabled until the fields load.",
          "After step 4 the Company field is still saved."],
         TYPE_REGRESSION, PRIORITY_HIGH, jira="CONST-2346",
         automated="10_session_registration_test.py::test_22_failed_field_load_then_save"),
    case("Check a password-type session cannot be saved without a password",
         [ADMIN, "A session that has never had a password."],
         ["1. Registration Access: turn Login on, pick Password only.",
          "2. Leave the password empty and click Save.",
          "3. Repeat with Open portal + password."],
         ["Save is blocked with a message asking for a session password.",
          "No access-rules PUT is sent."],
         TYPE_REGRESSION, PRIORITY_HIGH, jira="CONST-2347",
         automated="10_session_registration_test.py::test_23_password_only_without_password"),
    case("Check switching the registration level refreshes the other portal settings",
         [ADMIN, "Portal at Portal level with Registration Required on; a second portal with "
                 "session tracking on."],
         ["1. Registration page: switch to Session level and confirm. Do not reload.",
          "2. Change any portal option and Save; read registrationLevel from branding.",
          "3. On the session-tracking portal, switch to Session level from a session tab, "
          "then open Login."],
         ["After step 1 portal registration shows as off without a reload.",
          "Step 2 keeps the portal at SESSION.",
          "Step 3 shows the auth types that are valid now that session tracking is off."],
         TYPE_REGRESSION, PRIORITY_HIGH, jira="CONST-2348"),
    case("Check a portal access-rule save updates the level shown on the session tab",
         [ADMIN, "Portal at Session level with no gated sessions."],
         ["1. Registration: turn Registration Required on and Save (the backend moves the portal "
          "to PORTAL).",
          "2. Without reloading, open a session > Registration Access.",
          "3. Turn Registration on and Save."],
         ["Step 2 shows the portal-level notice, not the session configuration.",
          "If the admin goes on, step 3 shows the 'Switch this portal to session-level "
          "registration?' warning before anything is saved."],
         TYPE_REGRESSION, PRIORITY_HIGH, jira="CONST-2349",
         automated="10_session_registration_test.py::test_24_portal_save_then_session_tab"),
    case("Check turning every session option off keeps the stored rules",
         [ADMIN, "A session with Login on (Email and password) and Invite-only on, saved.", DEVTOOLS],
         ["1. Turn Registration, Login and Invite-only off. Save.",
          "2. Turn Login on again."],
         ["Step 1 sends PUT access-rules with sessionLevelRegistration: false, not DELETE.",
          "The session is open on the attendee portal.",
          "Step 2 restores the previous auth type and settings."],
         TYPE_REGRESSION, PRIORITY_MEDIUM, jira="CONST-2351",
         automated="10_session_registration_test.py::test_21_all_off_keeps_rules"),
    case("Check session load and save errors show a correct message",
         [ADMIN, DEVTOOLS],
         ["1. Make GET */access-rules return 500, open Registration Access and click Save.",
          "2. Cause a 409 on save and read the toast."],
         ["Step 1 shows a load error and Save is disabled; it does not say the settings "
          "belong to another session.",
          "Step 2's toast shows the backend's sentence, not 'Request failed with status code 409'."],
         TYPE_FUNCTIONAL, PRIORITY_MEDIUM, jira="CONST-2353"),
    case("Check the session registered-users list and removing a user",
         [ADMIN, "Session A has at least two registered visitors."],
         ["1. Open session A > Registration Access and find the registered users.",
          "2. Remove one user.",
          "3. As that visitor, reload session A on the attendee portal."],
         ["The session's registered users are listed with email and date.",
          "The removed user disappears from the list and loses access to session A."],
         TYPE_FUNCTIONAL, PRIORITY_MEDIUM, jira="CONST-2355"),
    case("Check the registered-users report filters and exports by session",
         [ADMIN, "Visitors registered for sessions A and B (CONST-2324)."],
         ["1. Metrics > registered users: filter by session A.",
          "2. Export the list."],
         ["Only session A's visitors are shown.",
          "The export has a Session column; a visitor registered for both sessions is counted "
          "once per session and not duplicated within one."],
         TYPE_FUNCTIONAL, PRIORITY_MEDIUM, jira="CONST-2324, CONST-2355"),
    case("Check session-scoped domain and IP restrictions and special access tokens",
         [ADMIN, "Session A requires registration (CONST-2323)."],
         ["1. Access Management for session A: allow only the domain example.org; save.",
          "2. On the portal, register for A with an @example.com email.",
          "3. Add an IP allowlist that excludes your IP; open A.",
          "4. Create a special access token for A and open the session with it."],
         ["Step 2 is rejected with the domain message; other sessions are not affected.",
          "Step 3 is blocked for A only.",
          "Step 4 lets the visitor into A without registering, and into no other gated session."],
         TYPE_SECURITY, PRIORITY_HIGH, jira="CONST-2323"),
    case("Check Live Registration approvals for a session in SESSION mode",
         [ADMIN, "Session A has registration with approval (Live Registration) on (CONST-2322)."],
         ["1. On the portal, register for A.",
          "2. In the admin, open A's Live Registration list; approve the visitor.",
          "3. Register a second visitor and reject them."],
         ["The visitor shows as pending in A's list only, not in the portal-level list.",
          "After approval the visitor can watch A; the rejected visitor cannot."],
         TYPE_FUNCTIONAL, PRIORITY_HIGH, jira="CONST-2322"),
]

PORTAL_CASES = [
    case("Check opening a custom page keeps the visitor's session access",
         [PORTAL, "The portal has a custom page.", FRESH],
         ["1. Register for session A; it plays.",
          "2. Click the custom page tab.",
          "3. Go back to Sessions and open session A."],
         ["Session A plays without asking to register again.",
          "The access-token cookie still carries session A's grant and the visitor id is unchanged."],
         TYPE_REGRESSION, PRIORITY_HIGH, jira="CONST-2356",
         automated="10_session_registration_test.py::test_12_custom_page_keeps_session_grant"),
    case("Check the session register page renders once while its fields load",
         [PORTAL, "DevTools: network throttled to Slow 3G; React DevTools Profiler recording."],
         ["1. Open /<portalID>/session/<A>/register.",
          "2. Wait until the form is shown; stop the profiler.",
          "3. Repeat in the Material and Modern themes."],
         ["A loading state, then the form; a handful of renders, not thousands.",
          "No 'Maximum update depth exceeded' warning; CPU stays normal."],
         TYPE_REGRESSION, PRIORITY_HIGH, jira="CONST-2357",
         automated="10_session_registration_test.py::test_13_register_page_render_loop"),
    case("Check a session grant does not open another gated session",
         [PORTAL, FRESH],
         ["1. Register for session A; it plays.",
          "2. Open session B directly by URL.",
          "3. Call GET /session_management/api/v1/session/<B> with the visitor's token."],
         ["Step 2 sends the visitor to B's login page; B does not play.",
          "Step 3 returns 403 and the portal handles it with one redirect (CONST-2326)."],
         TYPE_SECURITY, PRIORITY_HIGH),
    case("Check logging in to a session with the session password",
         [PORTAL, "The session B password is known.", FRESH],
         ["1. Open session B; the login page is shown.",
          "2. Enter a wrong password; then the right one."],
         ["The wrong password shows an error and B stays locked.",
          "The right password opens B; A stays locked."],
         TYPE_FUNCTIONAL, PRIORITY_HIGH),
    case("Check session forgot-password and reset-password show a success message",
         [PORTAL, "A session with EMAIL_AND_PASSWORD and a registered visitor."],
         ["1. Session login > Forgot password; submit the registered email.",
          "2. Open the reset link from the mail; set a new password.",
          "3. Repeat in the Material and Modern themes."],
         ["Step 1 shows 'A new password has been emailed to you'.",
          "Step 2 shows 'Your password has been changed' and the visitor can log in with it."],
         TYPE_FUNCTIONAL, PRIORITY_MEDIUM, jira="CONST-2362"),
    case("Check a failed token refresh on a session access page keeps the visitor id",
         [PORTAL, DEVTOOLS],
         ["1. Open /<portalID>/session/<A>/register; note the visitor id cookie.",
          "2. Corrupt the refresh-token cookie and expire the access token.",
          "3. Submit the form, then repeat on the forgot-password and reset-password pages."],
         ["The visitor id cookie is unchanged after the failed refresh."],
         TYPE_REGRESSION, PRIORITY_MEDIUM, jira="CONST-2364"),
    case("Check session access pages are blocked for a non-allowlisted IP",
         [PORTAL, "The portal has an IP allowlist that excludes the tester's IP."],
         ["1. Open /<portalID>/session/<A>/register, /login, /forgot-password.",
          "2. Then open /<portalID>/home."],
         ["Every page shows the IP-restricted page; no access-token cookie is issued."],
         TYPE_SECURITY, PRIORITY_MEDIUM, jira="CONST-2365"),
    case("Check a 403 not reflected in the sessions list does not cause a redirect loop",
         [PORTAL, FRESH],
         ["1. Tab 1: register for session A and watch it.",
          "2. Tab 2: log in to session B.",
          "3. Tab 1: reload."],
         ["At most one redirect to A's access page, then it stops; the browser does not bounce "
          "between the session and its access page."],
         TYPE_REGRESSION, PRIORITY_MEDIUM, jira="CONST-2359"),
]

# ---- Added 7 Dec 2026: tester notes (images/bug image.jpg) + registration matrix ----
# Matrix (images/registration matrix.png): "No Reg Single Password" = PASSWORD_ONLY_WITHOUT_REGISTRATION,
# "Password only [new]" = OPEN_PORTAL_PASSWORD_ONLY; "Single Password" = PASSWORD_ONLY.
SCRATCH = "Scratch session C reconfigured through PUT /session/{id}/access-rules; session password set."
AUTO = "10_session_registration_test.py"

ADMIN_CASES += [
    case("Check the session Invitees tab offers CSV upload and styled Download List and Send Invitations buttons",
         [ADMIN, "Session C: Login Required, Email & Password, Invite only on, saved, with one invitee."],
         ["1. Open session C > Registration Access > Invitees.",
          "2. Look for the CSV upload area.",
          "3. Look at the Download List and Send Invitations buttons.",
          "4. Click Download List and open the file."],
         ["A CSV upload area is shown, as on the portal Invite page.",
          "Both buttons have the same styling as on the portal Invite page.",
          "The downloaded list has no 'undefined' values."],
         TYPE_FUNCTIONAL, PRIORITY_MEDIUM, automated=AUTO),
    case("Check invite-only cannot be combined with the No-registration or Password-only login types",
         [ADMIN, "Session C, Login Required on."],
         ["1. Choose 'Login via Single Password and Email (no registration required)'.",
          "2. Turn Invite only on and Save.",
          "3. Repeat with 'Login via Password only (no email required)'."],
         ["Invite only is disabled for these two types, or the save is refused with a clear message "
          "(registration matrix: both are login-only, with no invitees)."],
         TYPE_FUNCTIONAL, PRIORITY_MEDIUM, automated=AUTO),
    case("Check the session Login options offer every login type of the registration matrix",
         [ADMIN, "Session C, Login Required on."],
         ["1. Open session C > Registration Access and look at the login type options."],
         ["Email only, Email and Password, Single Password, Single Password and Email (no registration) "
          "and Password only (no email) are all offered."],
         TYPE_FUNCTIONAL, PRIORITY_MEDIUM, automated=AUTO),
]

PORTAL_CASES += [
    case("Check a Password-only session (no email) opens with just the session password",
         [PORTAL, SCRATCH, "Session C: Login Required, 'Password only (no email)' (OPEN_PORTAL_PASSWORD_ONLY).", FRESH],
         ["1. Open session C: you land on its login page.",
          "2. Open /session/<C>/register.",
          "3. Log in with a wrong password, then with the right one.",
          "4. Open gated session A."],
         ["Only a password box is shown: no email, no name fields, no register page.",
          "A wrong password shows a clear error and stays on the login page.",
          "The right password opens C. A stays locked."],
         TYPE_FUNCTIONAL, PRIORITY_HIGH, automated=AUTO),
    case("Check a No-registration single-password session shows only a login page with email and session password",
         [PORTAL, SCRATCH, "Session C: Login Required, 'Single Password and Email (no registration)'.", FRESH],
         ["1. Open session C, then /session/<C>/register.",
          "2. Log in with a new email and the session password."],
         ["No register page: both URLs show the login page with email and password only.",
          "The login opens C with no error page."],
         TYPE_FUNCTIONAL, PRIORITY_HIGH, automated=AUTO),
    case("Check an invite-only Email and Password or Single Password session opens on the login page",
         [PORTAL, SCRATCH, "Session C: Login Required, Invite only, Email & Password (then Single Password).", FRESH],
         ["1. Open session C as a visitor who is not logged in."],
         ["The login page opens. There is no register form (registration matrix: invitee rows are login only)."],
         TYPE_FUNCTIONAL, PRIORITY_HIGH, automated=AUTO),
    case("Check registering again with an already registered email shows a clear message and a way back in",
         [PORTAL, FRESH],
         ["1. Register for session A with an email.",
          "2. In a new browser, register for A again with the same email.",
          "3. Use the button the message offers."],
         ["A clear, friendly message says the email is already registered.",
          "The offered action gets the visitor into session A; it does not bounce back to the register page."],
         TYPE_FUNCTIONAL, PRIORITY_HIGH, automated=AUTO),
    case("Check Email and Password registration asks the visitor to log in before entering the session",
         [PORTAL, SCRATCH, "Session C: Registration + Login Required, Email & Password.", FRESH],
         ["1. Register for C with an email and a password.",
          "2. In a new browser, log in to C with that email and password."],
         ["After registering, the visitor is asked to log in (registration matrix: Login = Yes).",
          "The login opens C. No 'page does not exist' page."],
         TYPE_FUNCTIONAL, PRIORITY_MEDIUM, automated=AUTO),
    case("Check single-password registration and login give clear messages and no error page",
         [PORTAL, "Session B: Registration + Login Required, Single Password (PASSWORD_ONLY), session password set.", FRESH],
         ["1. Open B's register page and look at the password field.",
          "2. Register with a wrong session password.",
          "3. Register with the right session password.",
          "4. In a new browser, log in to B with that email and the session password."],
         ["The field is labelled as the session password and is required.",
          "A wrong session password gives a clear, friendly error (not a raw server message).",
          "Registration and login open B. No 'page does not exist' page."],
         TYPE_FUNCTIONAL, PRIORITY_HIGH, automated=AUTO),
    case("Check the session page loads only once when a visitor enters a session",
         [PORTAL, FRESH, DEVTOOLS],
         ["1. Register for session A; it opens.",
          "2. Count the session and webcast-layout requests while the page loads."],
         ["Each request is made once; the page does not visibly load twice."],
         TYPE_FUNCTIONAL, PRIORITY_MEDIUM, automated=AUTO),
]

TARGETS = [
    # (suite, section id, label, cases)
    (7, 323, "Admin Panel / session registration 'Functional'", ADMIN_CASES),
    (8, 325, "Portal Panel / Registration / 'Session-Level Registration'", PORTAL_CASES),
]


def existing_titles(url, user, key, suite_id, section_id):
    data = call(url, user, key,
                f"get_cases/{PROJECT_ID}&suite_id={suite_id}&section_id={section_id}")
    cases = data.get("cases", data) if isinstance(data, dict) else data
    return {c["title"]: c["id"] for c in cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="Print what would be created and send nothing.")
    args = parser.parse_args()

    for suite, section, label, cases in TARGETS:
        print(f"\nSuite {suite}, section {section} ({label}): {len(cases)} case(s)")
        for c in cases:
            print(f"  - {c['title']}")
    if args.dry_run:
        print("\n--dry-run: nothing was sent to TestRail.")
        return

    url, user, key = load_credentials()
    for suite, section, label, cases in TARGETS:
        print(f"\nSuite {suite}, section {section}")
        already = existing_titles(url, user, key, suite, section)
        for c in cases:
            if c["title"] in already:
                print(f"  skip (exists) C{already[c['title']]}  {c['title']}")
                continue
            result = call(url, user, key, f"add_case/{section}", {"template_id": TEMPLATE_TEXT, **c})
            print(f"  C{result['id']}  {c['title']}")


if __name__ == "__main__":
    main()
