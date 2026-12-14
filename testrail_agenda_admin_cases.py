"""Add the admin Agenda defect cases to TestRail (project 2, suite 7 'Admin Panel').

Source: agenda_admin_review_2026-12-07.json (wtv.sharestudio2.0 develop @4289f161,
code review, not executed in a browser). Findings already covered by an existing case
are mapped in EXISTING and get no new case:

    AGA11 -> C497, AGA14 -> C499, AGA15 -> C494

Every other finding gets one "Check ..." case that fails exactly on it.
  * Section 170 = Create Portal / Agenda / Functional
  * Section 171 = Create Portal / Agenda / UI

    python testrail_agenda_admin_cases.py --dry-run   # print, send nothing
    python testrail_agenda_admin_cases.py             # create the missing cases
    python testrail_agenda_admin_cases.py --map       # print finding -> case ids (after creation)

Re-running skips any case whose exact title already exists in its section. Nothing is
ever edited or deleted. Jira: AGA<n> = CONST-(2414+n), epic CONST-2414.
"""

import argparse
import json
import os

from testrail_upload import call, load_credentials

PROJECT_ID = 2
SUITE_ID = 7
FUNCTIONAL, UI = 170, 171
TEMPLATE_TEXT = 1
TYPE_FUNCTIONAL = 6
TYPE_REGRESSION = 9
TYPE_USABILITY = 12
PRIORITY = {"High": 3, "Medium": 2, "Low": 1}
HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW = os.path.join(HERE, "agenda_admin_review_2026-12-07.json")

EXISTING = {"AGA11": [497], "AGA14": [499], "AGA15": [494]}

# Filled in after the Jira bugs are filed (finding id -> CONST key).
JIRA = {f"AGA{n}": f"CONST-{2414 + n}" for n in range(1, 24)}  # filed 2026-12-07, epic CONST-2414

PRE = ("Admin build from develop at 4289f161 or later. A dev portal of your own with the "
       "Agenda step open at /{portalId}/agenda.")

NEW = {
    "AGA1": (FUNCTIONAL, "Check Save & Next keeps a hidden Agenda page hidden and the switch label matches the switch"),
    "AGA2": (FUNCTIONAL, "Check after deleting an agenda the shown tab is the agenda that new points are added to"),
    "AGA3": (FUNCTIONAL, "Check the Edit Agenda modal opens and closes on the first click after a delete or a cancelled delete"),
    "AGA4": (FUNCTIONAL, "Check the Edit Agenda on/off switch shows the value that is saved"),
    "AGA5": (FUNCTIONAL, "Check a translated agenda name with &, # and + is saved exactly as typed"),
    "AGA6": (FUNCTIONAL, "Check a failed save keeps the agenda modal open with the entered data"),
    "AGA7": (FUNCTIONAL, "Check an agenda point cannot be saved with an end time before its start time"),
    "AGA8": (FUNCTIONAL, "Check editing or removing a break-out session after a removal changes only that session"),
    "AGA9": (FUNCTIONAL, "Check Cancel in Edit Agenda Point discards break-out session changes"),
    "AGA10": (FUNCTIONAL, "Check Edit Agenda and Edit Agenda Point always open in the main language and a Break can be edited"),
    "AGA12": (FUNCTIONAL, "Check a double click on Edit Agenda Save sends only one update"),
    "AGA13": (FUNCTIONAL, "Check the agendas load when the speaker list fails to load"),
    "AGA16": (FUNCTIONAL, "Check valid https break-out links with hash routes, query URLs or @ paths are accepted"),
    "AGA17": (FUNCTIONAL, "Check an http:// break-out link opens the right address"),
    "AGA18": (FUNCTIONAL, "Check an agenda name of only spaces is rejected"),
    "AGA19": (FUNCTIONAL, "Check editing an agenda point keeps it displayed on the portal (displayStatus kept)"),
    "AGA20": (UI, "Check agenda tabs switch from anywhere on the tab and with the keyboard"),
    "AGA21": (UI, "Check the Agenda page and modals are usable by keyboard and screen reader"),
    "AGA22": (UI, "Check the agenda point delete icon is labelled Delete Agenda Point"),
    "AGA23": (FUNCTIONAL, "Check the Agenda page renders when a point has no start time or no session list"),
}


def p(*paragraphs):
    return "".join("<p>{}</p>".format(text) for text in paragraphs)


def build_cases():
    findings = {f["id"]: f for f in json.load(open(REVIEW, encoding="utf-8"))["findings"]}
    out = []
    for fid, (section, title) in NEW.items():
        f = findings[fid]
        pre = [PRE, f"QA defect {fid}: {f['title']}. Code: wtv.sharestudio2.0 {f['file_line']}."]
        if JIRA.get(fid):
            pre.append(f"Jira: {JIRA[fid]}.")
        out.append((section, fid, {
            "title": title,
            "type_id": TYPE_USABILITY if fid == "AGA21" else TYPE_REGRESSION,
            "priority_id": PRIORITY[f["severity"]],
            "custom_preconds": p(*pre),
            "custom_steps": p(f["steps"]),
            "custom_expected": p(f["expected"]),
        }))
    return out


def existing_titles(url, user, key, section_id):
    data = call(url, user, key, f"get_cases/{PROJECT_ID}&suite_id={SUITE_ID}&section_id={section_id}")
    cases = data.get("cases", data) if isinstance(data, dict) else data
    return {c["title"]: c["id"] for c in cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print and send nothing.")
    parser.add_argument("--map", action="store_true", help="Print finding -> case ids as JSON.")
    args = parser.parse_args()
    cases = build_cases()

    if args.dry_run:
        for section, fid, c in cases:
            print(f"  [{section}] {fid:8} P{c['priority_id']}  {c['title']}")
        print(f"\n{len(cases)} new case(s); {len(EXISTING)} finding(s) mapped to existing cases.")
        print("--dry-run: nothing was sent to TestRail.")
        return

    url, user, key = load_credentials()
    titles = {s: existing_titles(url, user, key, s) for s in (FUNCTIONAL, UI)}
    mapping = dict(EXISTING)
    for section, fid, c in cases:
        if c["title"] in titles[section]:
            cid = titles[section][c["title"]]
            if not args.map:
                print(f"  skip (exists) C{cid}  {c['title']}")
        else:
            if args.map:
                continue
            cid = call(url, user, key, f"add_case/{section}", {"template_id": TEMPLATE_TEXT, **c})["id"]
            print(f"  C{cid}  {fid}  {c['title']}")
        mapping[fid] = [cid]
    if args.map:
        print(json.dumps(mapping, indent=1))


if __name__ == "__main__":
    main()
