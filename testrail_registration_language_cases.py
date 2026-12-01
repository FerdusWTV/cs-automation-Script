"""Create the per-language registration test cases in TestRail (project 2 / suite 8).

Regression cover for the portal defect where a registration page in a NON-default
language validated the DEFAULT language's field list instead of the fields it
showed. Source, read out of the portal (C:\\Users\\User\\wtv.sharestudio-portal):

    components/Theme/Shared/AuthScope/useRegistrationScope.js
        schemaFields  = registrationInputs                     (always the default list)
        renderFields  = core 3 + registrationInputForLanguage[locale]  (what is drawn)
    components/Theme/{Default,Material,Modern}/Registration/index.js
        createSchema(scope.schemaFields)   -> a required default-language extra
                                              ('pas' from 'País') is required on /en,
                                              where it is never on the page
        determineColumnSize                -> appends registrationInputForLanguage[locale]
                                              to the list it is given

Effect: on /en every submit fails with "Please complete all fields before
proceeding" while no visible field is flagged, and the English required extras are
not validated at all. /es (the default) works, which is why it reached production.

The existing C273 only checks which fields RENDER, which passed throughout. These
cases cover what was missing: submitting, and validating, in each language.

    python testrail_registration_language_cases.py --dry-run   # print, send nothing
    python testrail_registration_language_cases.py             # create section + cases

Re-running reuses the sub-section if its name exists and skips any case whose exact
title already exists in it. Nothing is ever edited or deleted.
"""

import argparse

from testrail_upload import call, load_credentials

PROJECT_ID = 2           # Connect Studio
SUITE_ID = 8             # Portal Panel
PARENT_SECTION_ID = 60   # existing top-level 'Registration'
SECTION_NAME = "Language-Specific Registration Fields"

TEMPLATE_TEXT = 1
# Read from get_case_types / get_priorities on this instance.
TYPE_FUNCTIONAL = 6
TYPE_REGRESSION = 9
TYPE_USABILITY = 12
PRIORITY_MEDIUM = 2
PRIORITY_HIGH = 3
PRIORITY_CRITICAL = 4


def p(*paragraphs):
    """TestRail's text fields are HTML; the suite's existing cases use <p>."""
    return "".join("<p>{}</p>".format(text) for text in paragraphs)


PRE = p(
    "A published portal with registration enabled, default language Spanish and "
    "additional language English (any default + additional pair works the same way).",
    "In the studio's registration form builder, the Spanish form has First Name, Last "
    "Name, Email and a REQUIRED extra field 'País'; the English form has First Name, Last "
    "Name, Email and REQUIRED extras 'Country' and 'Company'. The labels differ, so the "
    "studio gives the extras different input names (e.g. 'pas' vs 'country').",
    "A fresh browser profile (no portal session or locale cookie), and an unused email "
    "address for every registration.",
)

AUTOMATED = "Automated by PyTestBasics/07_registration_language_test.py."

CASES = [
    {
        "title": "Check registration succeeds on an additional-language page with only its own fields filled",
        "type_id": TYPE_REGRESSION,
        "priority_id": PRIORITY_CRITICAL,
        "custom_preconds": PRE + p(AUTOMATED),
        "custom_steps": p(
            "1. Open /en/&lt;portalID&gt;/registration.",
            "2. Fill First Name, Last Name, Email, Country and Company.",
            "3. Tick the Privacy Policy checkbox and click Register.",
        ),
        "custom_expected": p(
            "The registration is accepted: the success screen (or, for EMAIL_ONLY / "
            "password portals, the configured next page) is shown.",
            "No 'Please complete all fields before proceeding' toast appears. The Spanish "
            "field 'País' is not on the page and must not be required.",
        ),
    },
    {
        "title": "Check the 'complete all fields' error only appears when a visible field is flagged",
        "type_id": TYPE_REGRESSION,
        "priority_id": PRIORITY_HIGH,
        "custom_preconds": PRE + p(AUTOMATED),
        "custom_steps": p(
            "1. Open /en/&lt;portalID&gt;/registration.",
            "2. Fill every visible field, tick the checkbox and click Register.",
            "3. If the error toast appears, look for a field outlined in red.",
        ),
        "custom_expected": p(
            "Either the registration succeeds, or the toast is shown together with at "
            "least one visible field outlined in red. A toast with NO field highlighted "
            "means the form is validating fields that are not on the page — fail.",
        ),
    },
    {
        "title": "Check a required additional-language field blocks submit when empty",
        "type_id": TYPE_FUNCTIONAL,
        "priority_id": PRIORITY_HIGH,
        "custom_preconds": PRE + p(AUTOMATED),
        "custom_steps": p(
            "1. Open /en/&lt;portalID&gt;/registration.",
            "2. Fill First Name, Last Name, Email and Country; leave Company empty.",
            "3. Tick the checkbox and click Register.",
        ),
        "custom_expected": p(
            "Nothing is submitted; Company is outlined in red and the 'Please complete all "
            "fields before proceeding' toast is shown in English. Fixing the language list "
            "must not drop the additional language's own validation.",
        ),
    },
    {
        "title": "Check registration still succeeds on the default-language page",
        "type_id": TYPE_REGRESSION,
        "priority_id": PRIORITY_HIGH,
        "custom_preconds": PRE + p(AUTOMATED),
        "custom_steps": p(
            "1. Open /es/&lt;portalID&gt;/registration.",
            "2. Fill Nombre, Apellido, Email and País, tick the checkbox and click Register.",
        ),
        "custom_expected": p(
            "The registration is accepted. Country and Company (English-only) are not shown "
            "and not required.",
        ),
    },
    {
        "title": "Check a required default-language field blocks submit on the default-language page",
        "type_id": TYPE_FUNCTIONAL,
        "priority_id": PRIORITY_MEDIUM,
        "custom_preconds": PRE + p(AUTOMATED),
        "custom_steps": p(
            "1. Open /es/&lt;portalID&gt;/registration.",
            "2. Fill the three core fields, leave País empty, tick the checkbox and click Register.",
        ),
        "custom_expected": p(
            "Nothing is submitted; País is outlined in red and the toast is shown in Spanish "
            "('Por favor complete todos los campos antes de seguir').",
        ),
    },
    {
        "title": "Check every additional language of the portal can register",
        "type_id": TYPE_REGRESSION,
        "priority_id": PRIORITY_HIGH,
        "custom_preconds": PRE + p(
            "The portal has two or more additional languages, each with its own required "
            "extra fields. " + AUTOMATED + " (one run per entry in REG_LANGUAGES)."
        ),
        "custom_steps": p(
            "1. For each additional language, open /&lt;code&gt;/&lt;portalID&gt;/registration.",
            "2. Fill every visible field, tick the checkbox and click Register.",
        ),
        "custom_expected": p("Every language registers successfully with its own fields only."),
    },
    {
        "title": "Check an additional language with no extra fields registers when the default has required extras",
        "type_id": TYPE_REGRESSION,
        "priority_id": PRIORITY_HIGH,
        "custom_preconds": PRE + p(
            "Change the English form to contain only First Name, Last Name and Email; the "
            "Spanish form keeps its required 'País'."
        ),
        "custom_steps": p(
            "1. Open /en/&lt;portalID&gt;/registration.",
            "2. Fill the three core fields, tick the checkbox and click Register.",
        ),
        "custom_expected": p(
            "Only the three core fields are shown and the registration is accepted.",
        ),
    },
    {
        "title": "Check an additional-language field with the same label as a default field is validated once",
        "type_id": TYPE_FUNCTIONAL,
        "priority_id": PRIORITY_MEDIUM,
        "custom_preconds": PRE + p(
            "Add a required field labelled 'Department' to BOTH the Spanish and the English "
            "form. (The studio builds default-language input names with "
            "makeValidObjectKeyFromText and the others with toCamelCase, so the names can differ.)"
        ),
        "custom_steps": p(
            "1. Open /en/&lt;portalID&gt;/registration, fill every field and register.",
            "2. Repeat on /es with a new email.",
        ),
        "custom_expected": p(
            "Department is shown once on each page and both registrations are accepted.",
        ),
    },
    {
        "title": "Check required select and conditional-select fields in an additional language",
        "type_id": TYPE_FUNCTIONAL,
        "priority_id": PRIORITY_MEDIUM,
        "custom_preconds": PRE + p(
            "Add to the English form a required select 'Industry' and a required "
            "conditional-select 'Attending' (In person -&gt; required text 'Office')."
        ),
        "custom_steps": p(
            "1. Open /en/&lt;portalID&gt;/registration and fill the text fields.",
            "2. Register without choosing Industry or Attending.",
            "3. Choose Industry, choose 'In person', leave Office empty and register.",
            "4. Fill Office and register.",
        ),
        "custom_expected": p(
            "Step 2 and 3 are blocked with the empty field outlined in red; step 4 is accepted.",
        ),
    },
    {
        "title": "Check registration in an additional language on each portal theme",
        "type_id": TYPE_REGRESSION,
        "priority_id": PRIORITY_HIGH,
        "custom_preconds": PRE + p(
            "The fix lives in a hook shared by the Default, Material and Modern themes, but "
            "each theme builds its own schema and layout."
        ),
        "custom_steps": p(
            "1. Set the portal theme to Default and register on /en with every visible field filled.",
            "2. Repeat with the Material theme.",
            "3. Repeat with the Modern theme.",
        ),
        "custom_expected": p("All three themes accept the registration."),
    },
    {
        "title": "Check the registration request carries only the fields shown in that language",
        "type_id": TYPE_FUNCTIONAL,
        "priority_id": PRIORITY_MEDIUM,
        "custom_preconds": PRE + p("Browser DevTools Network tab is open."),
        "custom_steps": p(
            "1. Register on /en/&lt;portalID&gt;/registration with every visible field filled.",
            "2. Inspect the POST to /portal/user/registration?language=en.",
        ),
        "custom_expected": p(
            "The query has language=en; the body has firstName, lastName and email plus "
            "'country' and 'company', and no Spanish-only key such as 'pas'.",
        ),
    },
    {
        "title": "Check the last field takes the full row when an additional language shows an odd number of fields",
        "type_id": TYPE_USABILITY,
        "priority_id": PRIORITY_MEDIUM,
        "custom_preconds": PRE + p(
            "The English page shows 5 fields (core 3 + Country + Company), all with labels "
            "under 30 characters. " + AUTOMATED
        ),
        "custom_steps": p("1. Open /en/&lt;portalID&gt;/registration at desktop width."),
        "custom_expected": p(
            "Fields sit two per row and the last one (Company) spans the full row. Counting "
            "the English extras twice leaves it at half width.",
        ),
    },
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
    print(f"Sub-section '{SECTION_NAME}', {len(CASES)} case(s)\n")
    for case in CASES:
        print(f"  - {case['title']}")
    if args.dry_run:
        print("\n--dry-run: nothing was sent to TestRail.")
        return

    url, user, key = load_credentials()
    section_id = existing_sections(url, user, key).get((PARENT_SECTION_ID, SECTION_NAME))
    if section_id:
        print(f"\nSection '{SECTION_NAME}' already exists (id {section_id}) — reusing.")
    else:
        section_id = call(url, user, key, f"add_section/{PROJECT_ID}", {
            "suite_id": SUITE_ID, "parent_id": PARENT_SECTION_ID, "name": SECTION_NAME,
        })["id"]
        print(f"\nCreated section '{SECTION_NAME}' (id {section_id})")

    already = existing_titles(url, user, key, section_id)
    created = 0
    for case in CASES:
        if case["title"] in already:
            print(f"  skip (exists) C{already[case['title']]}  {case['title']}")
            continue
        result = call(url, user, key, f"add_case/{section_id}", {"template_id": TEMPLATE_TEXT, **case})
        created += 1
        print(f"  C{result['id']}  {case['title']}")
    print(f"\nCreated {created} case(s).")


if __name__ == "__main__":
    main()
