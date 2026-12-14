"""Add the portal Speakers cases to TestRail (project 2, suite 8 Portal Panel).

Source: speaker_portal_review_2026-12-07.json (portal origin/develop @6f00198c, code review).
The existing Speakers cases C357-C365 are generic. This script adds:
  * one case per defect SPK-P1..P19, which fails exactly on that defect
    (SPK-P12 is already covered by C364 'Check the speaker photo fallback');
  * behaviour cases per theme (Default / Modern / Material) that the generic cases don't cover.

  * Section 142 'Speakers > Functional', section 143 'Speakers > UI'.

    python testrail_speaker_portal_cases.py --dry-run   # print, send nothing
    python testrail_speaker_portal_cases.py             # create the missing cases

Re-running skips any case whose exact title already exists in its section. Nothing is
ever edited or deleted. Defects: SPEAKER_PORTAL_DEFECTS.md (Jira keys added once filed).
"""

import argparse

from testrail_upload import call, load_credentials

PROJECT_ID = 2
SUITE_ID = 8
SEC_FUNCTIONAL = 142
SEC_UI = 143
TEMPLATE_TEXT = 1
TYPE_FUNCTIONAL = 6
TYPE_REGRESSION = 9
TYPE_SECURITY = 10
TYPE_ACCESSIBILITY = 2
PRIORITY_LOW = 1
PRIORITY_MEDIUM = 2
PRIORITY_HIGH = 3


def p(*paragraphs):
    return "".join("<p>{}</p>".format(text) for text in paragraphs)


def case(title, pre, steps, expected, type_id=TYPE_FUNCTIONAL, priority=PRIORITY_MEDIUM,
         qa=None, jira=None):
    # QA id and Jira key go in the text, not `refs`, like the other case scripts.
    pre_html = (p(*pre)
                + (p(f"QA defect {qa}. See PyTestBasics/SPEAKER_PORTAL_DEFECTS.md.") if qa else "")
                + (p(f"Jira: {jira}.") if jira else ""))
    return {
        "_qa": qa,
        "title": title,
        "type_id": type_id,
        "priority_id": priority,
        "custom_preconds": pre_html,
        "custom_steps": p(*steps),
        "custom_expected": p(*expected),
    }


MODERN_MATERIAL = "A Modern or Material portal with at least 3 speakers (photo, job title, bio, website, LinkedIn)."
DEFAULT = "A Default (flat) portal with an active agenda whose live-event points have speakers assigned."
TWO_LANG = "The portal has a second language (e.g. es) with speaker translations."
FRESH = "A fresh incognito window with no portal cookies."

# --- one case per defect --------------------------------------------------------
DEFECT_CASES = [
    (SEC_FUNCTIONAL, case(
        "Check the Speakers page redirects to home when Speakers is disabled, on the first visit to an open portal",
        [MODERN_MATERIAL, "The portal is open (no registration or login). Speakers is switched OFF in the admin.", FRESH],
        ["Open /<portalID>/speakers directly.", "Reload the page."],
        ["Both times the visitor is redirected to /<portalID>/home and no speaker is shown."],
        TYPE_SECURITY, PRIORITY_HIGH, qa="SPK-P1")),
    (SEC_FUNCTIONAL, case(
        "Check the Default presenter panel still shows the other speakers when one assigned speaker was deleted",
        [DEFAULT, "One agenda point has 2+ speakers; delete one of them in the admin (Our Speakers)."],
        ["Open Agenda & Speakers and expand the presenter card of that agenda point."],
        ["The remaining speakers are listed. The panel is not left empty and the console has no unhandled promise rejection."],
        TYPE_FUNCTIONAL, PRIORITY_HIGH, qa="SPK-P2")),
    (SEC_FUNCTIONAL, case(
        "Check the Speakers page lists every active speaker when the portal has more than one API page of speakers",
        [MODERN_MATERIAL, "The portal has 25+ active speakers and one inactive or deleted speaker."],
        ["Open the Speakers page and count the cards.", "Check the speaker list request in DevTools (pageNo, pageSize, status)."],
        ["All active speakers are shown in admin order; the inactive or deleted one is not shown."],
        TYPE_FUNCTIONAL, PRIORITY_MEDIUM, qa="SPK-P3")),
    (SEC_FUNCTIONAL, case(
        "Check a partly translated speaker falls back to the default-language job title and bio",
        [MODERN_MATERIAL, TWO_LANG, "One speaker has an es translation for the bio only (job title left empty)."],
        ["Open Speakers in es (Modern and Material), the agenda speaker modal, and on a Default portal the presenter panel."],
        ["The job title is shown in the default language instead of blank, everywhere."],
        TYPE_FUNCTIONAL, PRIORITY_MEDIUM, qa="SPK-P4")),
    (SEC_FUNCTIONAL, case(
        "Check the Speakers page shows an error state when the speaker or agenda request fails",
        [MODERN_MATERIAL, "DevTools request blocking available."],
        ["Block the speaker list request and open Speakers (Modern, Material).",
         "Unblock it, block the agenda request and open Speakers (Material)."],
        ["An error message with a retry is shown, not 'No Speaker Found', a blank page or an endless loader."],
        TYPE_FUNCTIONAL, PRIORITY_MEDIUM, qa="SPK-P5")),
    (SEC_UI, case(
        "Check the agenda speaker modal keeps the bio paragraphs and line breaks",
        [MODERN_MATERIAL, "A speaker whose bio has 2 paragraphs and a line break, assigned to an agenda point."],
        ["Open Agenda and click the speaker avatar to open the modal."],
        ["The bio shows the same paragraphs and line breaks as on the Speakers page."],
        TYPE_FUNCTIONAL, PRIORITY_MEDIUM, qa="SPK-P6")),
    (SEC_FUNCTIONAL, case(
        "Check the Default Agenda & Speakers page follows the Speakers toggle as well as the Agenda toggle",
        [DEFAULT],
        ["Switch Speakers OFF, Agenda ON: check the top bar and the presenter cards.",
         "Switch Speakers ON, Agenda OFF: open /<portalID>/agenda-speakers."],
        ["Speaker content follows the Speakers toggle independently of Agenda, as in Modern/Material (CONST-1342/1363)."],
        TYPE_FUNCTIONAL, PRIORITY_MEDIUM, qa="SPK-P7")),
    (SEC_UI, case(
        "Check the 'No Speaker Found' message is translated in every portal language",
        [MODERN_MATERIAL, "A portal with no speakers and languages de, es, zh."],
        ["Open Speakers in each language."],
        ["The empty-state text is in the visitor's language."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="SPK-P8")),
    (SEC_UI, case(
        "Check the Speakers menu label is translated correctly in zh, zh_TW, fi, ja, pt, sv and tr",
        [MODERN_MATERIAL, "No custom menu label is set for Speakers."],
        ["Open the portal in each of the listed languages and read the Speakers menu item."],
        ["zh/zh_TW show 讲者 / 講者 (not 扬声器 / 揚聲器, which means loudspeaker); fi/ja/pt/sv/tr show their own word, not English."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="SPK-P9")),
    (SEC_UI, case(
        "Check the Default top-bar Agenda & Speakers label with custom menu labels in a second language",
        [DEFAULT, TWO_LANG, "Custom es menu label set for Agenda only, not for Speakers."],
        ["Open the portal in es and read the Agenda & Speakers menu item."],
        ["The label is fully in es with no English ' and ' and no blank half (e.g. falls back to the translated 'Speakers')."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="SPK-P10")),
    (SEC_UI, case(
        "Check the Material session filter 'All' option is translated",
        ["A Material portal with speakers.", TWO_LANG],
        ["Open Speakers in es and open the session filter."],
        ["The 'All' option is in es."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="SPK-P11")),
    (SEC_UI, case(
        "Check the Speakers page browser tab title says Speakers",
        [MODERN_MATERIAL],
        ["Open /<portalID>/speakers and read the browser tab title."],
        ["The title is 'Speakers' (translated), not 'Agenda & Speakers'."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="SPK-P13")),
    (SEC_FUNCTIONAL, case(
        "Check the Default Agenda & Speakers page shows a message when the agenda is empty or fails to load",
        [DEFAULT],
        ["Use an active agenda with no points and open Agenda & Speakers.",
         "Block the agenda request in DevTools and reload."],
        ["A 'No agenda found' or error message is shown instead of a white page."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="SPK-P14")),
    (SEC_UI, case(
        "Check the Default desktop 'No Description' text is translated",
        [DEFAULT, TWO_LANG, "An agenda point without a description."],
        ["Open Agenda & Speakers in es at desktop width and expand that point's title."],
        ["'No Description' is in es, as it already is at mobile width."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="SPK-P15")),
    (SEC_UI, case(
        "Check no 'No Speaker Found' message flashes while the speakers load",
        [MODERN_MATERIAL, "DevTools network throttling (Slow 3G)."],
        ["Open the Speakers page with throttling on."],
        ["A loader is shown until the speakers arrive; 'No Speaker Found' never appears."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="SPK-P16")),
    (SEC_UI, case(
        "Check the agenda Speaker / Speakers labels and Agenda & Speakers texts are translated in every locale",
        ["Portals in de, fr, it, zh, zh_TW, tr, fi, ja, pt, sv."],
        ["Modern/Material: open Agenda on a point with 1 speaker and one with 2+.",
         "Default: open Agenda & Speakers in fi/ja/pt/sv and expand a presenter card."],
        ["'Speaker'/'Speakers', title, Presenter, Learn More, Read More, No Description and Loading are in the visitor's language."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="SPK-P17")),
    (SEC_UI, case(
        "Check speaker links and avatars can be used with the keyboard and a screen reader",
        [MODERN_MATERIAL],
        ["Tab through a speaker card, the agenda speaker avatars and the speaker modal; press Enter on each.",
         "Inspect the image alt texts and the modal close button label in a second language."],
        ["Website/LinkedIn links and avatars are focusable and open with Enter; alt text is the speaker's name; the close label is translated."],
        TYPE_ACCESSIBILITY, PRIORITY_LOW, qa="SPK-P18")),
    (SEC_FUNCTIONAL, case(
        "Check the Speakers menu and page follow only the Speakers toggle in Material and Modern",
        ["The same portal viewed as Material and as Modern, Speakers ON then OFF."],
        ["Compare the menu item and /<portalID>/speakers in both themes for each toggle state."],
        ["Both themes show or hide the menu the same way, and the page is reachable only when Speakers is ON (no hard-coded per-portal exception)."],
        TYPE_FUNCTIONAL, PRIORITY_LOW, qa="SPK-P19")),
]

# --- regular behaviour per theme -------------------------------------------------
BEHAVIOUR_CASES = [
    (SEC_FUNCTIONAL, case(
        "Check the Speakers menu item shows and hides with the Speakers toggle (Modern and Material)",
        [MODERN_MATERIAL, "A logged-in visitor (or a return visit to an open portal)."],
        ["Switch Speakers ON and open the portal.", "Switch Speakers OFF and reload; open /<portalID>/speakers."],
        ["ON: the menu item is shown and opens the page. OFF: no menu item, and the URL redirects to /home."])),
    (SEC_FUNCTIONAL, case(
        "Check /speakers redirects to Agenda & Speakers on a Default portal",
        [DEFAULT],
        ["Open /<portalID>/speakers."],
        ["The visitor lands on /<portalID>/agenda-speakers, keeping the language prefix."])),
    (SEC_FUNCTIONAL, case(
        "Check the Speakers page sends a visitor without access to registration or login",
        [MODERN_MATERIAL, "The portal requires registration (and a second portal that requires login).", FRESH],
        ["Open /<portalID>/speakers directly on each portal."],
        ["Registration portal: redirect to /registration. Login portal: redirect to /login. No speaker data is shown."],
        TYPE_SECURITY, PRIORITY_HIGH)),
    (SEC_FUNCTIONAL, case(
        "Check the Speakers page keeps the visitor's language in every redirect",
        [MODERN_MATERIAL, TWO_LANG],
        ["Open /es/<portalID>/speakers with Speakers OFF, on a registration portal, and on a Default portal."],
        ["Each redirect target keeps the /es prefix."])),
    (SEC_FUNCTIONAL, case(
        "Check the Material session filter shows only the speakers of the chosen session",
        ["A Material portal with 2 sessions in the agenda, each with different speakers (PR #1105)."],
        ["Open Speakers, pick session 1, then session 2, then All."],
        ["Each session shows only its own speakers, with name and job title; All shows every speaker."])),
    (SEC_UI, case(
        "Check the Modern speakers carousel with 1, 3 and 6 speakers",
        ["A Modern portal; change the number of active speakers between runs."],
        ["Open Speakers with 1, 3 and 6 speakers; use the carousel arrows at desktop and mobile widths."],
        ["Cards are centred when there are fewer than 4; with 6 the carousel scrolls through all of them."])),
    (SEC_FUNCTIONAL, case(
        "Check the speaker website and LinkedIn icons open the right links in a new tab",
        [MODERN_MATERIAL, "One speaker's website is saved without http(s)://, another with https://."],
        ["Click the website and LinkedIn icons on the Speakers page and in the agenda speaker modal."],
        ["Each opens the saved URL in a new tab; a URL without a scheme gets https://. Icons are hidden when a link is empty."])),
    (SEC_FUNCTIONAL, case(
        "Check the Default presenter panel shows every speaker of an agenda point with photo, job title and bio",
        [DEFAULT],
        ["Open Agenda & Speakers and expand the presenter card of a point with 3+ speakers."],
        ["Every assigned speaker is listed with photo, name, job title, bio (line breaks kept) and link icons."])),
    (SEC_FUNCTIONAL, case(
        "Check the agenda speaker modal shows the speaker's photo, name, job title, bio and links (Modern and Material)",
        [MODERN_MATERIAL, "A speaker with every field filled, assigned to an agenda point."],
        ["Open Agenda, click the speaker's avatar, then close the modal and open it again."],
        ["The modal shows all fields of that speaker and reopens each time."])),
    (SEC_FUNCTIONAL, case(
        "Check speakers are shown in the order set in the admin",
        [MODERN_MATERIAL, "Re-order the speakers in the admin (Our Speakers drag and drop)."],
        ["Open Speakers (Modern and Material)."],
        ["The portal order matches the admin order (admin-side cause tracked as SPK-A2)."])),
    (SEC_FUNCTIONAL, case(
        "Check a speaker edit in the admin shows on the portal after a reload",
        [MODERN_MATERIAL],
        ["Change a speaker's job title and bio in the admin.", "Reload Speakers and the agenda speaker modal."],
        ["Both show the new values."])),
]

TARGETS = [(SEC_FUNCTIONAL, "Speakers > Functional"), (SEC_UI, "Speakers > UI")]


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
            print(f"  - [{c['_qa'] or kind}] {c['title']}")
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
