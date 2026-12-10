"""Update the session-level registration cases for the 8 Dec 2026 fixes, and add the new ones.

Epic CONST-2308. Fixes under test:
  * admin PR #981 (develop 847c9532 / 5de45d6e): "Access Level" radio (Whole Portal / Each Session),
    title-only confirm, session switch renamed "Session-level Configuration", nothing written at
    Each Session, Invite Attendees / Access Management disabled in the sidebar, invite-only forces
    an identity login type, the two no-registration login types are portal-only;
  * portal PR #1109 (develop b114fd28): session registration never adds a password field
    (329d5d54, 990e098c), the caret stays in a registration field (6fd23836), pages no longer
    remount their theme (10264e53, 3a3b4847, c44c1b0c, 589461c1).

User decisions (8 Dec): the no-registration types being portal-only (SB1), registration asking for
no password (CONST-2332) and PASSWORD_ONLY registration not checking the session password (SB2)
are by design.

    python testrail_session_registration_updates_20261208.py --dry-run   # show the changes, send nothing
    python testrail_session_registration_updates_20261208.py             # update + add

Updates only the fields listed below (title / preconditions / steps / expected) of the named cases.
New cases are skipped when a case with the same title already exists in the section. Nothing is
deleted.
"""

import argparse
import re

from testrail_upload import call, load_credentials

SECTION_ADMIN = 323    # suite 7 > sessions > Registration Access > Functional
SECTION_PORTAL = 325   # suite 8 > Registration > Session-Level Registration
TYPE_FUNCTIONAL = 6
TYPE_SECURITY = 10
PRIORITY_MEDIUM = 2
PRIORITY_HIGH = 3

ADMIN_BUILD = "Admin build from develop at 847c9532 (PR #981) or later."
PORTAL_BUILD = "Portal build from develop at b114fd28 (PR #1109) or later."
PORTAL = ("A portal in SESSION registration mode with session A (registration, EMAIL_ONLY, custom field "
          "Company), session B (login, PASSWORD_ONLY, session password set) and session C (open).")
FRESH = "A fresh browser profile and an unused email address for every registration."
AUTO = "Automated by PyTestBasics/10_session_registration_test.py."


def p(*paragraphs):
    return "".join("<p>{}</p>".format(t) for t in paragraphs)


def fields(title=None, pre=None, steps=None, expected=None):
    out = {}
    if title:
        out["title"] = title
    if pre:
        out["custom_preconds"] = p(*pre)
    if steps:
        out["custom_steps"] = p(*steps)
    if expected:
        out["custom_expected"] = p(*expected)
    return out


UPDATES = {
    1352: fields(
        pre=[ADMIN_BUILD, "A session created through the new-session wizard. The portal is at Whole Portal "
             "(Access Level).", "Automated by PyTestBasics/09_admin_registration_test.py (test_64)."],
        expected=["An info box 'This portal registers visitors once for the whole portal' and a "
                  "'Session-level Configuration' switch (off, subtitle 'Turn this on to configure access rules "
                  "separately for each session.') are shown; no registration settings and no Save button."]),
    1380: fields(
        title="Check EMAIL_AND_PASSWORD session registration asks for no password",
        pre=[PORTAL_BUILD, PORTAL, "Session C: Registration + Login Required, Email and Password; no password "
             "field in its registration form.", FRESH, "DevTools open on the Network tab.", AUTO + " (test_17)"],
        steps=["1. Open /&lt;portalID&gt;/session/&lt;C&gt;/register.",
               "2. Fill the identity fields and register."],
        expected=["No password field is shown (portal 990e098c: registration never adds one).",
                  "The register request has no password key; registration succeeds and the backend emails a "
                  "password (contract 2.2)."]),
    1397: fields(
        pre=[ADMIN_BUILD, "Portal at Whole Portal with Registration Required on; a second portal with session "
             "tracking on.", "Jira: CONST-2348.", AUTO + " (test_26)"],
        steps=["1. Registration Access > Access Level: choose 'Each Session' and confirm "
               "'Switch to session level'. Do not reload.",
               "2. Click the page button (now 'Next'); read registrationLevel from branding.",
               "3. On the session-tracking portal, switch a session to session-level configuration, then open Login."],
        expected=["After step 1 the radio shows Each Session and the portal Registration section is hidden "
                  "without a reload.",
                  "Step 2 writes nothing and keeps the portal at SESSION.",
                  "Step 3 shows the login types that are valid now that session tracking is off."]),
    1398: fields(
        title="Check the Registration Access page writes nothing at Each Session and keeps the session level",
        pre=[ADMIN_BUILD, "Portal at Each Session (Access Level) with sessions A/B gated.",
             "Jira: CONST-2349.", "DevTools open on the Network tab.", AUTO + " (test_24)"],
        steps=["1. Open Registration Access.", "2. Click the page button.",
               "3. Without reloading, open a session > Registration Access."],
        expected=["Step 1: the radio shows Each Session, the portal Registration section is hidden and the button "
                  "reads 'Next' (not 'Save & Next').",
                  "Step 2: no branding or access-rules PUT is sent and registrationLevel stays SESSION.",
                  "Step 3: the session tab shows its own configuration, not the portal-level notice."]),
    1408: fields(
        pre=[PORTAL_BUILD, PORTAL, "Session B: Registration + Login Required, Single Password (PASSWORD_ONLY). "
             "The session B password is known.", FRESH, AUTO + " (test_16)"],
        steps=["1. Register for B with a new email (no password is asked).",
               "2. In a fresh browser open B: the login page is shown.",
               "3. Log in with that email and a wrong password; then with the session password.",
               "4. Open gated session A."],
        expected=["B stays locked until the login.",
                  "The wrong password shows an error and stays on the login page.",
                  "The session password opens B; A stays locked."]),
    1414: fields(
        title="Check a session cannot combine invite-only with the No-registration or Password-only login types",
        pre=[ADMIN_BUILD, "Session C at session level, Login Required and Invite only on.", AUTO + " (test_39)"],
        steps=["1. Look at the login types offered on C's Registration Access tab.",
               "2. Try to save C's access rules with invited=true and PASSWORD_ONLY_WITHOUT_REGISTRATION, then "
               "OPEN_PORTAL_PASSWORD_ONLY (PUT /session/{id}/access-rules)."],
        expected=["Neither type is offered (both are portal-only since PR #981).",
                  "Both saves are refused with 400 '... is not available for a session'."]),
    1415: fields(
        title="Check the session Login options offer the three identity login types only",
        pre=[ADMIN_BUILD, "Session C, Login Required on.", AUTO + " (test_38)"],
        steps=["1. Open session C > Registration Access and look at the login type options."],
        expected=["Email only, Email and Password and Single Password are offered.",
                  "'Single Password and Email (no registration required)' and 'Password only (no email "
                  "required)' are not offered on a session (portal-only by design, PR #981)."]),
    1416: fields(
        title="Check a session refuses the Password-only (no email) login type",
        pre=[ADMIN_BUILD, PORTAL, "Scratch session C reconfigured through PUT /session/{id}/access-rules.",
             AUTO + " (test_31)"],
        steps=["1. PUT C's access rules with Login Required and OPEN_PORTAL_PASSWORD_ONLY.",
               "2. Open C's Registration Access tab with Login Required on."],
        expected=["Step 1 is refused: 400 'OPEN_PORTAL_PASSWORD_ONLY is not available for a session'.",
                  "Step 2 does not offer 'Password only (no email required)'. (By design since PR #981; the "
                  "registration matrix row 'Password only [new]' applies to the whole portal only.)"]),
    1417: fields(
        title="Check a session refuses the No-registration single-password login type and keeps its rules",
        pre=[ADMIN_BUILD, PORTAL, "Scratch session C (open) reconfigured through PUT /session/{id}/access-rules.",
             FRESH, AUTO + " (test_32)"],
        steps=["1. PUT C's access rules with Login Required and PASSWORD_ONLY_WITHOUT_REGISTRATION.",
               "2. Read C's rules; open C as an anonymous visitor."],
        expected=["Step 1 is refused with 400 '... is not available for a session'.",
                  "C's stored rules are unchanged and C still opens for anyone. (Portal-only by design since PR #981.)"]),
    1420: fields(
        pre=[PORTAL_BUILD, PORTAL, "Session C: Registration + Login Required, Email and Password. The admin added "
             "a password field to C's registration form (inputName 'password').", FRESH, AUTO + " (test_35)"],
        steps=["1. Open C's register page.", "2. Register with an email and a password.",
               "3. In a new browser, log in to C with that email and password."],
        expected=["Exactly one password box is shown (the admin's field, not doubled).",
                  "After registering, the visitor is asked to log in (registration matrix: Login = Yes).",
                  "The login opens C. No 'page does not exist' page."]),
    1421: fields(
        title="Check single-password session registration asks for no password and the login opens the session",
        pre=[PORTAL_BUILD, PORTAL, "Session B: Registration + Login Required, Single Password (PASSWORD_ONLY).",
             FRESH, AUTO + " (test_36)"],
        steps=["1. Open B's register page.", "2. Register with a new email.",
               "3. In a new browser, log in to B with that email and the session password."],
        expected=["No password field is shown (PASSWORD_ONLY describes the login, portal 990e098c).",
                  "Registration succeeds with a success message, not 'Something went wrong'.",
                  "The login opens B. No 'page does not exist' page."]),
}

NEW = [
    # The two admin cases created here on 8 Dec (C1501, C1502) duplicated C1491-C1494 from the
    # Access Level work and were deleted. test_41 reports to C1491-C1494.
    (SECTION_PORTAL, dict(
        title="Check the caret stays in a session registration field while typing and deleting",
        type_id=TYPE_FUNCTIONAL, priority_id=PRIORITY_HIGH,
        custom_preconds=p(PORTAL_BUILD, PORTAL, FRESH,
                          "Automated by PyTestBasics/10_session_registration_test.py (test_40)."),
        custom_steps=p("1. Open session A's register page in each theme (Default, Modern, Material).",
                       "2. Click First Name and type one character; type a second; delete both with Backspace."),
        custom_expected=p("The field keeps focus and the caret throughout; the typed text appears in full "
                          "(fix 6fd23836)."))),
    (SECTION_PORTAL, dict(
        title="Check a session registration field the admin names 'Password' is masked",
        type_id=TYPE_SECURITY, priority_id=PRIORITY_MEDIUM,
        custom_preconds=p(PORTAL_BUILD, PORTAL,
                          "Session C: Registration + Login Required, Email and Password. In the admin, a registration "
                          "field labelled 'Password' (the admin offers Text, Number, Select and Conditional select "
                          "only).", "Automated by PyTestBasics/10_session_registration_test.py (test_42)."),
        custom_steps=p("1. Open C's register page and type into the Password field.", "2. Register."),
        custom_expected=p("The value is masked (input type password).",
                          "The value is sent as the account password, never shown in clear text or stored in "
                          "optionalFields."))),
]


def strip(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    url, user, key = load_credentials()

    for cid, change in UPDATES.items():
        cur = call(url, user, key, f"get_case/{cid}")
        print(f"\n== C{cid} (suite {cur['suite_id']}, section {cur['section_id']}) {cur['title']}")
        for f, new in change.items():
            old = cur.get(f) or ""
            if strip(old) == strip(new):
                continue
            print(f"   {f}:\n     - {strip(old)[:400]}\n     + {strip(new)[:400]}")
        if not args.dry_run:
            call(url, user, key, f"update_case/{cid}", change)
            print("   updated")

    for section, c in NEW:
        cur = call(url, user, key, f"get_section/{section}")
        cases = call(url, user, key, f"get_cases/2&suite_id={cur['suite_id']}&section_id={section}")
        cases = cases.get("cases", cases) if isinstance(cases, dict) else cases
        if any(x["title"] == c["title"] for x in cases):
            print(f"\n== skip (exists) [{section}] {c['title']}")
            continue
        print(f"\n== NEW [suite {cur['suite_id']} section {section}] {c['title']}\n   expected: {strip(c['custom_expected'])[:300]}")
        if not args.dry_run:
            res = call(url, user, key, f"add_case/{section}", {"template_id": 1, **c})
            print(f"   created C{res['id']}")
    if args.dry_run:
        print("\n--dry-run: nothing was sent to TestRail.")


if __name__ == "__main__":
    main()
