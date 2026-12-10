# Admin › Registration Access — defects

Defects in the **admin** side of registration (`wtv.sharestudio2.0`), found while writing
TestRail cases and automation for it on 1 Dec 2026. Source read at `4289f161` (develop,
merge of PR #980 *feat/session-level-registration*); behaviour checked on **dev**
(`connectstudio-admin-dev`) with `09_admin_registration_test.py`.

The attendee-portal side of registration has its own report, `REGISTRATION_DEFECTS.md`
(suite 8).

TestRail: project 2, suite 7. New sections under **Create Portal › Registration**
(Registration Access, Custom Fields, Multi-language Fields, Registration Level,
Live Registration) and **Create Portal › Sessions › Registration Access**, cases
**C1266–C1363**.

**Status** — *Reproduced*: failed in the dev run. *Source*: visible in the code, not
exercised by the suite (needs data the suite can't create, e.g. real registrants or a
multi-language portal). Line numbers are for `4289f161`.

All file paths are relative to `wtv.sharestudio2.0/`.

> **Retest 8 Dec 2026** (admin develop `847c9532`, PR #981): A1–A11 and A13–A20 are still present in source. PR #981 changed only the login-type pairing and the CSS class order in `Registration.js`, and left the Live Registration, BrandingCheckUpdateMode and password-only helper code alone. A9 is now filed as part of **CONST-2453**. New portal-level findings after PR #981 (the Access Level radio) are in `REGISTRATION_ACCESS_LEVEL_DEFECTS.md` (RL1–RL5; TestRail R43).

## Summary

| # | Defect | Area | Status | Severity | Cases |
|---|---|---|---|---|---|
| A1 | Conditional-select sub-fields are added to / removed from **every** conditional field that has the same option | Custom fields | Reproduced | High | C1301, C1302 |
| A2 | Cancel does not reset the inline field form; a hidden "Required?" tick is saved on the next field | Custom fields | Reproduced | High | C1306, C1307 |
| A3 | Field labels are not checked: duplicates, `Email`, symbol-only and whitespace-only labels are all saved | Custom fields | Reproduced | High | C1291, C1310–C1312 |
| A4 | Conditional-select can be saved without options | Custom fields | Reproduced | Medium | C1298 |
| A5 | Select options keep empty and duplicate entries | Custom fields | Reproduced | Medium | C1296, C1297 |
| A6 | Conditional "+ Add Field" does nothing once there are 10 top-level fields | Custom fields | Reproduced | Low | — |
| A7 | Additional languages: 10-field cap counts the default list; inputName differs per language | Multi-language | Source | High | C1318, C1319 |
| A8 | Removing the last field of an additional language is never saved | Multi-language | Source | Medium | C1320 |
| A9 | Live Registration toggle: no error handling, switch shows a state that was never saved | Live Registration | Reproduced | High | C1336 |
| A10 | Live Registration download: wrong file name and "There are no IP address" message | Live Registration | Reproduced | Low | C1344, C1345 |
| A11 | Live Registration CSV is not escaped; duplicate registrants; empty status | Live Registration | Source | Medium | C1343, C1346, C1347 |
| A12 | Session registration loads only the default language's fields | Session level | Source | High | C1359 |
| A13 | Password-only login: the password request is fire-and-forget | Registration Access | Source | Medium | — |
| A14 | Page crashes if branding returns `registrationInputs: null` | Registration Access | Source | Low | — |
| A15 | [CONST-2337] Removing a conditional sub-field in an additional language edits the **default** language instead | Multi-language | Source | High | C1316, C1317 |
| A16 | [CONST-2338] Default-language labels in non-Latin scripts get an empty `inputName`; accented letters are dropped | Multi-language | Source (key code re-run) | High | C1319 |
| A17 | [CONST-2339] Additional-language `inputName` keeps dots and brackets (`Org. name` → `org.Name`) | Multi-language | Source (key code re-run) | Medium | C1319 |
| A18 | [CONST-2340] An additional-language field labelled First Name / Last Name / Email can't be removed, and the portal drops it | Multi-language | Source | Medium | C1316 |
| A19 | [CONST-2341] Registration off / invite-only clears only the default language's fields; other languages keep theirs | Multi-language | Source | Medium | C1316, C1321, C1359 |
| A20 | [CONST-2342] Fields of a removed language, or of a language that became the default, stay hidden and are re-saved | Multi-language | Source | Medium | C1314, C1317 |

Checked and **not** a defect on dev: portal settings do not leak into another portal
during in-app navigation (C1282 passed), the level switch cannot be double-submitted
(C1330 passed), and a failed level switch keeps the old level (C1329 passed).

---

## A1. Conditional-select sub-fields leak between conditional fields

**Where:** `components/UserManagement/Registration/Registration.js` — `getForConditional`
(L98-114), `handleRemoveFromRegistrationInputs` (L155-170), the option `map` (L263-296).

A sub-field is attached by **option text only**. `getForConditional` walks every field
and appends the new sub-field to *any* conditional field that has an option with that
text, and the remove path filters every conditional field the same way. The option
`map` also re-declares `index`, so the open-form condition
`conditionalSelectIndex === index` matches the same option position in every block.

**Steps to reproduce**
1. Open a portal you own › Registration › Registration Access, switch **Registration Required** on.
2. Add a field `Attending`, type **Conditional-select**, options `Yes, No`. Save.
3. Add a field `Travelling`, type **Conditional-select**, options `Yes, No`. Save.
4. In the **Attending › Yes** box click **+ Add Field**, add Text `Dietary needs`, Save.
5. Look at **Travelling › Yes**.
6. Add Text `Car` under **Travelling › Yes**, then remove it with its **+** (remove) button.

**Expected:** `Dietary needs` is only under Attending › Yes; removing `Car` touches only Travelling.
**Actual (dev):** `Dietary needs` also appears under **Travelling › Yes** (step 5). Removing
`Car` from Travelling also removes whatever sits at the same position under **Attending ›
Yes**. On dev, Attending › Yes went from `['Dietary needs', 'Car']` to `['Car']`: the
admin's `Dietary needs` question was deleted from a field they never touched.
Clicking **+ Add Field** under Attending › Yes opens **two** inline forms, one in each block.
Saved as-is, attendees answering *Travelling = Yes* are asked Attending's questions.

---

## A2. Cancel keeps the inline form's state; hidden "Required?" is saved

**Where:** `Registration.js` L366 (Cancel only toggles `addMoreRegistrationInput`), L149-152
(state is only reset after a successful Save), L341 (`defaultValue` type), L350
(uncontrolled `<Checkbox>`).

**Steps to reproduce**
1. Registration Access, Registration Required on. Click **+ Add Field**.
2. Type `Temp`, choose **Select**, tick **Required?**. Click **Cancel**.
3. Click **+ Add Field** again.
   - **Actual:** label `Temp`, type **Select** and the options box are still there.
4. Clear the label, type `Notes`, choose **Text**, leave **Required?** unticked (it shows unticked). Save.
5. Click **Save & Next**; in DevTools › Network inspect the branding PUT (`data` › `portalAccessRules.registrationInputs`).

**Expected:** step 3 shows an empty form; `Notes` is saved with `required:false`.
**Actual:** step 3 shows the cancelled values. The `Required?` checkbox is uncontrolled, so it
is drawn unticked while the component still holds `true` — `Notes` is saved as **required**
and attendees can't submit without it, although the admin never ticked it.

Knock-on: because the type is kept, a user who cancels a Select and then adds a "Text"
field without touching the type gets a disabled Save button (Select needs options) with no
explanation.

---

## A3. Field labels are not validated

**Where:** `Registration.js` L122 (`makeValidObjectKeyFromText`), L370-374 (only checks `=== ''`).

The label becomes the answer's key (`inputName`) and nothing checks it.

**Steps to reproduce** (Registration Required on, then Save & Next and inspect the branding PUT after each)
1. Add Text field `   ` (three spaces) → Save is enabled; an **empty row** is added.
2. Add Text field `Company name` twice → both are saved with `inputName: companyName`.
3. Add Text field `Email` → saved with `inputName: email`, the same key as the built-in Email field.
4. Add Text field `???` → saved with `inputName: ""`.

**Expected:** each is rejected with a message.
**Actual (dev):** all four are saved. On the attendee form, fields sharing an `inputName`
overwrite each other's answers (react-hook-form keys by name) — case 3 can replace the
attendee's real email with whatever is typed in the custom field.

Case 3 also traps the admin: the builder hides the remove button for any field whose
`inputName` is `firstName`, `lastName` or `email` (`Registration.js` L247), so the custom
`Email` field **cannot be deleted** (reproduced on dev). The only way out is switching
Registration Required off and saving, which throws away every custom field. A label like
`First Name` or `last name` does the same.

---

## A4. Conditional-select can be saved without options

**Where:** `Registration.js` L370-374 — the Save guard checks options only for `select`.

**Steps:** + Add Field › label `Attending` › type **Conditional-select** › leave options empty.
**Expected:** Save disabled until options are entered (as for Select).
**Actual (dev):** Save is enabled; the field is saved with `conditionalValues: {"": []}`,
which shows an empty radio option to attendees.

---

## A5. Select options keep empty and duplicate entries

**Where:** `Registration.js` `getFieldValues` L87-96 (split + trim, no filter/dedupe).

**Steps:** add a **Select** field `Shirt` with options `S,,M, S,` › Save & Next › inspect the PUT.
**Expected:** `values: ["S","M"]`.
**Actual (dev):** `values: ["S","","M","S",""]` (run 1: `"S,,M,"` → `['S','','M','']`,
`"S, S, M"` → `['S','S','M']`). Attendees get blank and repeated choices in the dropdown.

---

## A6. Conditional "+ Add Field" silently does nothing at 10 top-level fields

**Where:** `Registration.js` L296 — the sub-field form renders only while
`registrationInputs.length < 10`.

**Steps:** build 10 top-level fields, one of them a Conditional-select › click **+ Add Field** inside one of its options.
**Expected:** a sub-field can be added (sub-fields are not top-level fields), or a message says why not.
**Actual (dev):** nothing happens: no form, no message.

---

## A7. Additional-language fields: wrong cap and inconsistent keys

**Where:** `Registration.js` L296/L309/L313 (cap uses `registrationInputs.length` for every
language); L122 vs L137 and L103 (default language uses `makeValidObjectKeyFromText`,
other languages and conditional sub-fields use `toCamelCase`).

**Steps to reproduce** (portal with default English + additional Spanish; Registration Access, Registration Required on)
1. Select **es** in *Select Language*. Add 11 Text fields.
   - **Actual:** Add Field never disappears (the cap counts the English list, still 3).
2. Back on **en** add Text `Job-Title`; on **es** add Text `Job-Title`. Save & Next; inspect the branding PUT and the `additional-fields-multilanguage` PUT.
   - **Actual:** English key `jobtitle`, Spanish key `job-Title`.

**Expected:** 10-field cap per language; the same label yields the same `inputName` in every language.
**Impact:** answers for the same question land under different keys depending on the
attendee's language, so exports / reports split them. Related to the portal-side defect
in `REGISTRATION_DEFECTS.md` #1 (field lists differ per language).

---

## A8. Removing the last field of an additional language is never saved

**Where:** `components/UserManagement/Utils/helper.js` L71-73 — the multilanguage PUT is sent
only when `registrationInputForLanguage` has at least one key, and `Registration.js` L179
deletes a language's key when its list becomes empty.

**Steps:** portal whose only additional-language field is Spanish `Empresa` (saved) ›
select **es** › remove `Empresa` › Save & Next › reload › select **es**.
**Expected:** Spanish has no fields.
**Actual:** no multilanguage request is sent, so `Empresa` is still there after the reload
and still shown to Spanish attendees.

---

## A9. Live Registration toggle has no error handling

**Where:** `components/UserManagement/index.js` L88-96 and `components/LiveRegistration/index.js`
L35-44 — redux is updated first, the PUT is not awaited and has no `.catch`.

**Steps to reproduce**
1. Registration Access › **Live Registration** tab › turn the switch **on** (works).
2. DevTools › Network › *Block request URL* `*/live-registration`.
3. Turn the switch **off**.
4. Reload the page.

**Expected:** an error toast; the switch goes back to **on**.
**Actual (dev):** no toast; the switch shows **off** and the table disappears, but the
portal still has live registration **on** (step 4 shows it on again). An admin thinks
approval is off while attendees are still held for approval (or the reverse). The browser
console also gets an unhandled promise rejection.

---

## A10. Live Registration download: copy-paste from IP Access

**Where:** `components/LiveRegistration/LiveRegistrationTable.js` L64, L76.

**Steps:** Live Registration on, nobody registered › **Download List**.
**Actual (dev):** warning toast **"There are no IP address"**. With registrants the file
downloads as **`ip-address-list.csv`**.
**Expected:** "There are no registrations to download" and e.g. `live-registrations.csv`.

---

## A11. Live Registration table / CSV data issues

**Where:** `LiveRegistrationTable.js` L32-37 (Ably push prepends without de-duplicating),
L70 (CSV values are not quoted), L183-185 (no case for an empty status).

**Steps to reproduce**
1. Live Registration on. On the attendee portal, register `a@x.com` with last name `Smith, Jr.`.
2. Register `a@x.com` again from a second tab.
3. Watch the admin table, then click **Download List** and open the CSV.

**Expected:** one row per email; `Smith, Jr.` stays in the Last Name column; every row shows a status.
**Actual (source):** each Ably message adds a row, so the same email is listed twice (also
two React rows with the same key) and *Approve All (n)* counts it twice. The CSV line is
`a@x.com, A, Smith, Jr., PENDING`, which splits into five columns. A row whose
`userApprovalStatus` is null shows an empty Status cell.

---

## A12. Session registration only loads the default language's fields

**Where:** `components/Session/WebcastManagement/CustomEvent/SessionRegistration/useSessionAccessRules.js`
L74-77 (only `readSessionFields(sessionId, defaultLanguage)`); `Utils/helper.js`
`buildSessionFieldsByLanguage` L225-231.

**Steps to reproduce**
1. Portal at session level; a session with an additional language (Language & ECDN).
2. Session › Registration Access: Registration Required on, select the additional language, add `Empresa`. Save.
3. Reload, open Registration Access, select the additional language.
4. In the default language add `Company`. Save. Reload and check the additional language again.

**Expected:** `Empresa` is shown at step 3 and still there after step 4.
**Actual (source):** step 3 shows no fields for the additional language, because they are
never loaded. Step 4 sends a multilanguage map with only the default language; the helper's
own comment says it is unknown whether that endpoint replaces or merges, and if it replaces,
`Empresa` is deleted by an unrelated save.

---

## A13. Password-only login: password request is fire-and-forget

**Where:** `components/UserManagement/Utils/helper.js` L75-83 — `requestApi.post(...)` is not awaited or caught.

**Steps:** Access Management › login *Password only* › type a password › save while
DevTools blocks `*/password-only/registration`.
**Expected:** an error, and no success toast.
**Actual (source):** "Access Rule set successfully" is shown and the page moves on; the
password was never stored, so attendees can't log in with it.

---

## A14. Page crashes on `registrationInputs: null`

**Where:** `custom/functions/BrandingCheckUpdateMode.js` L137 —
`portalAccessRules?.registrationInputs.length` (optional chaining stops before `.length`).

**Steps:** a portal whose branding has `portalAccessRules` with `registrationInputs: null`
(e.g. written by an older build or another service) › open any wizard page.
**Expected:** the defaults are used, as for an empty list.
**Actual (source):** `TypeError: Cannot read properties of null (reading 'length')`; the
hydrate fails and the page shows another portal's / default settings. The session helper
already guards this exact case (`unwrapSessionAccessRules`, comment point 2); the portal
path does not.

---

## Multi-language review (code only, 1 Dec 2026)

A15–A20 come from reading the code at `4289f161` (admin) and `2996a133` (portal). The
browser was not used. For A16 and A17, the two key functions were re-run on the labels
shown, so those outputs are exact. Setup for all of them: a portal with default
language **en** and additional language **es** (Language & ECDN), and *Registration
Required* on. The attendee portal builds a non-default language's form from the three
core fields of `registrationInputs` plus `registrationInputForLanguage[locale]`, minus
any core names (`wtv.sharestudio-portal` `useRegistrationScope.js` L67-71).

---

## A15. Removing a conditional sub-field in an additional language edits the default language

**Jira:** [CONST-2337](https://mediafrontier.atlassian.net/browse/CONST-2337)

**Where:** `Registration.js` L155-170. The sub-field branch (`conditionalFieldKey` set) always
reduces over `registrationInputs`, the default-language list, and returns before the
`isDefaultLanguageSelected` check. Adding a sub-field is language-aware (L134), but removing
one is not.

**Steps to reproduce**
1. Select **en**. Add a Conditional-select `Type` with options `A, B`. Under `A`, add the sub-field `Detail`.
2. Select **es**. Add a Conditional-select `Tipo` with options `A, B`. Under `A`, add `Detalle`.
3. Still in **es**, click **+** next to `Detalle` to remove it.

**Expected:** `Detalle` is removed from the Spanish list. English is unchanged.
**Actual (source):** `Detalle` stays. English loses `Detail`, because every conditional
field with option `A` in the default list loses the sub-field at the same index (A1).
**Save & Next** then saves both mistakes.

---

## A16. Non-Latin default-language labels get an empty `inputName`

**Jira:** [CONST-2338](https://mediafrontier.atlassian.net/browse/CONST-2338)

**Where:** `Registration.js` L122 uses `makeValidObjectKeyFromText`
(`custom/functions/index.js` L12-22). It removes every character outside `[a-zA-Z0-9 ]`.

| Label | inputName (default language) |
|---|---|
| `国家` (country), `年龄` (age), `Страна` | `""` |
| `País` | `pas` |
| `Société` | `socit` |
| `Größe` | `gre` |

**Steps to reproduce**
1. Portal with default language **zh** (or ru, ja, ar).
2. In Registration Access, add the Text fields `国家` and `年龄`, both required. Save & Next.
3. Check the branding PUT. Then open the attendee registration page.

**Expected:** each field has its own non-empty key.
**Actual (source):**
- Both fields are saved with `inputName: ""`.
- On the portal, both inputs are bound to the same react-hook-form name, so the second
  answer overwrites the first.
- The registrant's data is stored under an empty key.

Latin-script languages (es/fr/de) get mangled keys, which still work but don't read well.

---

## A17. Additional-language `inputName` keeps dots and brackets

**Jira:** [CONST-2339](https://mediafrontier.atlassian.net/browse/CONST-2339)

**Where:** `Registration.js` L103 and L137 use `String.prototype.toCamelCase`
(`custom/prototypes/StringPrototype.js` L2-4). It only removes whitespace.

| Label (es) | inputName |
|---|---|
| `Org. name` | `org.Name` |
| `Empresa (opcional)` | `empresa(opcional)` |
| `Nº empleados` | `nºEmpleados` |

**Expected:** a plain key, the same one the default language would get (see A7).
**Actual (source):** react-hook-form treats `.` in a field name as a nested path. On the
portal, `org.Name` is therefore registered as `{ org: { Name } }`, so `optionalFields`
contains a nested object. The yup schema is keyed by the flat name `org.Name`, so the
required check looks in the wrong place. The validation part is likely but has not been
reproduced. Brackets and `º` go into the stored keys unchanged.

---

## A18. An additional-language field labelled First Name / Last Name / Email is stuck and invisible

**Jira:** [CONST-2340](https://mediafrontier.atlassian.net/browse/CONST-2340)

**Where:**
- Admin: `Registration.js` L137 (`toCamelCase`) turns `First Name` into `firstName` and `Email` into `email`.
- Admin: L247 hides the remove button for those three names in every language.
- Portal: `useRegistrationScope.js` L70 filters those names out of the additional-language list.

**Steps:** select **es** › add a Text field labelled `Email` (or `First Name`) › Save & Next
› reload › select **es**.
**Expected:** either the label is refused (it duplicates a core field) or the field can be removed.
**Actual (source):** the field is saved and has no remove button. The attendee never sees
it, because the portal drops it. Turning registration off doesn't clear it either (A19),
so it can't be removed from the admin UI at all.

---

## A19. Registration off / invite-only clears only the default language's fields

**Jira:** [CONST-2341](https://mediafrontier.atlassian.net/browse/CONST-2341)

**Where:**
- Portal: `UserManagement/Utils/helper.js` L37 sends `registrationInputs: []` when registration
  is off or invite-only, but L71-73 still PUTs `registrationInputForLanguage` unchanged.
- Session: `SessionRegistration/Utils/helper.js` `buildSessionFieldsByLanguage` L225-231 does the same.

**Steps:** portal with saved English `Company` and Spanish `Empresa` › turn *Registration
Required* off › Save & Next › turn it back on › reload.
**Expected:** both languages behave the same way. Either both lists are kept or both are cleared.
**Actual (source):**
- English is back to the three core fields, because `Company` was cleared.
- Spanish still has `Empresa`.
- The `es` attendee form asks for a field the `en` form no longer asks for.

---

## A20. Fields of removed languages, or of a new default language, stay hidden and are re-saved

**Jira:** [CONST-2342](https://mediafrontier.atlassian.net/browse/CONST-2342)

**Where:**
- `Registration.js` L55-57: the selector lists only the portal's current languages.
- L49 and L228: the default language always edits `registrationInputs`.
- `helper.js` L71-73 re-PUTs the whole `registrationInputForLanguage` map on every save.

**Steps to reproduce**
1. Save Spanish `Empresa`. In Language & ECDN, remove **es**. In Registration Access, click Save & Next.
   - **Expected:** the Spanish list is dropped, or the admin is told it still exists.
   - **Actual (source):** `es: [Empresa]` can't be seen or deleted and is re-sent on every
     save. Adding **es** back later brings `Empresa` back.
2. Alternatively, change the default language from **en** to **es**.
   - **Actual (source):** the **es** entry shows `registrationInputs`, which holds the English
     labels, and the saved `es: [Empresa]` list is hidden.
   - **en** is now an additional language with no list of its own, so the English attendee
     page loses its extra fields (portal L67-71).
   - Nothing moves the lists across when the default language changes.

---

## Minor notes (no case)

- `Registration.js` L35 and L49: on the first render `selectedLanguage` is `''`, so the
  builder briefly shows an empty additional-language list before the effect selects the
  default language.
- `Registration.js` L55-56: if branding lists the default language among
  `portalSelectedLanguages` too, it appears twice in *Select Language*.
- `Registration.js` L178-181: removing a field from an additional language mutates the redux
  object in place (`splice` and `delete`) and passes the same reference back (see A8).
- `Registration.js` L91: `registrationInputs?.['conditionalValues']` reads a property of an
  array, so it is always `undefined`. It is harmless, but it shows the intended "keep the
  existing sub-fields" logic doesn't work.
- `BrandingCheckUpdateMode.js` L127-143: `registrationInputForLanguage` is only written when
  branding has `portalAccessRules`. Moving straight from a portal with Spanish fields to one
  without rules could therefore keep the first portal's Spanish list. This is possible but
  unconfirmed; C1282 passed for the case the suite exercises.

- `Registration.js` L209: the language Select has `data-testid="template-style"` (copy-paste).
- `Registration.js` L259 and L288: remove buttons on conditional fields and sub-fields are
  shown even when the component is `disabled`; plain fields hide them.
- `usePortalAccessLock.js` says `savePortalAccessRules` resets the level, while
  `helper.js` L48-52 says it deliberately does not. The code follows helper.js; the comment is stale.
- The "If no option is selected, your portal will be publicly accessible" warning is also
  shown while the portal is at session level, where sessions may well be gated.
