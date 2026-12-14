"""TestRail cases added after the 12 Dec 2026 prod pages pass (custom pages, navigation/help, resources).

Idempotent: a case whose title already exists in its section is not added again.
Writes the case ids to testrail_pages_prod_ids.json.
Run:  ..\\venv\\Scripts\\python testrail_pages_prod_cases.py [--dry-run]
"""
import argparse
import json

from testrail_upload import call, load_credentials

PROJECT_ID = 2
TYPE_FUNCTIONAL, PRIORITY_MEDIUM, PRIORITY_HIGH = 6, 2, 3
S7_CREATE_NEW_PAGE = 57      # Create Portal > Create New Page (had no cases)
S7_RESOURCES_FUNC = 172      # Create Portal > Resources > Functional
S8_CUSTOM_PAGE_FUNC = 148    # Custom Page > Functional
S8_RESOURCES_FUNC = 144      # Resources > Functional
S8_NAV_SECTION = "Navigation, Help & Footer"
HARNESS = "PyTestBasics/prod_run_20261212/prodpages.py"


def p(*xs):
    return "\n".join(xs)


def case(key, title, pre, steps, expected, priority=PRIORITY_MEDIUM):
    return key, {"title": title, "type_id": TYPE_FUNCTIONAL, "priority_id": priority,
                 "custom_preconds": p(*pre, f"Automated by {HARNESS}."),
                 "custom_steps": p(*steps), "custom_expected": p(*expected)}


ADMIN_PORTAL = "Admin logged in; a portal of your own."
S7_CNP = [
    case("CNP1", "Check Create Page requires a page name and an https iframe URL",
         [ADMIN_PORTAL],
         ["1. Open Create New Page from the sidebar.", "2. Click Create Page with both fields empty.",
          "3. Enter a name and an http:// URL; click Create Page.", "4. Change it to an https:// URL; click Create Page."],
         ["2. 'Required' under Page Name and Iframe URL.", "3. Toast 'HTTPS is required for this URL field!'; nothing created.",
          "4. Toast 'New page created successfully!'; the page appears in the sidebar."]),
    case("CNP2", "Check Create Page still works after the Create New Page screen is refreshed",
         [ADMIN_PORTAL],
         ["1. Open Create New Page from the sidebar, then press F5 (or open /{portalId}/createnewpage directly).",
          "2. Enter a name and an https URL; click Create Page."],
         ["2. The page is created ('New page created successfully!'), exactly as without the refresh."]),
    case("CNP3", "Check the custom page Page Visible switch saves at once and its label matches after a reload",
         [ADMIN_PORTAL, "A custom page exists."],
         ["1. Open the page's edit screen; switch Page Visible off.", "2. Reload the edit screen."],
         ["1. Toast 'Page updated successfully!'; the page is hidden (active=false).",
          "2. The switch is off and its label reads 'Page Not Visible'."]),
    case("CNP4", "Check Restrict page access requires a password and message and saves them",
         [ADMIN_PORTAL, "A custom page exists."],
         ["1. On its edit screen switch Restrict page access on; click Save with the fields empty.",
          "2. Fill Password and Restricted access message; click Save."],
         ["1. 'Required!' under both fields; nothing is sent.",
          "2. Toast 'Page updated successfully!'; the page is saved with restricted=true."], PRIORITY_HIGH),
    case("CNP5", "Check the restricted-page password field is masked",
         [ADMIN_PORTAL, "A custom page with Restrict page access on."],
         ["1. Type a password into the Password field."],
         ["1. The characters are masked (input type=password)."]),
]
S7_RES = [
    case("RES1", "Check adding a resource shows a success message",
         [ADMIN_PORTAL],
         ["1. Resources > + Add Resource; Upload Document with a PDF, Title and Description; Save."],
         ["1. The modal closes, the row appears and a success toast is shown."]),
]
VISITOR = "Open portal (no registration/login) with the page switched on; check in Default, Material and Modern."
S8_CP = [
    case("CP1", "Check a restricted custom page asks for the password and shows the access message",
         [VISITOR, "A custom page with Restrict page access on, a password and an access message."],
         ["1. Open the custom page from the menu."],
         ["1. The access message, a password box and Submit are shown; the page content (iframe) is not loaded."], PRIORITY_HIGH),
    case("CP2", "Check a wrong password is refused and the right password opens a restricted custom page",
         [VISITOR, "A restricted custom page with a plain password (letters and digits)."],
         ["1. Enter a wrong password; Submit.", "2. Enter the right password; Submit."],
         ["1. 'Sorry password is wrong. please try again'; content stays hidden.", "2. The page content (iframe) opens."], PRIORITY_HIGH),
    case("CP3", "Check a restricted-page password containing #, & or + opens the page",
         [VISITOR, "A restricted custom page with password 'Locked#2026'."],
         ["1. Enter 'Locked#2026'; Submit."],
         ["1. The page content opens (the password reaches the API unchanged)."]),
]
S8_NAV = [
    case("NAV1", "Check the menu lists every switched-on page and the active custom pages in every theme",
         [VISITOR, "Agenda, Speakers, Resources, Video Library on; two custom pages."],
         ["1. Open the portal in Default, Material and Modern."],
         ["1. Default: Sessions, Agenda and Speakers (with each agenda in its drop-down), Resources, Video Library and both custom pages.",
          "Material/Modern: Sessions, Agenda, Speakers, Resources, Video Library and both custom pages."]),
    case("NAV2", "Check switched-off pages leave the menu and their URLs redirect away, also on a first visit",
         [VISITOR, "Switch off Agenda, Speakers, Resources, Video Library and one custom page."],
         ["1. Reload the portal: read the menu.", "2. With a cookie (after one page view) open each switched-off page's URL.",
          "3. In a fresh browser (no cookies) open /speakers and /resources directly."],
         ["1. None of the switched-off pages is in the menu.", "2. Each URL redirects away.",
          "3. Also redirects away; the content is not shown."], PRIORITY_HIGH),
    case("NAV3", "Check the Help button opens the support form in every theme",
         [VISITOR],
         ["1. Default: click Help (bottom right). Material: the ? icon in the header. Modern: the ? icon in the footer."],
         ["1. A modal opens with the support form (wtv-support.freshdesk.com)."]),
    case("NAV4", "Check the Default footer image is shown",
         [VISITOR, "Default theme."],
         ["1. Open any main page."], ["1. The footer image ('Main Footer') is shown."]),
]
S8_RES = [
    case("RESP1", "Check the resources page shows a message when there are no resources",
         [VISITOR, "Resources on, no resources added."],
         ["1. Open /resources in each theme."], ["1. A 'no resources' message is shown, not a blank page."]),
]


def titles_in(creds, suite, section_id):
    url, user, key = creds
    r = call(url, user, key, f"get_cases/{PROJECT_ID}&suite_id={suite}&section_id={section_id}&limit=250")
    return {c["title"]: c["id"] for c in r.get("cases", [])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    creds = load_credentials()
    url, user, key = creds
    secs = call(url, user, key, f"get_sections/{PROJECT_ID}&suite_id=8")
    secs = secs.get("sections", secs) if isinstance(secs, dict) else secs
    nav = [s for s in secs if s["name"] == S8_NAV_SECTION]
    if nav:
        nav_id = nav[0]["id"]
    elif a.dry_run:
        nav_id = None
    else:
        nav_id = call(url, user, key, f"add_section/{PROJECT_ID}", {"suite_id": 8, "name": S8_NAV_SECTION})["id"]
    ids = {}
    for suite, sec, cases in ((7, S7_CREATE_NEW_PAGE, S7_CNP), (7, S7_RESOURCES_FUNC, S7_RES), (8, S8_CUSTOM_PAGE_FUNC, S8_CP),
                              (8, nav_id, S8_NAV), (8, S8_RESOURCES_FUNC, S8_RES)):
        have = titles_in(creds, suite, sec) if sec else {}
        for k, data in cases:
            if data["title"] in have:
                ids[k] = have[data["title"]]
            elif a.dry_run:
                print("would add", suite, sec, data["title"])
            else:
                ids[k] = call(url, user, key, f"add_case/{sec}", data)["id"]
            print(k, ids.get(k), data["title"])
    if not a.dry_run:
        json.dump(ids, open("testrail_pages_prod_ids.json", "w"), indent=1)


if __name__ == "__main__":
    main()
