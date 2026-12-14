"""Registration login-type matrix + Live Registration, visitor side (TestRail project 2, suite 8).

Source of truth: PyTestBasics/REGISTRATION_FLOWS_CONTEXT.md, which holds the product owner's matrix
(images/image.png, 12 Dec 2026). The cases were first executed on PROD on 12 Dec 2026 by
prod_run_20261212/prodreg.py; see PROD_REGRESSION_REPORT_20261212.md.

Adds, under suite 8 > Registration (section 60):
  * a new section "Login Type Matrix (portal level)": one case per matrix row P1-P8;
  * a new section "Live Registration (visitor)": pending / approve / reject journeys;
  * in "Session-Level Registration" (325): the session rows not yet covered (S1, S2, S4, S6).
Session rows S3/S5 and the type rules are already C1420, C1421, C1415-C1418.

    python testrail_registration_matrix_cases.py --dry-run
    python testrail_registration_matrix_cases.py

Re-running is safe: a case whose exact title already exists in its section is updated, not duplicated.
"""

import argparse
import json

from testrail_upload import call, load_credentials

PROJECT_ID, SUITE = 2, 8
PARENT_REGISTRATION = 60
S8_SESSION_LEVEL = 325
TYPE_FUNCTIONAL, PRIORITY_MEDIUM, PRIORITY_HIGH = 6, 2, 3
SEC_MATRIX = "Login Type Matrix (portal level)"
SEC_LIVE = "Live Registration (visitor)"
HARNESS = "prod_run_20261212/prodreg.py"


def p(*xs):
    return "".join(f"<p>{x}</p>" for x in xs)


def case(title, pre, steps, expected, priority=PRIORITY_HIGH):
    return {"title": title, "type_id": TYPE_FUNCTIONAL, "priority_id": priority,
            "custom_preconds": p(*pre, "Expected behaviour: REGISTRATION_FLOWS_CONTEXT.md (product owner's matrix).",
                                 f"Executed by PyTestBasics/{HARNESS}."),
            "custom_steps": p(*steps), "custom_expected": p(*expected)}


ADMIN = ("A portal of your own, Access Level 'Whole Portal'. In the admin set: Invite Attendees, "
         "Registration Access (Registration Required) and Access Management (Login Required + login type), "
         "each saved with Save & Next.")
FRESH = "Every visitor step uses a fresh browser (no cookies or storage)."

MATRIX = [
    case("Check the Email only login type: register lets the visitor straight in",
         [ADMIN, "Registration Required ON, invite-only OFF, Login Required ON, 'Login via Email only'.", FRESH],
         ["1. Open /<portalId>/registration, fill the form with a new email, agree, Register.",
          "2. In a fresh browser log in on /login with that email.",
          "3. Log in with an email that never registered."],
         ["1. The visitor is let in straight away (lands on /session); no separate login step.",
          "2. The login page has an email field and NO password field; the visitor gets in.",
          "3. Refused ('Bad Credentials'); the visitor stays out."]),
    case("Check the Email only Invitee login type: login only, invitees get in by email",
         [ADMIN, "Invite-only ON with one invitee uploaded (CSV: First Name, Last Name, Email); "
          "Registration Required OFF; 'Login via Email only'.", FRESH],
         ["1. Open /<portalId>/registration.", "2. Log in with the invitee's email.",
          "3. Log in with an email that is not on the invitee list."],
         ["1. No registration form: the visitor is sent to /login.",
          "2. No password field; the invitee gets in.", "3. Refused; the visitor stays out."]),
    case("Check the Email and Password login type: register, wait for the emailed password, then log in",
         [ADMIN, "Registration Required ON, 'Login via Email and Password'.", FRESH,
          "A mailbox you can read (the password is emailed)."],
         ["1. Register with a new email.", "2. Read the email sent to that address.",
          "3. Log in with the email + the emailed password.", "4. Log in with a wrong password.",
          "5. Open /forgot-password."],
         ["1. Registering does NOT let the visitor in; they land on /login (by design they wait for the email).",
          "2. The email contains the password.", "3. The visitor gets in.", "4. Refused.",
          "5. The forgot-password page offers an email field."]),
    case("Check the Email and Password Invitee login type: login only with the invitee's emailed password",
         [ADMIN, "Invite-only ON with one invitee; 'Login via Email and Password'.", FRESH],
         ["1. Open /<portalId>/registration.", "2. Invite Attendees > Send Invitations > Send only new.",
          "3. Log in with the invitee email + the password from the invitation.",
          "4. Log in with the invitee email + a wrong password; then with a non-invitee email."],
         ["1. No registration form (login only, email + password).",
          "2. 'Total 1 invitations sent successfully'; invitee status SENT; the email carries the invitee's password.",
          "3. The invitee gets in.", "4. Both refused."]),
    case("Check the Single Password login type: register, then log in with the organiser's single password",
         [ADMIN, "Registration Required ON, 'Login via Single Password', a single password set.", FRESH],
         ["1. Register with a new email.", "2. Check that address's mailbox.",
          "3. Log in with that email + the single password.", "4. Log in with that email + a wrong password.",
          "5. Log in with an unregistered email + the single password."],
         ["1. Registering does NOT let the visitor in (Login: Yes).",
          "2. No password is emailed ('don't send').", "3. The visitor gets in.", "4. Refused.", "5. Refused."]),
    case("Check the Single Password Invitee login type: login only, invitation email carries the single password",
         [ADMIN, "Invite-only ON with one invitee; 'Login via Single Password', a single password set.", FRESH],
         ["1. Open /<portalId>/registration.", "2. Send Invitations > Send only new; read the email.",
          "3. Log in with the invitee email + the single password.",
          "4. Invitee + wrong password; non-invitee + the single password."],
         ["1. No registration form.", "2. The email carries the single password ('send').",
          "3. The invitee gets in.", "4. Both refused."]),
    case("Check the No-registration Single Password login type: any email plus the single password",
         [ADMIN, "'Login via Single Password and Email (no registration required)', a single password set.", FRESH],
         ["1. Open /<portalId>/registration.", "2. Log in with any email + the single password.",
          "3. Log in with any email + a wrong password."],
         ["1. No registration form.", "2. The login asks for email + password; the visitor gets in.", "3. Refused."]),
    case("Check the Password only (no email) login type: the single password alone opens the portal",
         [ADMIN, "'Login via Password only (no email required)', a single password set.", FRESH],
         ["1. Open /<portalId>/registration.", "2. Open /login.", "3. Enter the single password.",
          "4. Enter a wrong password."],
         ["1. No registration form.", "2. The login has NO email field, only a password field.",
          "3. The visitor gets in.", "4. Refused."]),
]

LIVE_PRE = [ADMIN, "Registration Access > Live Registration tab: Live Registration ON.", FRESH]
LIVE = [
    case("Check a registration is held for approval while Live Registration is on",
         LIVE_PRE + ["Run once per registration login type: Email only, Email and Password, Single Password."],
         ["1. Register with a new email.", "2. Try to open /session.", "3. Log in with that email (and password where the type needs one)."],
         ["1. Message 'Thank you for your registration, the organiser will review your access request shortly'.",
          "2. The visitor is not let in.",
          "3. Refused with 'You are not authorised to access this event, please contact the organiser for assistance'.",
          "The admin Live Registration list shows the registrant as PENDING."]),
    case("Check an approved registrant gets the approval email and can enter",
         LIVE_PRE + ["A registrant is PENDING."],
         ["1. Admin: approve the registrant (✓ in the Action column).", "2. Read the registrant's mailbox.",
          "3. Log in (email; plus the emailed password for Email and Password, or the single password for Single Password)."],
         ["1. 'User approved successfully'; status APPROVED.",
          "2. An approval email arrives (Email and Password: it carries the password).", "3. The visitor gets in."]),
    case("Check a rejected registrant stays out",
         LIVE_PRE + ["A registrant is PENDING."],
         ["1. Admin: reject the registrant (red button in the Action column).", "2. Check the registrant's mailbox.",
          "3. Log in with that email.", "4. Register again with the same email."],
         ["1. 'User rejected successfully'; status DECLINED.", "2. Record whether a rejection email is sent.",
          "3. Refused.", "4. Not let in."]),
]

SESSION_PRE = ("A portal at Access Level 'Each Session' with two sessions: G (the type under test) and H "
               "(Email only registration). Rules set on the session's REGISTRATION ACCESS tab.")
SESSION = [
    case("Check an Email only session: registering opens only that session",
         [SESSION_PRE, "G: Registration Required ON, Login Required ON, 'Login via Email only'.", FRESH],
         ["1. Open G as a new visitor.", "2. Register on /session/<G>/register.", "3. Open H.",
          "4. Fresh browser: log in on /session/<G>/login with the same email; then with an unregistered email."],
         ["1. Sent to G's register page (locked).", "2. G opens.", "3. H stays locked.",
          "4. Email-only login (no password field) opens G; the unregistered email is refused."]),
    case("Check an Email only Invitee session: invitees get in by email, no registration",
         [SESSION_PRE, "G: invite-only ON, 'Login via Email only', one invitee on G's Invitees tab.", FRESH],
         ["1. Open /session/<G>/register.", "2. Log in with the invitee email.", "3. Log in with another email."],
         ["1. No register form.", "2. G opens.", "3. Refused."]),
    case("Check an Email and Password Invitee session: invitation email carries the invitee's password",
         [SESSION_PRE, "G: invite-only ON, 'Login via Email and Password', one invitee.", FRESH],
         ["1. Open /session/<G>/register.", "2. G's Invitees tab > Send Invitations > Send only new; read the email.",
          "3. Log in with the invitee email + that password.", "4. Wrong password; non-invitee."],
         ["1. No register form; login asks email + password.", "2. Invitee status SENT; the email carries a password.",
          "3. G opens.", "4. Both refused."]),
    case("Check a Single Password Invitee session: invitation email carries the session password",
         [SESSION_PRE, "G: invite-only ON, 'Login via Single Password', a session password, one invitee.", FRESH],
         ["1. Open /session/<G>/register.", "2. Send Invitations > Send only new; read the email.",
          "3. Invitee email + the session password.", "4. Invitee + wrong password; non-invitee + the session password."],
         ["1. No register form.", "2. The email carries the session password.", "3. G opens.", "4. Both refused."]),
]


def cases_in(creds, section_id):
    url, user, key = creds
    out, offset = {}, 0
    while True:
        res = call(url, user, key, f"get_cases/{PROJECT_ID}&suite_id={SUITE}&section_id={section_id}&offset={offset}")
        batch = res.get("cases", res) if isinstance(res, dict) else res
        out.update({c["title"]: c["id"] for c in batch})
        if not isinstance(res, dict) or not (res.get("_links") or {}).get("next"):
            return out
        offset += len(batch)


def section(creds, name, dry):
    url, user, key = creds
    res = call(url, user, key, f"get_sections/{PROJECT_ID}&suite_id={SUITE}")
    secs = res.get("sections", res) if isinstance(res, dict) else res
    for s in secs:
        if s["name"] == name and s.get("parent_id") == PARENT_REGISTRATION:
            return s["id"]
    if dry:
        print(f"NEW SECTION S{SUITE} Registration > {name}")
        return None
    s = call(url, user, key, f"add_section/{PROJECT_ID}", {"suite_id": SUITE, "parent_id": PARENT_REGISTRATION, "name": name})
    print(f"NEW SECTION {s['id']}: {name}")
    return s["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    creds = load_credentials()
    url, user, key = creds
    ids = {}
    for name, cases in ((SEC_MATRIX, MATRIX), (SEC_LIVE, LIVE), (None, SESSION)):
        sid = S8_SESSION_LEVEL if name is None else section(creds, name, args.dry_run)
        have = cases_in(creds, sid) if sid else {}
        for data in cases:
            if data["title"] in have:
                print(f"UPDATE C{have[data['title']]}: {data['title']}")
                if not args.dry_run:
                    call(url, user, key, f"update_case/{have[data['title']]}", data)
                ids[data["title"]] = have[data["title"]]
            elif args.dry_run:
                print(f"NEW in {name or 'Session-Level Registration'}: {data['title']}")
            else:
                res = call(url, user, key, f"add_case/{sid}", data)
                ids[data["title"]] = res["id"]
                print(f"NEW C{res['id']}: {data['title']}")
    if not args.dry_run:
        with open("testrail_registration_matrix_ids.json", "w", encoding="utf-8") as fh:
            json.dump(ids, fh, indent=1)
        print("ids -> testrail_registration_matrix_ids.json")


if __name__ == "__main__":
    main()
