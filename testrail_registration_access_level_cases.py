"""Portal-level registration after admin PR #981 and portal PR #1109 (TestRail project 2).

Admin `wtv.sharestudio2.0` develop @847c9532 (PR #981, 5de45d6e) replaced the
'Portal-level registration' switch with an 'Access Level' radio (Whole Portal / Each
Session), hides the portal's Registration section at Each Session, disables the Invite
Attendees and Access Management sidebar entries there, and changed how Registration,
Login and Invite-only pick the login type. Portal `wtv.sharestudio-portal` develop
@b114fd28 (PR #1109) keeps the caret in registration and login inputs while typing.

This script
  * UPDATES the suite 7 cases whose text described the old switch (C1285, C1322-C1331), and
  * ADDS cases for the new behaviour and the defects found in the 8 Dec review
    (REGISTRATION_ACCESS_LEVEL_DEFECTS.md: RL1..).

    python testrail_registration_access_level_cases.py --dry-run   # print, send nothing
    python testrail_registration_access_level_cases.py             # update + create

Re-running is safe: every listed case is rewritten with the text below; a new case whose
exact title already exists in its section is updated, not duplicated. Nothing is deleted. Session-level cases
(C1350+, S8 Session-Level Registration) belong to the session-registration work.
"""

import argparse

from testrail_upload import call, load_credentials

PROJECT_ID = 2
TYPE_FUNCTIONAL = 6
TYPE_REGRESSION = 9
TYPE_USABILITY = 12
PRIORITY_MEDIUM = 2
PRIORITY_HIGH = 3

S7_ACCESS_FUNCTIONAL, S7_ACCESS_UI, S7_LEVEL, S7_LIVE = 311, 312, 318, 320
S8_REG_FUNCTIONAL = 128

AUTOMATED_ADMIN = "09_admin_registration_test.py"
AUTOMATED_PORTAL = "08_registration_test.py"


def p(*paragraphs):
    return "".join("<p>{}</p>".format(text) for text in paragraphs)


def case(title, pre, steps, expected, type_id=TYPE_FUNCTIONAL, priority=PRIORITY_MEDIUM,
         jira=None, automated=None):
    # Jira keys go in the text, not `refs`, like the other case scripts.
    pre_html = (p(*pre)
                + (p(f"Jira: {jira}. See PyTestBasics/REGISTRATION_ACCESS_LEVEL_DEFECTS.md.") if jira else "")
                + (p(f"Automated by PyTestBasics/{automated}.") if automated else ""))
    return {"title": title, "type_id": type_id, "priority_id": priority,
            "custom_preconds": pre_html, "custom_steps": p(*steps), "custom_expected": p(*expected)}


BUILD = "Admin build from develop at 847c9532 (PR #981) or later."
PAGE = ("A portal of your own is open in the admin on Registration Access (sidebar Registration > "
        "Registration Access, /<portalId>/usermanagement), Registration tab.")
WHOLE = "Access Level is 'Whole Portal'."
EACH = "Access Level is 'Each Session'."
NET = "Browser DevTools > Network is open."
HINT_PORTAL = ("Visitors must register or log in before they can reach any portal content, as set by the "
               "registration and login configuration below.")
HINT_SESSION = ("Visitors can reach the portal freely. To enter a session they must register or log in, as set "
                "by that session's own registration and login configuration.")

# ------------------------------------------------------------------ updates (suite 7)

UPDATES = {
    1285: case("Check the Access Level radio and its hints",
               [BUILD, PAGE, WHOLE],
               ["1. Read the first block on the Registration tab."],
               ["A block 'Access Level' with two radio options, 'Whole Portal' and 'Each Session'; "
                "'Whole Portal' is selected.",
                f"Whole Portal hint: '{HINT_PORTAL}'", f"Each Session hint: '{HINT_SESSION}'",
                "The old 'Portal-level registration' switch is gone."],
               automated=AUTOMATED_ADMIN),
    1322: case("Check choosing Each Session asks for confirmation",
               [BUILD, PAGE, WHOLE],
               ["1. Click the 'Each Session' radio."],
               ["A centred dialog titled 'Switch this portal to session-level configuration?' with buttons "
                "'Switch to session level' and 'Cancel' (title only, no body text).",
                "The radio still shows 'Whole Portal' while the dialog is open."],
               automated=AUTOMATED_ADMIN),
    1323: case("Check cancelling the switch to Each Session changes nothing",
               [BUILD, PAGE, WHOLE, NET],
               ["1. Click 'Each Session'.", "2. Click Cancel."],
               ["The dialog closes, 'Whole Portal' stays selected and no registration-level request is sent."],
               automated=AUTOMATED_ADMIN),
    1324: case("Check switching a portal to Each Session",
               [BUILD, PAGE, WHOLE, NET],
               ["1. Click 'Each Session'.", "2. Click 'Switch to session level'."],
               ["PUT .../branding/<portalId>/registration-level with {registrationLevel:'SESSION'}.",
                "Toast 'This portal now registers visitors per session'; 'Each Session' is selected."],
               automated=AUTOMATED_ADMIN),
    1325: case("Check the Registration tab at Each Session hides the portal registration settings",
               [BUILD, PAGE, EACH, NET],
               ["1. Look at the Registration tab.", "2. Click the bottom button."],
               ["Only the Access Level block is shown; the Registration Required section is hidden.",
                "The button reads 'Next' (not 'Save & Next'); clicking it sends no branding PUT, shows no "
                "toast and opens /<portalId>/session."],
               automated=AUTOMATED_ADMIN),
    1326: case("Check switching to Each Session turns portal registration off",
               [BUILD, PAGE, WHOLE, "Registration Required and Live Registration are on and saved."],
               ["1. Switch to Each Session and confirm.", "2. Read the branding (GET .../branding/<portalId>)."],
               ["portalAccessRules.registrationRequired and liveRegistration are false."],
               automated=AUTOMATED_ADMIN),
    1327: case("Check switching a portal back to Whole Portal",
               [BUILD, PAGE, EACH, NET],
               ["1. Click 'Whole Portal'.", "2. Click 'Switch to portal level'."],
               ["Dialog 'Switch this portal back to portal-level configuration?' was shown.",
                "PUT registration-level {registrationLevel:'PORTAL'}; toast 'This portal now registers visitors "
                "once for the whole portal'; 'Whole Portal' is selected and the Registration Required section "
                "is shown again."],
               automated=AUTOMATED_ADMIN),
    1328: case("Check the access level is kept after a reload",
               [BUILD, "The portal was switched to Each Session."],
               ["1. Reload and open Registration Access."],
               ["'Each Session' is selected and the Registration Required section stays hidden."],
               automated=AUTOMATED_ADMIN),
    1329: case("Check a failed access level change shows an error and keeps the old level",
               [BUILD, PAGE, WHOLE, "DevTools request blocking on */registration-level."],
               ["1. Click 'Each Session' and confirm."],
               ["An error toast is shown; 'Whole Portal' stays selected; the level on the server is unchanged."],
               automated=AUTOMATED_ADMIN),
    1330: case("Check the Access Level radio ignores clicks while a level change is saving",
               [BUILD, PAGE, WHOLE, "DevTools throttling (slow network)."],
               ["1. Click 'Each Session' and confirm.", "2. Click a radio again before the response arrives."],
               ["The dialog stays open with a loading OK button and the radio group is disabled; only one "
                "registration-level request is sent."],
               automated=AUTOMATED_ADMIN),
    1331: case("Check Next at Each Session cannot re-enable portal registration",
               [BUILD, PAGE, EACH, "One session has its own Registration Required saved on.", NET],
               ["1. Open the portal's Registration Access.", "2. Click Next."],
               ["No branding PUT is sent (the section that could switch portal registration on is hidden), so "
                "no 409 can occur; the level stays SESSION."],
               automated=AUTOMATED_ADMIN),
}

# ------------------------------------------------------------------ new cases

NEW_S7 = {
    S7_LEVEL: [
        case("Check switching back to Whole Portal shows the access settings the backend turned off",
             [BUILD, PAGE, WHOLE, "Registration Required and Login Required are on and saved."],
             ["1. Switch to Each Session and confirm.", "2. Without reloading, switch back to Whole Portal and "
              "confirm.", "3. Read the Registration section, then GET the branding."],
             ["The Registration section matches the backend: Registration Required OFF (the SESSION switch "
              "turned it off) and the 'publicly accessible' warning is shown.",
              "Clicking Save & Next does not silently switch registration back on."],
             TYPE_REGRESSION, PRIORITY_HIGH, jira="CONST-2348 (RL1)", automated=AUTOMATED_ADMIN),
        case("Check the public-access warning is not shown at Each Session",
             [BUILD, PAGE, EACH],
             ["1. Reload Registration Access."],
             ["The warning 'If no option is selected, your portal will be publicly accessible.' is not shown "
              "(the portal's own settings do not apply at Each Session)."],
             jira="CONST-2452 (RL4)", automated=AUTOMATED_ADMIN),
        case("Check the Live Registration tab at Each Session",
             [BUILD, PAGE, EACH, NET],
             ["1. Open the Live Registration tab.", "2. Try to switch it on."],
             ["The tab is hidden or disabled at Each Session, or the switch shows the backend's error and stays "
              "off; it never shows ON for a setting that was not saved."],
             jira="CONST-2453 (RL5)", automated=AUTOMATED_ADMIN),
    ],
    S7_ACCESS_UI: [
        case("Check Invite Attendees and Access Management are disabled in the sidebar at Each Session",
             [BUILD, PAGE, EACH],
             ["1. Look at the sidebar entries under Registration.", "2. Click Invite Attendees, then Access "
              "Management."],
             ["Both entries are greyed out (class submenu-disabled, cursor not-allowed) and clicking them does "
              "not navigate. Registration Access stays enabled.",
              "At Whole Portal both entries are enabled again."],
             TYPE_USABILITY, automated=AUTOMATED_ADMIN),
    ],
    S7_ACCESS_FUNCTIONAL: [
        case("Check Invite Attendees and Access Management cannot be used by direct URL at Each Session",
             [BUILD, EACH, NET],
             ["1. Open /<portalId>/access-management directly.", "2. Open /<portalId>/inviteuser directly.",
              "3. Click Save & Next on each."],
             ["Each page redirects to Registration Access, or shows a read-only notice that the portal is at "
              "Each Session; no save can change the portal's registration or level."],
             TYPE_REGRESSION, PRIORITY_MEDIUM, jira="CONST-2451 (RL3)", automated=AUTOMATED_ADMIN),
        case("Check turning Registration Required on keeps an identity login type",
             [BUILD, PAGE, WHOLE, "The portal was saved with Login 'Login via Email and Password' and then "
              "Registration Required switched off (Login off)."],
             ["1. Switch Registration Required on.", "2. Read the login type, then Save & Next."],
             ["'Login via Email and Password' is still selected and saved. Only a no-registration type "
              "(Single Password and Email without registration, Password only) is replaced by Email only.",
              "No change of login type (which the tooltip says deletes registered users) happens silently."],
             TYPE_REGRESSION, PRIORITY_HIGH, jira="CONST-2450 (RL2)", automated=AUTOMATED_ADMIN),
        case("Check a no-registration login type turns Registration Required off",
             [BUILD, PAGE, WHOLE, "Registration Required and Login Required are on."],
             ["1. Choose 'Login via Single Password and Email (no registration required)'.",
              "2. Choose 'Login via Password only (no email required)'.", "3. Choose 'Login via Email only'."],
             ["Steps 1-2 switch Registration Required off and keep Login Required on.",
              "Step 3 switches Registration Required on again."],
             automated=AUTOMATED_ADMIN),
        case("Check Login Required can be switched off from a no-registration login type",
             [BUILD, PAGE, WHOLE, "Login Required on with 'Login via Password only (no email required)'."],
             ["1. Switch Login Required off."],
             ["Login Required turns off (it used to switch itself straight back on)."],
             TYPE_REGRESSION, automated=AUTOMATED_ADMIN),
        case("Check invite-only replaces a no-registration login type with Email only",
             [BUILD, "Access Management / Invite Attendees of a Whole Portal portal; Login Required on with "
              "'Login via Password only (no email required)'."],
             ["1. Switch 'Only invited attendees can join in portal' on.", "2. Read the login types."],
             ["'Login via Email only' is selected; only Email only, Email and Password and Single Password are "
              "offered while invite-only is on."],
             automated=AUTOMATED_ADMIN),
    ],
}

NEW_S8 = {
    S8_REG_FUNCTIONAL: [
        case("Check the caret stays in a registration field while typing",
             ["Attendee portal build from develop at b114fd28 (PR #1109) or later. A portal-level portal with "
              "registration on. Run on each theme (Default, Material, Modern)."],
             ["1. Open /<portalId>/registration.", "2. Click First Name and type one character.",
              "3. Type more characters.", "4. Backspace until the field is empty, then type again."],
             ["The caret stays in First Name after every key, including the first character and the backspace "
              "that empties the field; the typed value is complete."],
             TYPE_REGRESSION, PRIORITY_HIGH, automated=AUTOMATED_PORTAL),
        case("Check the caret stays in the login email field while typing",
             ["Attendee portal build from develop at b114fd28 (PR #1109) or later. A portal-level portal with "
              "login on."],
             ["1. Open /<portalId>/login.", "2. Type an email, then delete it and type again."],
             ["The caret stays in the email field after every key; the page does not re-mount the form."],
             TYPE_REGRESSION, automated=AUTOMATED_PORTAL),
    ],
}


def existing_titles(creds, suite_id, section_id):
    url, user, key = creds
    titles, offset = {}, 0
    while True:
        res = call(url, user, key, f"get_cases/{PROJECT_ID}&suite_id={suite_id}&section_id={section_id}&offset={offset}")
        batch = res.get("cases", res) if isinstance(res, dict) else res
        titles.update({c["title"]: c["id"] for c in batch})
        if not isinstance(res, dict) or not (res.get("_links") or {}).get("next"):
            return titles
        offset += len(batch)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    creds = load_credentials()
    url, user, key = creds

    for cid, data in UPDATES.items():
        print(f"UPDATE C{cid}: {data['title']}")
        if not args.dry_run:
            call(url, user, key, f"update_case/{cid}", data)

    created = {}
    for suite_id, groups in ((7, NEW_S7), (8, NEW_S8)):
        for section_id, cases in groups.items():
            have = existing_titles(creds, suite_id, section_id)
            for data in cases:
                if data["title"] in have:
                    # keep the text current (e.g. Jira keys added after filing)
                    print(f"UPDATE (exists) C{have[data['title']]} S{suite_id}/{section_id}: {data['title']}")
                    if not args.dry_run:
                        call(url, user, key, f"update_case/{have[data['title']]}", data)
                    continue
                if args.dry_run:
                    print(f"NEW S{suite_id}/{section_id}: {data['title']}")
                    continue
                res = call(url, user, key, f"add_case/{section_id}", data)
                created[data["title"]] = res["id"]
                print(f"NEW C{res['id']} S{suite_id}/{section_id}: {data['title']}")
    if created:
        print({t: f"C{i}" for t, i in created.items()})


if __name__ == "__main__":
    main()
