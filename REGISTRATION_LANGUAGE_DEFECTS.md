# Portal registration — open defects

Two defects in the attendee portal's registration form, found while writing
regression cover for the per-language registration fields. Source read from
`wtv.sharestudio-portal` at `4f129b7c` (merge of PR #1104,
*feat/session-level-registration*), 1 Dec 2026.

TestRail: project 2 (Connect Studio), suite 8 (Portal Panel), section
**Registration › Language-Specific Registration Fields** (id 309), cases
**C1254–C1265**. Automated by `07_registration_language_test.py`.

| # | Defect | Status | Severity |
|---|--------|--------|----------|
| 1 | The registration page in an additional language checks the default language's fields | **Fixed on `develop`** by PR #1107 (`67b182bd`, 1 Dec 2026), not yet on `main`. Re-run `07_registration_language_test.py` after deploy to verify | Critical: no one can register in an additional language |
| 2 | Number-type registration fields reject valid numbers | **Likely.** Confirmed by running the same validation rule outside the browser, not yet reproduced in a browser | High: blocks registration on any portal with a number field |

---

## 1. Additional-language registration checks the default language's fields

**TestRail cases:** C1254, C1255, C1256, C1259 (C1257 / C1258 are the
default-language checks that still pass)
**Affects:** all three portal themes (Default, Material, Modern), portal-level
registration only (session registration is not affected)

### What happens

On a portal whose default language is, say, Spanish, the English registration
page (`/en/<portalID>/registration`) can never be submitted. The attendee fills
in every field on the page, ticks the Privacy Policy box, clicks **Register**,
and gets:

> Please complete all fields before proceeding

No field is outlined in red, because the field that failed is not on the page.
The Spanish page (`/es/...`) works normally.

The reverse also holds: on the English page, the English required fields
are **not checked at all**. A Company field that is required but left empty
would not block the submit, if the form ever got that far.

### Root cause

`components/Theme/Shared/AuthScope/useRegistrationScope.js:100-106` builds two lists:

```js
const schemaFields = isSession ? sessionFields : registrationInputs;          // what gets VALIDATED
const renderFields = isSession
    ? sessionFields
    : (portalLanguageMatches ? registrationInputs : portalMixedInputs);       // what gets SHOWN
```

| | Default language page (`/es`) | Additional language page (`/en`) |
|---|---|---|
| Fields shown (`renderFields`) | core 3 + Spanish extras | core 3 + English extras (`portalMixedInputs`, line 68) |
| Fields validated (`schemaFields`) | core 3 + Spanish extras | core 3 + **Spanish** extras |
| Result | lists match, so it works | a required Spanish extra is never on the page, so it is always empty and validation always fails |

Each theme builds its validation from `scope.schemaFields`, with a required rule
for every required field (`createSchema`, keyed by `inputName`):

| Theme | `schemaFields` read | schema built |
|---|---|---|
| `components/Theme/Default/Registration/index.js` | line 40 | line 114 |
| `components/Theme/Material/Registration/index.js` | line 45 | line 119 |
| `components/Theme/Modern/Registration/index.js` | line 54 | line 128 |

Matching labels in both languages won't avoid it. The studio builds `inputName` from the translated label
(`pas` from "País", `country` from "Country"), and it uses two different builders:
`makeValidObjectKeyFromText` for the default language and `toCamelCase` for the
others (`Registration.js:103, 137` in the studio). The lists only agree when
every field has the same name in both languages.

**Why it reached production:** the existing case C273 only checks which fields
are *shown* on the additional-language page. That has always been correct. No
case submitted the form in a non-default language.

### Steps to reproduce

**Setup (admin studio)**

1. Open a portal with registration enabled. Set **Default Language** = Spanish
   and **Additional Languages** = English.
2. In the registration form builder, Spanish form: keep First Name, Last Name,
   Email and add a text field **País**, marked **Required**.
3. Switch the form builder to English: keep First Name, Last Name, Email and
   add text fields **Country** and **Company**, both **Required**.
4. Save and publish the portal.

**Reproduce (attendee portal, fresh incognito window)**

1. Open `https://<portal-host>/en/<portalID>/registration`.
2. Confirm that First Name, Last Name, Email, Country and Company are shown, and that País is
   not.
3. Fill in all five fields with valid values (unused email address).
4. Tick the Privacy Policy checkbox and click **Register**.

**Expected:** registration is accepted and the success screen is shown.
**Actual:** toast *"Please complete all fields before proceeding"*, no field
outlined, nothing sent. DevTools → Network shows **no** POST to
`/portal/user/registration`.

**Control:** open `/es/<portalID>/registration`, fill Nombre, Apellido, Email and
País, and register. It works.

**Variants that also fail on `/en`:**
- The English form has **no** extra fields, only the core 3, while Spanish keeps a
  required País (C1260).
- A field with the same label in both languages, when the two name builders give
  it different names (C1261).

**Does not reproduce when** the default language's extra fields are all optional.
An optional field left empty passes validation, so the page submits. Required
English fields are still left unchecked in that case.

### Secondary effect: layout

`determineColumnSize` in all three themes (Default line 169, Material 176,
Modern 184) appends `registrationInputForLanguage[locale]` to the list it is
given. The total it computes no longer matches the fields on screen, so when the
English page shows an odd number of fields the last one can be half width
instead of spanning the row (C1265).

### Suggested fix (for the portal team)

```js
// useRegistrationScope.js — validate what is shown
const schemaFields = isSession ? sessionFields : renderFields;
```

and in each theme's `determineColumnSize`, use only the list passed in
(`const mergedInputs = filtered;`). Otherwise the English extras get counted twice
once `schemaFields` is fixed. Optionally, make the studio build `inputName` with
`makeValidObjectKeyFromText` in every language branch.

---

## 2. Number-type registration fields reject valid numbers

**TestRail case:** existing C271 (*Check the number-type registration field*)
**Affects:** all three themes. Only top-level number fields; number fields
inside a conditional-select branch use a string rule and are not affected.
**Status:** likely, not yet seen in a browser. Needs a manual check before filing.

### What the code does

Same block in all three themes: Default `index.js:49-58`, Material `54-63`,
Modern `63-72`:

```js
} else if (field.inputType === 'number') {
    if (field.required) {
        rule = yup.number().nullable(true).transform((_, originalValue) =>
            isNaN(originalValue) ? null : originalValue);
    } else {
        rule = yup.number().required(t('registration.Field is required!')).transform(...);
    }
}
```

Two problems:

1. **The required / optional branches are swapped.** A *required* field gets
   `nullable`, and an *optional* one gets `.required()`.
2. **The transform throws away the parsed number.** It returns
   `originalValue`, the raw string from the text input (number fields render as
   `type="text"`), so yup is left holding a string and fails its number type
   check. Only non-numeric text gets through: `isNaN("abc")` is true, so it becomes
   `null`, and a nullable rule accepts that.

Checked by running these exact rules against the portal's own yup **1.7.1**
(`node_modules/yup`), outside the browser:

| Field setting | Empty | `42` | `abc` |
|---|---|---|---|
| Required number | FAIL (type error) | **FAIL** (type error) | **PASS** |
| Optional number | **FAIL** (type error) | **FAIL** (type error) | FAIL (required) |

So a portal with an *optional* number field cannot be registered for at all, and
a *required* number field accepts letters but rejects real numbers.

### Steps to reproduce

1. In the studio, add to the portal's (default-language) registration form a
   field of type **Number**, label **Age**, **Required**. Publish.
2. Open `/<default-locale>/<portalID>/registration` in a fresh window.
3. Fill every field, enter `42` in Age, tick the checkbox, click **Register**.
   - **Expected:** accepted. **Likely actual:** *"Please complete all fields
     before proceeding"*, Age outlined in red.
4. Replace `42` with `abc` and register again (new email).
   - **Expected:** rejected. **Likely actual:** accepted, Age sent as empty/null.
5. Edit Age to **not required**, publish, and register leaving Age empty.
   - **Expected:** accepted. **Likely actual:** rejected, Age outlined.

If step 3 does register, check the backend request to see whether the
browser build validates differently from the yup run above. If so, close this item.

---

## Automation

`07_registration_language_test.py` runs against a deployed portal set up as
described in *Setup* above (`.env`: `REG_PORTAL_URL`, `REG_LANGUAGES`, first is
the default language, `REG_EMAIL` with `{id}`). It reads the form rather than
hard-coding fields, and runs once per language:

| Test | Default-language run | Additional-language run |
|---|---|---|
| `test_01_form_shows_core_fields` | — | C273 |
| `test_02_empty_required_extra_blocks_submit` | C1258 | C1256 |
| `test_03_odd_last_field_spans_full_row` | — | C1265 |
| `test_04_register_with_every_visible_field_filled` | C1257 | C1254, C1255, C1259 |

While defect 1 is open, the additional-language runs of `test_02` and `test_04`
fail. `test_04` fails with a message naming this defect: the form was rejected
with no visible field outlined. Each passing run registers one real attendee per
language. Commands are in `command.md`.
