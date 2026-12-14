"""Add the admin Speakers defect cases to TestRail (project 2, suite 7 'Admin Panel').

Source: speaker_admin_review_2026-12-07.json (wtv.sharestudio2.0 develop @4289f161,
code review, not executed in a browser). Findings already covered by an existing case
are mapped in EXISTING and get no new case:

    A1 -> C471/C473, A2 -> C468/C803, A4 -> C461/C563, A5 -> C464, A13 -> C477,
    A16 -> C462, A17 -> C467/C564, A19 -> C460

Every other finding gets one "Check ..." case that fails exactly on it.
  * Section 168 = Create Portal / Speakers / Functional
  * Section 169 = Create Portal / Speakers / UI

    python testrail_speaker_admin_cases.py --dry-run   # print, send nothing
    python testrail_speaker_admin_cases.py             # create the missing cases
    python testrail_speaker_admin_cases.py --map       # print finding -> case ids (after creation)

Re-running skips any case whose exact title already exists in its section. Nothing is
ever edited or deleted. Jira keys are filled into JIRA once the bugs are filed.
"""

import argparse
import json
import os

from testrail_upload import call, load_credentials

PROJECT_ID = 2
SUITE_ID = 7
FUNCTIONAL, UI = 168, 169
TEMPLATE_TEXT = 1
TYPE_FUNCTIONAL = 6
TYPE_REGRESSION = 9
TYPE_USABILITY = 12
PRIORITY = {"High": 3, "Medium": 2, "Low": 1}
HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW = os.path.join(HERE, "speaker_admin_review_2026-12-07.json")

EXISTING = {
    "SPK-A1": [471, 473], "SPK-A2": [468, 803], "SPK-A4": [461, 563], "SPK-A5": [464],
    "SPK-A13": [477], "SPK-A16": [462], "SPK-A17": [467, 564], "SPK-A19": [460],
}

# Filled in after the Jira bugs are filed (finding id -> CONST key).
JIRA = {f"SPK-A{n}": f"CONST-{2385 + n}" for n in range(1, 27)}  # filed 2026-12-07

PRE = ("Admin build from develop at 4289f161 or later. A dev portal of your own with the "
       "Speakers page open at /{portalId}/ourspeaker.")

NEW = {
    "SPK-A3": (FUNCTIONAL, "Check dragging a speaker while a search is active moves the speaker that was dragged"),
    "SPK-A6": (FUNCTIONAL, "Check the Edit modal does not show the previous speaker's uploaded image"),
    "SPK-A7": (FUNCTIONAL, "Check removing a speaker's picture in Edit and saving removes it"),
    "SPK-A8": (FUNCTIONAL, "Check pagination stays in sync after a delete, a page-size change and returning from Add Speaker"),
    "SPK-A9": (FUNCTIONAL, "Check the crop modal never applies the previous image's crop to a new upload"),
    "SPK-A10": (FUNCTIONAL, "Check the Agenda speaker picker lists every active speaker of the portal"),
    "SPK-A11": (FUNCTIONAL, "Check a double click on Edit Save sends only one update"),
    "SPK-A12": (FUNCTIONAL, "Check the Edit modal opens in the portal's main language for every speaker"),
    "SPK-A14": (FUNCTIONAL, "Check a speaker with no bio can be edited and saved"),
    "SPK-A15": (FUNCTIONAL, "Check closing the crop modal with X discards the selected image"),
    "SPK-A18": (UI, "Check the Add Language button opens the speaker in a second language"),
    "SPK-A20": (FUNCTIONAL, "Check creating a speaker without an image sends no file part"),
    "SPK-A21": (FUNCTIONAL, "Check deleting a speaker that is assigned to agenda sessions warns and leaves no dangling reference"),
    "SPK-A22": (FUNCTIONAL, "Check an unsaved drag order is kept or a warning is shown before it is discarded"),
    "SPK-A23": (FUNCTIONAL, "Check the Edit modal shows an error when the image is over the size limit"),
    "SPK-A24": (FUNCTIONAL, "Check an image smaller than 512x512px is rejected"),
    "SPK-A25": (UI, "Check the Speakers list, Edit modal and crop modal are usable by keyboard and screen reader"),
    "SPK-A26": (FUNCTIONAL, "Check fast page clicks always show the speakers of the selected page"),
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
            "type_id": TYPE_USABILITY if fid == "SPK-A25" else TYPE_REGRESSION,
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
