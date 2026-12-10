# Portal registration — defects (feature review, 1 Dec 2026)

Review of the attendee portal's registration feature: portal-level
`/{portalID}/registration` and the new session-level
`/{portalID}/session/{sessionId}/register` (PR #1104). Source read from
`wtv.sharestudio-portal` **`origin/develop` @ `6f00198c`**. That commit includes PR #1107,
which fixes defect 1 of `REGISTRATION_LANGUAGE_DEFECTS.md`.

Each logic claim below was checked by running the exact rule against the portal's own
`yup 1.7.1` and `@hookform/resolvers 6.0.2` outside the browser
(script: `verify_registration_rules.js`, run with `node verify_registration_rules.js`; output quoted in each section). None has been reproduced
in a browser yet, so every item still needs the manual check given in its steps
before it is filed. Candidates that the admin builder cannot produce (custom *email*
fields, blank event name) were dropped.

TestRail: project 2 / suite 8 (Portal Panel) / section **Registration** (60).
New cases from this review are in sub-sections **Field Validation & Request Payload**
and **Session-Level Registration** (created by `testrail_registration_cases.py`).
They are automated by `08_registration_test.py`.

> **Retest 8 Dec 2026** (portal develop `b114fd28`, PR #1109): R1–R5 and R7 are still present. PR #1109 fixed only the caret/remount on the registration and login pages; C1499 and C1500 passed. Browser run **R42** (S8): R1 and R7 still fail (C265, C1364, C1365). R6 is session level: by design since 8 Dec (no password on session registration), handled with the session-registration docs. See `REGISTRATION_ACCESS_LEVEL_DEFECTS.md`.

| # | Defect | Confidence | Severity | Scope | Jira · TestRail |
|---|--------|-----------|----------|-------|------|
| R1 | [CONST-1889] Core Email field has no format check, so invalid emails are submitted | **Browser-verified 1 Dec 2026 (TestRail R23/R24):** sent AND accepted by the backend, so accounts are created. **Re-run 8 Dec (R42, portal @b114fd28): still sent with no field error; the backend now answers with the "Registration failed!!" toast** | High | All themes, portal + session | **CONST-1889** (already filed Jun 2025, still Todo) · C265, C1364 |
| R2 | [CONST-2329] Switching a conditional-select option does not clear the other option's answers; they are sent anyway | Confirmed in source + resolver | Medium | All themes, portal + session | CONST-2329 · C270, C1366, C1367 |
| R3 | [CONST-1878] Number fields reject numbers and accept letters (carried over, still open on develop) | Confirmed in source + yup; reproduced in browser in CONST-1878 | High | All themes, portal + session | **CONST-1878** (already filed Jun 2025, still Todo) · C271, C1368, C1369, C1370 |
| R4 | [CONST-2330] Already-registered email shows "Registration failed!!" on non-English pages | Likely, depends on backend wording | Medium | Portal scope | CONST-2330 · C1371 |
| R5 | [CONST-2331] "Email domain not allowed for this portal" is never translated | Confirmed in source | Low | Portal scope | CONST-2331 · C1372 |
| R6 | Required session password (PASSWORD_ONLY) is not validated in the form | Confirmed in source + yup | Low–Medium | Session scope | CONST-2332 |
| R7 | [CONST-2333] Portal registration does not trim the email (session registration does) | **Browser-verified 1 Dec 2026 (R24):** the client sends the spaces, but the backend normalises them, so there is no functional impact | Lowest (suggest closing) | Portal scope | CONST-2333 · C1365 |

New tickets are children of epic CONST-2060 (2026 QA Admin Bugs) and labelled
`needs-browser-verification`.

**Browser run, 1 Dec 2026:** `08_registration_test.py` on dev portal
`68dbad0dd54a6a17a379995d` (Automated Test ORG; needs organiser approval; core fields
only), TestRail **R24** (R23 = first pass, with C262 corrected as a test bug). R2, R3
and R6 were not reachable on this portal: it has no conditional or number field, and no
dev portal is in SESSION mode. **Cleanup needed:** R1 left pending registrations for
`attendee@@test` and `not-an-email` on that portal, and the runs left about 8 `@example.com`
registrations.

Test-case maintenance (not a product bug): **C281** *Check the registration success
screen* describes a screen that is no longer shown. `setRegSuccess(true)` was removed
on purpose in `92be6286` *feat: login on registration*. Since then a successful
registration shows a toast and routes to `/home` or `/login`. The `RegistrationSuccess`
components and `regSuccess` state are now dead code. Suggest retiring C281 or
rewriting it to match C1136–C1138.

---

## R1. Core Email field has no format check

**Affected cases:** C265 (fails), new *Check no registration request is sent for an invalid email*

### What happens
`attendee@@test`, `not-an-email` and so on pass the form's validation. The request is
sent to `POST /portal/user/registration` (or `/session/{id}/register`). Whatever the
backend does with it is the only remaining check: either a junk account is created, or the
attendee sees the generic *"Registration failed!!"* toast with no field outlined.

### Root cause
`createSchema` replaces the rule for the three core fields with a bare *required* rule.
For `email` that throws away the `emailRegex` rule that `initializeAsOptional` set:

```js
['firstName', 'lastName', 'email'].forEach(fieldName => {
    ...
    if (field.inputType === 'text' || field.inputType === 'email') {
        rule = yup.string().required(...);          // no .matches(emailRegex)
```

| Theme | Line |
|---|---|
| `components/Theme/Default/Registration/index.js` | 70–79 |
| `components/Theme/Material/Registration/index.js` | 74–83 |
| `components/Theme/Modern/Registration/index.js` | 83–92 |

```
core email rule: yup.string().required()
  "attendee@@test"   PASS | emailRegex: false
  "not-an-email"     PASS | emailRegex: false
```

### Steps to reproduce
1. Portal with registration enabled (any auth type), fresh incognito window,
   DevTools → Network open.
2. Open `/<locale>/<portalID>/registration`.
3. Fill First Name, Last Name and every required field. Enter `attendee@@test` as Email.
4. Tick the Privacy Policy box, click **Register**.

**Expected:** Email outlined in red, toast *"Please complete all fields…"*, **no** POST.
**Actual (from source):** a POST to `/portal/user/registration` is sent with
`"email":"attendee@@test"`. Note the response. If it is 2xx, an account with an invalid
email now exists (High). If it is 4xx, the attendee only sees *"Registration failed!!"*
(Medium).
Repeat on the session register page: it uses the same rule.

### Suggested fix
`if (fieldName === 'email') rule = yup.string().trim().required(...).matches(emailRegex, ...)`.

---

## R2. Conditional-select: the unchosen option's answers are kept and sent

**Affected cases:** C270 (fails on "previously entered values … are cleared"), new
*Check only the selected conditional option's dependent fields are sent*

### What happens
An attendee picks option **A** of a conditional field and fills its child field(s).
They switch to option **B**, fill B's children and register. The request's
`optionalFields` holds **both** A's and B's answers, so the registrant record and any
export claim the attendee answered questions for an option they did not choose. Switching
back to A shows the earlier answers still filled in.

At session scope, the comment in `useRegistrationScope.js:121-122` says *"a conditional
branch the visitor did not pick must not be sent"*. The `!== ''` filter there
only drops empty values, so stale ones still go out.

### Root cause
The reset in the radio group's `onChange` never runs, because of operator precedence:

```js
combineArraysFromObject(field.conditionalValues) || [].forEach(item => setValue(item.inputName, ''));
//  = (non-empty array) || ([].forEach(...))  -> the forEach runs on [] or not at all
```

Default `index.js:247`, Material `:256`, Modern `:263`. react-hook-form keeps the
values of unmounted inputs (`shouldUnregister` defaults to false), and the yup object
schema does not strip unknown keys. The old branch's values therefore reach `onSubmit`:

```
precedence: `combineArraysFromObject(x) || [].forEach(...)` clears 0 fields
resolver values sent: {"firstName":"Ann","role":"Staff","studentId":"S-1",
                       "companyName":"STALE-FROM-OTHER-BRANCH","agree":true}
```

### Steps to reproduce
**Setup:** registration form with a conditional-select **Role** with options
*Student* (child text field **Student ID**) and *Staff* (child text field
**Department**). Publish.
1. Open the registration page, DevTools → Network.
2. Choose **Student**, type `S-123` in Student ID.
3. Choose **Staff**, type `Finance` in Department.
4. Choose **Student** again. *Actual:* Student ID still shows `S-123`. *Expected:* empty.
5. Choose **Staff**, fill the rest, tick the box, **Register**.

**Expected:** `optionalFields` = `{role: "Staff", department: "Finance", …}`.
**Actual:** also contains `studentId: "S-123"`.

### Suggested fix
```js
combineArraysFromObject(field.conditionalValues).forEach(item => setValue(item.inputName, ''));
```
Also only copy into `optionalFields` the children of the option that is selected.

---

## R3. Number fields reject numbers and accept letters (still open)

Already documented as defect 2 in `REGISTRATION_LANGUAGE_DEFECTS.md`. This review
**confirms it is unchanged on develop `6f00198c`** (Default `index.js:48-58`,
Material `52-62`, Modern `61-71`). The rules swap required and optional, and the transform returns the
raw string:

```
value ""     required: FAIL (typeError)     optional: FAIL (typeError)
value "42"   required: FAIL (typeError)     optional: FAIL (typeError)
value "abc"  required: PASS                 optional: FAIL (nullable)
number INSIDE a conditional branch -> yup.string(): "abc" = PASS
```

New in this review: a number field **inside a conditional option** uses a
`yup.string()` rule, so it accepts letters (`abc`). Session-level registration uses the
same rules, so a session with a Number custom field is affected too.

**Affected cases:** C271, new *required / optional / conditional number* cases.
Steps are in `REGISTRATION_LANGUAGE_DEFECTS.md` §2. For the conditional variant, put a
Number child **Age** under an option, pick it, type `abc`, and register: it is accepted.

**Suggested fix:**
```js
rule = yup.number().transform((v, o) => (o === '' || o == null ? undefined : v))
           .typeError(t('registration.Field is required!'));
rule = field.required ? rule.required(...) : rule.optional();
```

---

## R4. "Already registered" message on non-English pages (likely)

**Affected case:** new *Check the already-registered message in a non-English portal language*

### What the code does
`useRegistrationScope.js:178-182` shows the server's message only if it equals the
**translated** string. Otherwise it shows *"Registration failed!!"*:

```js
text: response?.message === `${ t('registration.A user with this email address is already registered') }`
    ? response?.message
    : `${ t('registration.Registration failed!!') }`,
```

On `/es` the comparison is with *"Ya existe un usuario registrado con esta direccion de
email"*. If the backend answers in English (or uses any wording other than the
portal's translation file, character for character), a Spanish attendee is told
*"Registro fallido"* and is never told to log in instead.

### Steps to reproduce
1. Portal with default or additional language **es** (also try de/fr).
2. Register `qa+dup@…` once on `/es/<portalID>/registration`.
3. In a fresh window, register the same email again on `/es/…`.

**Expected:** a toast saying the email is already registered, in Spanish.
**Likely actual:** *"Registro fallido"*. Check the response body in DevTools. If the
backend returns exactly the Spanish sentence from `public/locales/es/common.json`,
close this item.

**Suggested fix:** branch on status code or a stable error code, and show the
translated text.

---

## R5. Disallowed-domain message is hard-coded English

`useRegistrationScope.js:175-176`:
```js
if (error?.response?.data.message === 'Forbidden: Email domain not allowed for this portal') {
    swalToasterError.fire({ text: `Email domain not allowed for this portal` });
```
None of the 12 locale files has a key for it (`registration.Email domain not allowed for this portal` is
missing in en, es, de, fr, …), and the text is not passed through `t()`.

**Steps:** portal with an allowed-domain list and an additional language (e.g. de).
Open `/de/<portalID>/registration` and register with a disallowed domain.
**Expected:** German message. **Actual:** English *"Email domain not allowed for this portal"*.

---

## R6. Session PASSWORD_ONLY: the required password is not checked in the form

**Affected case:** new *Check a PASSWORD_ONLY session requires the shared password*

`useRegistrationScope.js:75-83` adds a `password` field with
`required: passwordRequired` (true for PASSWORD_ONLY), and the placeholder shows
`Password*`. But `initializeAsOptional` has no branch for `inputType: 'password'`, so the
field gets `yup.mixed().nullable(true)`, which accepts `""`. `buildRequest` (line 137)
then leaves the empty password out of the body, and the request goes to the backend
without one.

```
session password field (inputType "password") -> yup.mixed().nullable(true): "" = PASS
```

**Steps:** portal in SESSION registration mode. A session with *registration required*
and auth type **PASSWORD_ONLY**. Open `/<portalID>/session/<sessionId>/register` and fill
name and email. Leave **Password** empty and click Register.
**Expected:** Password outlined, no request.
**Actual (source):** a POST to `/session/<id>/register` with no `password`. Whatever
the backend replies appears in the notice; no field is outlined.

---

## R7. Portal registration does not trim the email

Session scope sends `email?.trim()` (`useRegistrationScope.js:130`). Portal scope sends
`email` exactly as typed (line 150), and its validation (R1) does not trim. An email pasted
with a trailing space (`qa@x.com `) goes out as is.

**Steps:** on `/<portalID>/registration` enter `qa+trim@yourdomain.com ` (trailing space)
and register. Check the request body. Then try to log in with the email *without* the
space.
**Expected:** stored as `qa+trim@yourdomain.com`, login works.
**Actual:** the body carries the space. Close the item if the backend trims and login works.

---

## Suggestions (not defects)

- `parseSessionAccessError` extracts `missingFields` from *"Missing required
  registration fields: …"*, but `AuthScopeNotice` never uses them. Outlining those
  inputs would match how the portal form flags its own errors.
- Default theme: `{(field?.inputType === 'select' && field?.values.length) && …}`
  (line 220) renders a literal `0` for a select with no options, and throws if
  `values` is missing. Material and Modern use `?.`. This can only happen through API or
  imported data.
- Every theme keeps `RegistrationSuccess`, `regSuccess` and `regSuccessMsg` although
  they are never shown (see the C281 note). Either delete them or bring the screen back for
  EMAIL_AND_PASSWORD portals, where the attendee is never told a password was emailed.
