# Portal registration — open defects

Defects in the attendee portal's registration form, found while writing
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
| 3 | A language the portal does not offer can be opened by URL; the form then skips the default language's required fields | **Confirmed** in source (`develop` 6f00198c); routing checked with HTTP requests on dev, 1 Dec 2026 | High: attendees register without the portal's required data |
| 4 | Traditional Chinese (`zh_TW`) is lower-cased to `zh_tw`, which is not a supported locale | **Confirmed** in source (portal `develop` + admin `languages.js`) | Medium: only portals that use Traditional Chinese, but there every page is affected |
| 5 | Session registration errors are matched on English text and shown untranslated | **Possible.** Depends on whether the backend translates messages for `?language=` | Medium: wrong or missing "Log in instead" on non-English session pages |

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

## 3. A language the portal does not offer skips the required fields

**TestRail:** C1391 (new, section 309). Related: C1260, which defines the *intended*
behaviour for a language the portal **does** offer.
**Affects:** portal-level registration, all three themes.
**Review:** code review of `develop` @ 6f00198c on 1 Dec 2026, plus plain HTTP
requests to dev. Not run in a browser.

### What happens

The form shows the default language's field list only on the default-language
page. On any other page it shows First Name, Last Name, Email plus
`registrationInputForLanguage[locale]`:

```js
// components/Theme/Shared/AuthScope/useRegistrationScope.js:65-71, 104-106
const portalLanguageMatches = branding?.portalLanguage === router?.locale || ...;
const portalMixedInputs = [...core, ...(registrationInputForLanguage?.[router.locale] || [])...];
const renderFields = isSession ? sessionFields : (portalLanguageMatches ? registrationInputs : portalMixedInputs);
```

For a locale that is not one of the portal's languages,
`registrationInputForLanguage[locale]` is `undefined`. The page then shows and
validates **only the 3 core fields**, and every required custom field of the
portal is skipped.

The server-side guard is meant to stop this, but it only redirects on the
**first** visit:

```js
// custom/guards/helpers/localeUtils.js:66-81 (getLocaleRedirect)
if (req.cookies?.[`${portalID}__locale_set`]) return null;   // any later visit: no check at all
...
res.setHeader('Set-Cookie', `${localeCookieKey}=1; ...`);       // set by that first visit
if (availableLocales.includes(locale)) return null;
return { redirect: ... };                                        // first visit only
```

The cookie is set by the very request that gets redirected, so the second
attempt is served.

**Checked on dev (HTTP only, no browser):** portal `68dbad0dd54a6a17a379995d`
(languages `en` + `es`, `de`):

| Request | Result |
|---|---|
| `GET /fr/68dbad0d…/registration`, no cookie | `307` → `/68dbad0d…/registration`, sets `68dbad0d…__locale_set=1` |
| Same URL, with that cookie | **`200`**, the French page is served |

The session register form does **not** have the problem:
`useSessionRegistrationFields` falls back to the session's default-language
fields when the locale has none (`useSessionAccess.js:74-81`).

### Steps to reproduce

1. In the studio, set a portal's default language to Spanish and add English as
   an additional language. Add a **required** text field *País* to the Spanish
   registration form. Publish.
2. Open `/es/<portalID>/registration` once (any page works; this sets the cookie).
3. Open `/fr/<portalID>/registration`. French is not one of the portal's languages.
   - **Expected:** redirected to `/es/…` (or `/en/…`), and the form asks for País.
   - **Actual:** the French page loads with only Prénom, Nom, E-mail.
4. Register with only those three fields filled.
   - **Expected:** not possible without País.
   - **Actual:** a POST to `/portal/user/registration?language=fr` with
     `optionalFields: {}` is sent. Whether the backend rejects it is unconfirmed;
     after R1 (CONST-1889) do not assume it does.

The same happens with any locale in the app's list (`de`, `it`, `fr`, `sv`, `tr`,
`fi`, `pt`, `ja`, `zh`, `zh_TW`) that the portal does not offer. A link shared from
another portal, or a visitor's saved choice, can lead there by accident.

### Suggested fix

- In `getLocaleRedirect`, always redirect a locale that is not in
  `availableLocales`. Use the cookie only to stop *re-redirecting* among the
  portal's own languages.
- In `useRegistrationScope`, when `registrationInputForLanguage[locale]` is
  missing and the locale is not one of the portal's languages, render the
  default list (`registrationInputs`), the same way the session form already does.

---

## 4. Traditional Chinese (`zh_TW`) is not recognised as a portal language

**TestRail:** C1392 (new, section 309).
**Affects:** every page that uses `getLocaleRedirect`, including registration.
**Review:** code review only.

The admin stores Traditional Chinese as `zh_TW`
(`wtv.sharestudio2.0/components/Branding/LanguageDropdown/languages.js:48`), and
the portal's locale is `zh_TW` (`SUPPORTED_LOCALES`, `next-i18next.config.js`). The
guard lower-cases both the portal language and the selected languages before
comparing them:

```js
// custom/guards/helpers/localeUtils.js
const normalized = lang.toLowerCase();                                  // 'zh_TW' -> 'zh_tw'
return SUPPORTED_LOCALES.includes(normalized) ? normalized : 'en';       // 'zh_tw' not listed -> 'en'
...
portalLanguages.map(l => typeof l === 'string' ? l.toLowerCase() : l)   // additional 'zh_TW' -> 'zh_tw'
```

What this causes:

- **Default language `zh_TW`:** the guard believes the portal is English. A first
  visitor to `/zh_TW/<portalID>/registration` is sent to `/<portalID>/registration`
  (English). There `portalLanguageMatches` is false (`'zh_TW' !== 'en'`), so the
  form shows the core fields plus English extras and **skips the required
  Traditional Chinese fields**, the same outcome as defect 3.
- **Additional language `zh_TW`:** `availableLocales` holds `zh_tw`, never the real
  locale `zh_TW`, so every first visit to a `zh_TW` link is bounced to the
  default language.

The same file also works out the default language differently from the
registration form. The guard uses `portalLanguage || defaultLanguage`,
lower-cased. `useRegistrationScope` and the other pages use
`portalLanguage === locale`, case-sensitive and ignoring `defaultLanguage`.
Both should come from one helper.

### Steps to reproduce

1. In the studio, set a portal's default language to **Traditional Chinese** and
   add a required custom registration field. Publish.
2. In a private window, open `/zh_TW/<portalID>/registration`.
   - **Expected:** stays on `/zh_TW/…`, and the custom field is shown.
   - **Actual (from code):** redirected to `/<portalID>/registration` in English,
     with no custom field. Registration succeeds without it.
3. Variant: default Spanish, additional Traditional Chinese. Open
   `/zh_TW/<portalID>/registration` in a private window.
   - **Actual (from code):** redirected to `/es/…`.

### Suggested fix

Compare case-insensitively against `SUPPORTED_LOCALES` but return the canonical
spelling, e.g. `SUPPORTED_LOCALES.find(l => l.toLowerCase() === lang.toLowerCase())`.
Use one `getPortalDefaultLocale(branding)` in the guard, `useRegistrationScope`
and the `isDefaultLanguage` helpers.

---

## 5. Session registration errors depend on English message text

**TestRail:** C1393 (new, section 325). Session-scope counterpart of R4/R5
(CONST-2330, CONST-2331).
**Review:** code review only. **Possible**: needs the backend's behaviour for
`?language=`.

`parseSessionAccessError` (`custom/functions/SessionAccessErrors.js:42-70`) decides
what kind of error it is by searching the backend message for **English**
phrases ("already registered", "missing required registration fields:", "by
invitation only", …). `useSessionAuthOutcome` then shows `parsed.message`
**verbatim** in the notice and toast. The register request carries
`?language=<locale>`. Either way, a non-English page goes wrong:

- **If the backend translates its messages:** the English phrases no longer
  match. *Already registered* loses its **Log in instead** button, *missing
  fields* stops outlining the missing inputs, and 403/404 fall back to status-code
  guesses.
- **If it does not:** the visitor on `/es/…` reads raw English backend text.

Also, `parseMissingFieldLabels` matches the backend's field **labels** against
the form's. On an additional-language page the form shows that language's
labels, so a backend that lists default-language labels matches nothing.

### Steps to reproduce

1. Use a SESSION-mode portal with Spanish as an additional language, and a
   session that requires registration. Register once with email X.
2. Open `/es/<portalID>/session/<sessionId>/register` and register again with X.
   - **Expected:** a Spanish message and a **Log in instead** action.
   - **Actual:** either the English backend sentence, or a Spanish sentence with
     no **Log in instead** button.
3. Note the response's `message` in DevTools → Network. That tells which of
   the two cases above applies.

### Suggested fix

Ask the backend for a stable error `code` next to `message`, classify on the
code, and show `t('sessionAccess.<code>')`.

---

## Other observations (not filed)

- **Session fields after a language switch** (`useSessionAccess.js:84-101`): on
  the fallback path (fields not inlined), switching language keeps showing the
  previous language's fetched fields until the new request returns. `loading`
  stays false meanwhile, so the form can be submitted with the old list. This is
  only reachable when the agenda list does not inline `registrationInputForLanguage`.
- **Translated values in `optionalFields`:** select and conditional-select
  options are stored as the shown text. The same answer is saved as `Sí` from
  `/es` and `Yes` from `/en`, and with different `inputName`s per language
  (defect 1, last note). Exports therefore split one question into several
  columns. This is a product decision; raise it with the admin team.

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
