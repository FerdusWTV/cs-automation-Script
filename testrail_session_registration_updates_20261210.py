"""Session-level registration cases for the 10 Dec 2026 fixes (epic CONST-2308).

Fixes under test:
  * admin PR #982 (develop 442fb6be): 28ac6799 session registration fields keyed by the portal's
    languages, not the session's audio/subtitle languages;
  * portal PR #1111 (develop d2479b31): d173a854 registering on an EMAIL_AND_PASSWORD or PASSWORD_ONLY
    session ends on that session's login page with no token kept (same as the portal), sign-in analytics
    recorded on every session path; cc30b01f auth pages no longer request a background image "null".

Existing cases reused (no change): C1359 (CONST-2366), C1363 (advisory), C1413 (invitee list), C1419
(SP12), C1504 (field named Password, NP2).

    python testrail_session_registration_updates_20261210.py --dry-run
    python testrail_session_registration_updates_20261210.py

Updates only the listed fields of the named cases; new cases are skipped when the title already exists
in the section. Nothing is deleted.
"""

import argparse
import re

from testrail_upload import call, load_credentials

SECTION_PORTAL = 325   # suite 8 > Registration > Session-Level Registration
TYPE_FUNCTIONAL = 6
PRIORITY_LOW = 1
PRIORITY_HIGH = 3

PORTAL_BUILD = "Portal build from develop at d2479b31 (PR #1111) or later."
PORTAL = ("A portal in SESSION registration mode with session A (registration, EMAIL_ONLY, custom field "
          "Company), session B (login, PASSWORD_ONLY, session password set) and session C (open).")
FRESH = "A fresh browser profile and an unused email address for every registration."
AUTO = "Automated by PyTestBasics/10_session_registration_test.py"


def p(*paragraphs):
    return "".join("<p>{}</p>".format(t) for t in paragraphs)


UPDATES = {
    1420: {
        "custom_expected": p(
            "Exactly one password box is shown (the admin's field, not doubled).",
            "Registration succeeds with a success message.",
            "The visitor lands on C's login page (/&lt;portalID&gt;/session/&lt;C&gt;/login), not inside C, and "
            "holds no grant for C (portal d173a854, same as portal-level registration).",
            "Logging in with that email and password opens C. No 'page does not exist' page."),
    },
    1421: {
        "custom_expected": p(
            "No password field is shown on the register page (PASSWORD_ONLY describes the login).",
            "Registration succeeds with a success message, not 'Something went wrong' (SP11).",
            "The visitor lands on B's login page with no grant for B (portal d173a854).",
            "Logging in with that email and the session password opens B. No 'page does not exist' page."),
    },
}

NEW = [
    (SECTION_PORTAL, dict(
        title="Check registering on a password session with Login Required off ends on a usable login page",
        type_id=TYPE_FUNCTIONAL, priority_id=PRIORITY_HIGH,
        custom_preconds=p(PORTAL_BUILD, PORTAL,
                          "Session C: Registration Required on, Login Required off, login type Email and Password "
                          "(repeat with Single Password).", FRESH, AUTO + " (test_43)."),
        custom_steps=p("1. Open C's register page and register with a new email.",
                       "2. Watch where the visitor lands for 15 seconds."),
        custom_expected=p("The visitor stays on C's login page and can log in; they are not sent back to the "
                          "register page (GetSessionAccessRule canLogin is false when Login Required is off, so "
                          "the login page redirects to /register)."))),
    (SECTION_PORTAL, dict(
        title="Check the session access pages request no background image called 'null'",
        type_id=TYPE_FUNCTIONAL, priority_id=PRIORITY_LOW,
        custom_preconds=p(PORTAL_BUILD, PORTAL, "No login background image set in the portal branding.",
                          "DevTools open on the Network tab.", AUTO + " (test_44)."),
        custom_steps=p("1. Open session A's register page.", "2. Open session B's login page."),
        custom_expected=p("No request whose path ends in '/null' or 'null' (portal cc30b01f)."))),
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
        print(f"\n== C{cid} {cur['title']}")
        for f, new in change.items():
            if strip(cur.get(f)) != strip(new):
                print(f"   {f}:\n     - {strip(cur.get(f))[:400]}\n     + {strip(new)[:400]}")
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
        print(f"\n== NEW [suite {cur['suite_id']} section {section}] {c['title']}\n   "
              f"expected: {strip(c['custom_expected'])[:300]}")
        if not args.dry_run:
            res = call(url, user, key, f"add_case/{section}", {"template_id": 1, **c})
            print(f"   created C{res['id']}")
    if args.dry_run:
        print("\n--dry-run: nothing was sent to TestRail.")


if __name__ == "__main__":
    main()
