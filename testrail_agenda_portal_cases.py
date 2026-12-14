"""Add the portal Agenda cases to TestRail (project 2, suite 8 Portal Panel).

Source: agenda_portal_review_2026-12-07.json (portal origin/develop @6f00198c, code review).
The existing Agenda cases C344-C356 (section 62) and C411 (top-bar dropdown) are generic.
This script adds:
  * one case per defect AGP-1..AGP-10, which fails exactly on that defect;
  * behaviour cases per theme (Default / Modern / Material) that the generic cases don't cover.

Existing cases that stay in use next to the new ones (see EXISTING_CASES):
  AGP-3/AGP-10 -> C349, AGP-4 -> C350, AGP-6 -> C352, AGP-7 -> C348, AGP-9 -> C346, C411.

  * Section 140 'Agenda > Functional', section 141 'Agenda > UI'.

    python testrail_agenda_portal_cases.py --dry-run   # print, send nothing
    python testrail_agenda_portal_cases.py             # create the missing cases

Re-running skips any case whose exact title already exists in its section. Nothing is
ever edited or deleted. Defects: AGENDA_PORTAL_DEFECTS.md (Jira CONST-2440..2449, epic CONST-2414).
"""

import argparse

from testrail_upload import call, load_credentials

PROJECT_ID = 2
SUITE_ID = 8
SEC_FUNCTIONAL = 140
SEC_UI = 141
TEMPLATE_TEXT = 1
TYPE_FUNCTIONAL = 6
TYPE_REGRESSION = 9
TYPE_SECURITY = 10
TYPE_ACCESSIBILITY = 2
PRIORITY_LOW = 1
PRIORITY_MEDIUM = 2
PRIORITY_HIGH = 3

# Finding -> existing S8 cases that already touch the same check (kept, not duplicated).
EXISTING_CASES = {
    "AGP-1": [],
    "AGP-2": [],
    "AGP-3": [349],
    "AGP-4": [350],
    "AGP-5": [],
    "AGP-6": [352],
    "AGP-7": [348],
    "AGP-8": [],
    "AGP-9": [346, 411],
    "AGP-10": [349],
}


def p(*paragraphs):
    return "".join("<p>{}</p>".format(text) for text in paragraphs)


def case(title, pre, steps, expected, type_id=TYPE_FUNCTIONAL, priority=PRIORITY_MEDIUM,
         qa=None, jira=None):
    # QA id and Jira key go in the text, not `refs`, like the other case scripts.
    pre_html = (p(*pre)
                + (p(f"QA defect {qa}. See PyTestBasics/AGENDA_PORTAL_DEFECTS.md.") if qa else "")
                + (p(f"Jira: {jira}.") if jira else ""))
    return {
        "_qa": qa,
        "_jira": jira,
        "title": title,
        "type_id": type_id,
        "priority_id": priority,
        "custom_preconds": pre_html,
        "custom_steps": p(*steps),
        "custom_expected": p(*expected),
    }


ALL_THEMES = "The same agenda viewed on a Default, a Modern and a Material portal."
MODERN_MATERIAL = "A Modern or Material portal with an active agenda (live-event, break and breakout-room points)."
MODERN = "A Modern portal with an active agenda."
MATERIAL = "A Material portal with an active agenda."
DEFAULT = "A Default (flat) portal with an active agenda."
BREAKOUT = "One agenda point is a breakout room with two session links (two different sites)."

# --- one case per defect --------------------------------------------------------
DEFECT_CASES = [
    (SEC_FUNCTIONAL, case(
        "Check agenda times are correct when the agenda's timezone is in summer time and the visitor's is not",
        [ALL_THEMES,
         "Admin: agenda Event Date 15 Jun 2027 (created after May 2025), timezone Europe/London; live-event point 09:30-10:00.",
         "The browser/OS timezone is Asia/Dhaka (UTC+6, no DST)."],
        ["Open the agenda in each theme and read the point's time and zone label."],
        ["The point shows 14:30-15:00 in the visitor's zone (09:30 BST = 08:30 UTC), not 15:30-16:00, "
         "and the zone label matches the event date."],
        TYPE_FUNCTIONAL, PRIORITY_HIGH, qa="AGP-1", jira="CONST-2440")),
    (SEC_FUNCTIONAL, case(
        "Check the Material and Modern agenda page shows an error message when the agenda request fails",
        [MODERN_MATERIAL, "DevTools request blocking available."],
        ["Block GET agenda/api/v1/org/{org}/client/{client}/portal/{pid}/agenda?status=true.",
         "Open /<portalID>/agenda on a Material and on a Modern portal."],
        ["A translated error (or empty-state) message is shown; the page is not left blank or loading, "
         "and the console has no unhandled promise rejection."],
        TYPE_FUNCTIONAL, PRIORITY_MEDIUM, qa="AGP-2", jira="CONST-2441")),
    (SEC_UI, case(
        "Check the Material breakout button label says 'Breakout Session Links' once, in every language",
        [MATERIAL, BREAKOUT, "The portal has de, zh and zh_TW."],
        ["Open the agenda in en, de, zh and zh_TW and read the breakout button on that point."],
        ["The label shows the 'Session Links' text once (en 'Breakout Session Links'); the word Breakout is not doubled."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="AGP-3", jira="CONST-2442")),
    (SEC_UI, case(
        "Check the breakout and empty-agenda texts in Turkish and Finnish",
        [MODERN_MATERIAL, BREAKOUT, "The portal has tr and fi. A second portal with no active agenda, in tr."],
        ["Open the agenda in tr and fi and read the breakout button and modal title.",
         "Open the empty agenda in tr."],
        ["tr: Breakout is not 'Kaçmak'; 'Session Links' and 'No agenda found' are in Turkish. "
         "fi: 'Session Links' is in Finnish, not Spanish."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="AGP-4", jira="CONST-2443")),
    (SEC_UI, case(
        "Check the Modern agenda shows no Speaker heading on a live-event point without speakers",
        [MODERN, "A live-event point with a webcast and no speakers assigned."],
        ["Open /<portalID>/agenda and look at that point."],
        ["No 'Speaker' heading or empty avatar row is shown (as in Material and Default); the page renders without errors."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="AGP-5", jira="CONST-2444")),
    (SEC_UI, case(
        "Check the agenda page with no active agenda shows only the empty-state message",
        ["The Agenda page is ON, but the portal has no agenda (or all agendas are deactivated); Modern and Material."],
        ["Open /<portalID>/agenda on each theme."],
        ["Only 'No agenda found' is shown: no stray '0' (Modern) and no empty agenda dropdown (Material)."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="AGP-6", jira="CONST-2445")),
    (SEC_UI, case(
        "Check agenda point descriptions keep their paragraphs and line breaks",
        [ALL_THEMES, "A live-event point and a breakout point whose descriptions have 2 paragraphs and a line break."],
        ["Open the agenda in each theme (expand the point on Default, desktop and mobile width)."],
        ["The description shows the same paragraphs and line breaks as entered in the admin."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="AGP-7", jira="CONST-2446")),
    (SEC_UI, case(
        "Check the agenda can be used with the keyboard and a screen reader in every theme",
        [ALL_THEMES, "2+ active agendas and a breakout point.", "A second portal language."],
        ["Default: Tab to 'Agenda & Speakers' and open the agenda list with Enter; Tab to and open the expand cards.",
         "Modern: Tab to each agenda name and the breakout button/links; press Enter/Space.",
         "Material: inspect the agenda selector's accessible name; open the breakout modal and check the close label in the second language."],
        ["Every agenda, expand card and breakout link is focusable and opens with Enter/Space; the selector is "
         "announced as Agenda (not 'Default select example'); the close label is translated."],
        TYPE_ACCESSIBILITY, PRIORITY_MEDIUM, qa="AGP-8", jira="CONST-2447")),
    (SEC_FUNCTIONAL, case(
        "Check clicking 'Agenda & Speakers' in the Default top bar opens the agenda with 0, 1 and 2+ agendas",
        [DEFAULT, "Agenda page ON. Runs with 0, 1 and 2 active agendas; one agenda named 'iPhone launch day'.",
         "DevTools Network open."],
        ["Click (and on mobile, tap) 'Agenda & Speakers' for each count.",
         "Hover the menu 3 times and count the agenda list requests.",
         "Read the agenda names in the dropdown."],
        ["The click opens the agenda page every time (first/current agenda, or the empty state); the list is "
         "requested once, not on every hover; names are shown as entered ('iPhone launch day')."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="AGP-9", jira="CONST-2448")),
    (SEC_FUNCTIONAL, case(
        "Check each breakout and speaker link opens in its own new tab without window.opener",
        [ALL_THEMES, BREAKOUT, "A speaker with a website link on an agenda point (Default presenter card)."],
        ["Click the first session link, return to the portal tab, click the second.",
         "On a Default portal open a speaker link from the presenter card.",
         "In each opened tab run window.opener in the DevTools console."],
        ["Each link opens in a separate new tab (the second does not replace the first); window.opener is null."],
        TYPE_SECURITY, PRIORITY_LOW, qa="AGP-10", jira="CONST-2449")),
]

# --- regular behaviour per theme -------------------------------------------------
BEHAVIOUR_CASES = [
    (SEC_FUNCTIONAL, case(
        "Check agenda times are converted to the visitor's timezone and labelled with it",
        [ALL_THEMES, "Agenda timezone America/New_York, Event Date 15 Jan 2027 (winter, so no zone is in summer time); a point 10:00-11:00.",
         "Visitor browser timezones: Europe/Berlin, then Asia/Kolkata."],
        ["Open the agenda in each theme under each visitor timezone."],
        ["The point is shown in the visitor's local time (e.g. 16:00-17:00 in Berlin, 20:30-21:30 in Kolkata) "
         "with the visitor's zone label, identically in all themes."])),
    (SEC_FUNCTIONAL, case(
        "Check the Material agenda selector switches between agendas",
        [MATERIAL, "2+ active agendas with different points."],
        ["Open /<portalID>/agenda and pick each agenda in the selector."],
        ["Every active agenda is listed; picking one shows its own points and the selector shows its name."])),
    (SEC_FUNCTIONAL, case(
        "Check the Modern agenda name tabs switch between agendas",
        [MODERN, "2+ active agendas with different points."],
        ["Open /<portalID>/agenda and click each agenda name."],
        ["Every active agenda name is shown; the clicked one is highlighted and its points are listed."])),
    (SEC_FUNCTIONAL, case(
        "Check the breakout links modal lists every session of a breakout point (Modern and Material)",
        [MODERN_MATERIAL, "A breakout point with 3 sessions, each with a name and link."],
        ["Open the agenda and click the breakout button on that point.", "Close the modal and reopen it."],
        ["The modal lists all 3 session names with their links, and reopens each time."])),
    (SEC_UI, case(
        "Check break points show only time and title in every theme",
        [ALL_THEMES, "A Break point between two live-event points."],
        ["Open the agenda in each theme."],
        ["The break shows its time and title, with no speaker block, breakout button or empty description, and stays in time order."])),
    (SEC_FUNCTIONAL, case(
        "Check the Agenda menu item and page follow the Agenda toggle in Modern and Material",
        [MODERN_MATERIAL, "A logged-in visitor (or a return visit to an open portal)."],
        ["Switch the Agenda page ON and open the portal.", "Switch it OFF and reload; open /<portalID>/agenda directly."],
        ["ON: the Agenda menu item is shown and opens the page. OFF: no menu item, and the URL redirects to /home."])),
]

TARGETS = [(SEC_FUNCTIONAL, "Agenda > Functional"), (SEC_UI, "Agenda > UI")]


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

    groups = [("defect", DEFECT_CASES), ("behaviour", BEHAVIOUR_CASES)]
    for section, label in TARGETS:
        items = [(kind, c) for kind, lst in groups for s, c in lst if s == section]
        print(f"\nSuite {SUITE_ID}, section {section} ({label}): {len(items)} case(s)")
        for kind, c in items:
            tag = f"{c['_qa']} {c['_jira']}" if c["_qa"] else kind
            reuse = EXISTING_CASES.get(c["_qa"]) if c["_qa"] else None
            extra = f"  (also existing: {', '.join('C%d' % i for i in reuse)})" if reuse else ""
            print(f"  - [{tag}] {c['title']}{extra}")
    if args.dry_run:
        print("\n--dry-run: nothing was sent to TestRail.")
        return

    url, user, key = load_credentials()
    for section, label in TARGETS:
        print(f"\nSuite {SUITE_ID}, section {section} ({label})")
        already = existing_titles(url, user, key, section)
        for _, lst in groups:
            for s, c in lst:
                if s != section:
                    continue
                if c["title"] in already:
                    print(f"  skip (exists) C{already[c['title']]}  {c['title']}")
                    continue
                payload = {k: v for k, v in c.items() if not k.startswith("_")}
                result = call(url, user, key, f"add_case/{section}", {"template_id": TEMPLATE_TEXT, **payload})
                print(f"  C{result['id']}  [{c['_qa'] or 'behaviour'}]  {c['title']}")


if __name__ == "__main__":
    main()
