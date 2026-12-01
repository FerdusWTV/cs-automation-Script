"""Create the registration gap cases in TestRail (project 2 / suite 8, under 'Registration').

Two sub-sections from the 1 Dec 2026 feature review of wtv.sharestudio-portal
(origin/develop @ 6f00198c). See REGISTRATION_DEFECTS.md for the defects (R1-R7).

  * Field Validation & Request Payload: portal-level checks the baseline cases
    (C262-C283) leave open: what is SENT, number-field matrix, email trimming,
    messages in non-English languages.
  * Session-Level Registration: /{portalID}/session/{sessionId}/register (PR #1104).
    Suite 8 had no case for it at all.

    python testrail_registration_cases.py --dry-run   # print, send nothing
    python testrail_registration_cases.py             # create sections + cases

Re-running reuses a sub-section with the same name and skips any case whose exact
title already exists in it. Nothing is ever edited or deleted.
"""

import argparse

from testrail_upload import call, load_credentials

PROJECT_ID = 2           # Connect Studio
SUITE_ID = 8             # Portal Panel
PARENT_SECTION_ID = 60   # existing top-level 'Registration'

TEMPLATE_TEXT = 1
TYPE_FUNCTIONAL = 6
TYPE_REGRESSION = 9
TYPE_USABILITY = 12
PRIORITY_MEDIUM = 2
PRIORITY_HIGH = 3
PRIORITY_CRITICAL = 4

AUTOMATED = "Automated by PyTestBasics/08_registration_test.py."


def p(*paragraphs):
    """TestRail's text fields are HTML; the suite's existing cases use <p>."""
    return "".join("<p>{}</p>".format(text) for text in paragraphs)


def case(title, pre, steps, expected, type_id=TYPE_FUNCTIONAL, priority=PRIORITY_MEDIUM,
         automated=False, refs=None):
    # The defect id goes in the text, not `refs`: that field may be linked to Jira.
    pre_html = (p(*pre)
                + (p(f"Known defect {refs}: see PyTestBasics/REGISTRATION_DEFECTS.md.") if refs else "")
                + (p(AUTOMATED) if automated else ""))
    return {
        "title": title,
        "type_id": type_id,
        "priority_id": priority,
        "custom_preconds": pre_html,
        "custom_steps": p(*steps),
        "custom_expected": p(*expected),
    }


PORTAL = "A published portal in PORTAL registration mode with registration enabled (EMAIL_ONLY unless stated)."
FRESH = "A fresh browser profile and an unused email address for every registration."
DEVTOOLS = "Browser DevTools open on the Network tab."
URL = "Open /&lt;locale&gt;/&lt;portalID&gt;/registration."
SUBMIT = "Tick the Privacy Policy checkbox and click Register."

FIELD_CASES = [
    case("Check no registration request is sent for an invalid email",
         [PORTAL, FRESH, DEVTOOLS],
         ["1. " + URL,
          "2. Fill every required field; enter 'attendee@@test' in Email.",
          "3. " + SUBMIT,
          "4. Repeat with 'not-an-email'."],
         ["The Email field is outlined as invalid and the 'Please complete all fields before "
          "proceeding' toast is shown.",
          "No POST to /portal/user/registration is made and no account is created."],
         TYPE_REGRESSION, PRIORITY_HIGH, automated=True, refs="R1"),
    case("Check leading and trailing spaces are trimmed from the email",
         [PORTAL, FRESH, DEVTOOLS],
         ["1. " + URL,
          "2. Fill every required field; enter ' qa+trim@domain.com ' (spaces both ends) in Email.",
          "3. " + SUBMIT,
          "4. Log out, then log in with the email without spaces."],
         ["The request body carries the email without spaces.",
          "The attendee can log in with the trimmed email."],
         priority=PRIORITY_MEDIUM, automated=True, refs="R7"),
    case("Check only the selected conditional option's dependent fields are sent",
         [PORTAL, "The form has a conditional-select 'Role' with option 'Student' (child text field "
          "'Student ID') and option 'Staff' (child text field 'Department').", FRESH, DEVTOOLS],
         ["1. " + URL,
          "2. Choose Student and type 'S-123' in Student ID.",
          "3. Choose Staff and type 'Finance' in Department.",
          "4. Fill the remaining fields. " + SUBMIT,
          "5. Inspect optionalFields in the registration request body."],
         ["optionalFields contains role = 'Staff' and department = 'Finance'.",
          "optionalFields does NOT contain studentId or any other child of the Student option."],
         TYPE_REGRESSION, PRIORITY_HIGH, automated=True, refs="R2"),
    case("Check switching back to a conditional option shows its dependent fields empty",
         [PORTAL, "The form has a conditional-select with two options, each with a text child field.", FRESH],
         ["1. " + URL,
          "2. Choose option A and type a value in its child field.",
          "3. Choose option B.",
          "4. Choose option A again."],
         ["Option A's child field is empty: the value typed in step 2 was cleared when the option changed."],
         TYPE_REGRESSION, PRIORITY_MEDIUM, automated=True, refs="R2"),
    case("Check a required number field accepts digits and rejects letters",
         [PORTAL, "The form has a REQUIRED Number field 'Age'.", FRESH, DEVTOOLS],
         ["1. " + URL,
          "2. Fill every field; enter 'abc' in Age. " + SUBMIT,
          "3. Replace Age with '42' and submit again."],
         ["Step 2: Age is outlined and no request is sent.",
          "Step 3: the registration is accepted and optionalFields.age = 42."],
         TYPE_REGRESSION, PRIORITY_HIGH, automated=True, refs="R3"),
    case("Check an optional number field can be left empty",
         [PORTAL, "The form has an OPTIONAL Number field 'Age'.", FRESH],
         ["1. " + URL,
          "2. Fill every field except Age. " + SUBMIT],
         ["The registration is accepted; Age is not flagged."],
         TYPE_REGRESSION, PRIORITY_HIGH, automated=True, refs="R3"),
    case("Check a number field inside a conditional option rejects letters",
         [PORTAL, "A conditional-select option has a REQUIRED Number child field 'Age'.", FRESH],
         ["1. " + URL,
          "2. Choose the option that reveals Age and enter 'abc'.",
          "3. Fill the rest. " + SUBMIT],
         ["Age is outlined and no request is sent."],
         priority=PRIORITY_MEDIUM, refs="R3"),
    case("Check the already-registered message in a non-English portal language",
         [PORTAL, "The portal has Spanish (es) as default or additional language. An attendee is already "
          "registered with the test email.", DEVTOOLS],
         ["1. Open /es/&lt;portalID&gt;/registration.",
          "2. Register again with the already registered email.",
          "3. Repeat on /de and /fr if the portal has them."],
         ["A toast tells the attendee, in the page's language, that the email is already registered.",
          "The generic 'Registro fallido' / 'Registration failed!!' toast is NOT shown."],
         TYPE_REGRESSION, PRIORITY_MEDIUM, refs="R4"),
    case("Check the disallowed-domain message in a non-English portal language",
         [PORTAL, "The portal restricts registration to allowed email domains and has an additional "
          "language (e.g. de)."],
         ["1. Open /de/&lt;portalID&gt;/registration.",
          "2. Register with an email outside the allowed domains."],
         ["The 'email domain not allowed' toast is shown in German, not English."],
         TYPE_USABILITY, PRIORITY_MEDIUM, refs="R5"),
    case("Check the registration request body",
         [PORTAL, "The form has at least one custom field.", FRESH, DEVTOOLS],
         ["1. Open /es/&lt;portalID&gt;/registration (any locale).",
          "2. Fill every field. " + SUBMIT,
          "3. Inspect the POST to /portal/user/registration."],
         ["The URL carries ?language=&lt;page locale&gt;.",
          "The body has portalId, email, firstName, lastName, authenticationType (the portal's auth type), "
          "portalName (the event name), logo, and optionalFields holding every custom field by its inputName.",
          "agree, firstName, lastName and email are NOT inside optionalFields."],
         priority=PRIORITY_MEDIUM, automated=True),
]

SESSION = ("A portal in SESSION registration mode (studio: Registration level = Session) with a published "
           "session whose access rules require registration.")
SURL = "Open /&lt;locale&gt;/&lt;portalID&gt;/session/&lt;sessionId&gt;/register."

SESSION_CASES = [
    case("Check a locked session's card shows the right call to action",
         [SESSION, "Sessions with: registration only; registration + login; login only (invited).", FRESH],
         ["1. Open /&lt;portalID&gt;/session (agenda) logged out.",
          "2. Read the call to action on each locked session's card."],
         ["Registration only: 'Register'. Registration + login: 'Register or Log in'. Login only: 'Log in'.",
          "Open (ungated) sessions show no access call to action."],
         priority=PRIORITY_HIGH),
    case("Check the session register page shows the session title and form",
         [SESSION, "The session's registration form has a custom field 'Company'.", FRESH],
         ["1. " + SURL],
         ["The session's title (in the page language) is shown above the form.",
          "First Name, Last Name, Email and Company are shown; required ones carry an asterisk.",
          "A 'Back to sessions' link is shown."],
         priority=PRIORITY_HIGH, automated=True),
    case("Check the session register form shows custom fields in the visitor's language",
         [SESSION, "The session has custom fields defined for its default language and for one additional "
          "language, with different labels.", FRESH],
         ["1. Open the register page in the default language.",
          "2. Open it in the additional language.",
          "3. Open it in a portal language for which the session has no fields of its own."],
         ["Steps 1 and 2 show each language's own custom fields.",
          "Step 3 falls back to the session's default-language fields."],
         priority=PRIORITY_MEDIUM),
    case("Check identity fields are not duplicated when the session form defines them",
         [SESSION, "In the studio the session registration form also contains First Name and Email fields.", FRESH],
         ["1. " + SURL],
         ["First Name, Last Name and Email each appear exactly once."],
         TYPE_REGRESSION, PRIORITY_MEDIUM, automated=True),
    case("Check a required session field left empty blocks submit",
         [SESSION, "The session form has a REQUIRED custom text field.", FRESH, DEVTOOLS],
         ["1. " + SURL,
          "2. Fill everything except the required custom field. " + SUBMIT],
         ["The empty field is outlined and the 'Please complete all fields' toast is shown.",
          "No POST to /session/&lt;id&gt;/register is made."],
         priority=PRIORITY_HIGH, automated=True),
    case("Check registering for an EMAIL_ONLY session lets the visitor into it",
         [SESSION, "Session auth type EMAIL_ONLY.", FRESH, DEVTOOLS],
         ["1. " + SURL,
          "2. Fill every field. " + SUBMIT],
         ["POST /session/&lt;id&gt;/register?language=&lt;locale&gt; with portalId, email, firstName, "
          "lastName and optionalFields.",
          "A 'Registration success!!' toast appears and the visitor is taken to the session's watch page "
          "(external sessions: back to the agenda, where the card is now unlocked).",
          "Other locked sessions on the portal stay locked."],
         TYPE_FUNCTIONAL, PRIORITY_CRITICAL, automated=True),
    case("Check the optional password on an EMAIL_AND_PASSWORD session",
         [SESSION, "Session auth type EMAIL_AND_PASSWORD.", FRESH, DEVTOOLS],
         ["1. " + SURL + " Note the Password field is shown without an asterisk.",
          "2. Register leaving Password empty.",
          "3. With another email, register with Password 'Automation1!' and later log in with it."],
         ["Step 2: no password key in the body; registration succeeds and the backend emails a password.",
          "Step 3: the chosen password is sent and works on the session login page."],
         priority=PRIORITY_HIGH),
    case("Check a PASSWORD_ONLY session requires the shared password",
         [SESSION, "Session auth type PASSWORD_ONLY with a shared session password.", FRESH, DEVTOOLS],
         ["1. " + SURL,
          "2. Fill name and email, leave Password empty. " + SUBMIT,
          "3. Enter a wrong password and submit.",
          "4. Enter the correct password and submit."],
         ["Step 2: Password is outlined and no request is sent.",
          "Step 3: an error notice is shown and the visitor stays on the page.",
          "Step 4: registration succeeds and the visitor enters the session."],
         TYPE_REGRESSION, PRIORITY_HIGH, refs="R6"),
    case("Check registering again with an already-registered email offers 'Log in instead'",
         [SESSION, "An attendee is already registered for this session.", DEVTOOLS],
         ["1. " + SURL,
          "2. Register with the already-registered email.",
          "3. Click 'Log in instead'."],
         ["The server's message is shown in a notice above the form, with a 'Log in instead' button.",
          "Step 3 opens /&lt;portalID&gt;/session/&lt;sessionId&gt;/login."],
         priority=PRIORITY_HIGH, automated=True),
    case("Check the backend's missing-fields message is shown",
         [SESSION, "A required session field is added in the studio AFTER the visitor opened the register page."],
         ["1. Open the register page and keep it open.",
          "2. In the studio, add a required custom field to the session form and save.",
          "3. Submit the still-open form."],
         ["A notice reading 'Missing required registration fields: &lt;label&gt;' is shown and the "
          "visitor stays on the page."],
         priority=PRIORITY_MEDIUM),
    case("Check the register page redirects to login when the session does not accept registration",
         [SESSION, "A locked session whose rules do not allow registration (login only / invited, or an "
          "auth type without a registration form).", FRESH],
         ["1. " + SURL],
         ["The visitor is redirected to /&lt;portalID&gt;/session/&lt;sessionId&gt;/login and no register form flashes."],
         priority=PRIORITY_HIGH),
    case("Check the register page of an open or already granted session goes to the session",
         [SESSION, "Session A has no access gate. Session B is gated and the visitor already registered for it."],
         ["1. Open the register URL of session A.",
          "2. Open the register URL of session B."],
         ["Both redirect to the session's watch page (external sessions: to the agenda) without showing a form."],
         priority=PRIORITY_MEDIUM),
    case("Check an unknown or disabled session id shows 'No Session Found'",
         [SESSION],
         ["1. Open /&lt;portalID&gt;/session/000000000000000000000000/register.",
          "2. Open the register URL of a session that is disabled in the studio."],
         ["'No Session Found' is shown; no form is rendered."],
         priority=PRIORITY_MEDIUM, automated=True),
    case("Check portal registration and login pages are not reachable on a session-level portal",
         [SESSION, FRESH],
         ["1. Open /&lt;portalID&gt;/registration.",
          "2. Open /&lt;portalID&gt;/login."],
         ["Both redirect to /&lt;portalID&gt;/home; the portal pages are open without a portal-level gate."],
         TYPE_REGRESSION, PRIORITY_HIGH, automated=True),
    case("Check the session register page links",
         [SESSION, "The session allows both registration and login.", FRESH],
         ["1. " + SURL,
          "2. Click 'Already registered?'.",
          "3. Go back and click 'Back to sessions'."],
         ["Step 2 opens the session's login page (not the portal login).",
          "Step 3 opens /&lt;portalID&gt;/session."],
         priority=PRIORITY_MEDIUM, automated=True),
    case("Check a disallowed email domain on a session registration",
         [SESSION, "The session restricts registration to allowed email domains."],
         ["1. " + SURL,
          "2. Register with an email outside the allowed domains."],
         ["The backend's 'email domain not allowed' message is shown in the notice; no 'Log in instead' button."],
         priority=PRIORITY_MEDIUM),
    case("Check the session register page on each portal theme",
         [SESSION, "Three portals (or one portal switched in turn) on the Default, Material and Modern themes."],
         ["1. On each theme open a session register page, register, and repeat with an existing email."],
         ["Each theme shows the session title, notice, 'Back to sessions' link and its own styling, and "
          "registration and the already-registered notice behave the same."],
         TYPE_USABILITY, PRIORITY_MEDIUM),
]

SECTIONS = [
    ("Field Validation & Request Payload", FIELD_CASES),
    ("Session-Level Registration", SESSION_CASES),
]


def existing_sections(url, user, key):
    data = call(url, user, key, f"get_sections/{PROJECT_ID}&suite_id={SUITE_ID}")
    sections = data.get("sections", data) if isinstance(data, dict) else data
    return {(s["parent_id"], s["name"]): s["id"] for s in sections}


def existing_titles(url, user, key, section_id):
    data = call(url, user, key,
                f"get_cases/{PROJECT_ID}&suite_id={SUITE_ID}&section_id={section_id}")
    cases = data.get("cases", data) if isinstance(data, dict) else data
    return {c["title"]: c["id"] for c in cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="Print what would be created and send nothing.")
    args = parser.parse_args()

    print(f"Project {PROJECT_ID} / suite {SUITE_ID}, under section {PARENT_SECTION_ID} 'Registration'")
    for name, cases in SECTIONS:
        print(f"\nSub-section '{name}', {len(cases)} case(s)")
        for c in cases:
            print(f"  - {c['title']}")
    if args.dry_run:
        print("\n--dry-run: nothing was sent to TestRail.")
        return

    url, user, key = load_credentials()
    sections = existing_sections(url, user, key)
    for name, cases in SECTIONS:
        section_id = sections.get((PARENT_SECTION_ID, name))
        if section_id:
            print(f"\nSection '{name}' already exists (id {section_id}) — reusing.")
        else:
            section_id = call(url, user, key, f"add_section/{PROJECT_ID}", {
                "suite_id": SUITE_ID, "parent_id": PARENT_SECTION_ID, "name": name,
            })["id"]
            print(f"\nCreated section '{name}' (id {section_id})")
        already = existing_titles(url, user, key, section_id)
        for c in cases:
            if c["title"] in already:
                print(f"  skip (exists) C{already[c['title']]}  {c['title']}")
                continue
            result = call(url, user, key, f"add_case/{section_id}", {"template_id": TEMPLATE_TEXT, **c})
            print(f"  C{result['id']}  {c['title']}")


if __name__ == "__main__":
    main()
