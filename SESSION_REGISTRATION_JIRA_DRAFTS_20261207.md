# Jira drafts: session registration, tester notes (7 Dec 2026)

Ready to post to **mediafrontier.atlassian.net**, project **CONST**, type **Bug**, parent **CONST-2308**.
Labels on all: `qa-bug`, `session-level-registration`, plus `browser-verified` (or `needs-browser-verification` for SA14).
Duplicate check: compared with CONST-2345…2366 and CONST-2332 (see SESSION_REGISTRATION_DEFECTS.md). None has the same cause. Related tickets are noted under each.
Evidence: TestRail **R36** (Admin, S7) and **R37** (Portal, S8), dev portal "Automated Session Reg Portal".

---

## 1. SB1 · `BE' [Session Management] Session can't be set to "No-registration single password" or "Password only"`
Priority: High

**What happens**
On a session, choosing "Login via Single Password and Email (no registration required)" or "Login via Password only (no email required)" fails. The server says these types are "not available for a session".

**Steps**
1. Portal at Session level. Open a session › Registration Access.
2. Turn Login Required on and pick one of the two options above.
3. Save.

**Expected:** the session saves. Both types are in the registration matrix and the backend contract, and the admin offers them.
**Actual:** 400 – "PASSWORD_ONLY_WITHOUT_REGISTRATION is not available for a session: use EMAIL_ONLY, EMAIL_AND_PASSWORD or PASSWORD_ONLY" (same for OPEN_PORTAL_PASSWORD_ONLY). This worked on 2 Dec.
**Fix:** allow both types again. If they were removed on purpose, update the contract and hide the two options in the admin.
**Ref:** TestRail C1416, C1417, C1408 (R37). QA id SB1.

## 2. SB2 · `BE' [Attendees] Wrong session password still registers the visitor`
Priority: High

**What happens**
On a Single Password session, someone who doesn't know the session password can still register.

**Steps**
1. Session with Registration on and "Login via Single Password".
2. Register with any email and a wrong password.

**Expected:** registration is refused and no user is created.
**Actual:** the register call returns 200 and the user appears in the session's user list.
**Fix:** check the password against the session password before creating the user.
**Ref:** TestRail C1421 (R37). QA id SB2.

## 3. SB3 · `BE' [Attendees] Email & password registration logs the visitor straight in`
Priority: Medium

**What happens**
After registering on an Email & Password session, the visitor goes straight into the session. The product wants them to log in after registering.

**Steps**
1. Session with Registration + Login on, "Login via Email and Password".
2. Register with an email and a password.

**Expected:** a "registered, please log in" message, then the login page.
**Actual:** the register call returns a login token, so the session opens at once.
**Fix:** product to confirm. Then stop returning a token from register for this type; the portal will then send the visitor to the login page.
**Ref:** TestRail C1420 (R37). QA id SB3.

## 4. SP11 · `FE' Portal | Session register | Single-password registration works but shows "Something went wrong"`
Priority: High

**What happens**
Registering for a Single Password session works, but the visitor sees an error and stays on the form.

**Steps**
1. Session with Registration on, "Login via Single Password", session password set.
2. Register with the right session password.

**Expected:** a success message, then the login page.
**Actual:** "Something went wrong, please try again" appears and the form stays open. The user was in fact registered, and logging in afterwards works. The field is also only labelled "Password", so visitors don't know to type the session password.
**Cause:** `useSessionAuthOutcome.js:40-47` treats a successful response without a token as an error. For this type the server sends no token.
**Fix:** when there is no token, show "Registration successful, please log in" and open the session login page. Label the field "Session password".
**Related:** CONST-2332 (field not required), SB2.
**Ref:** wtv.sharestudio-portal develop @ 6f00198c. TestRail C1421 (R37). QA id SP11.

## 5. SP12 · `FE' Portal | Session register | "Log in instead" sends the visitor back to the register page`
Priority: High

**What happens**
A visitor who already registered can't get back into the session.

**Steps**
1. Register for an Email-only session.
2. In a new browser, register again with the same email.
3. Click "Log in instead".

**Expected:** the visitor gets back into the session.
**Actual:** the page goes to the login page and straight back to the register page, so there is no way in.
**Cause:** the button is always shown, but Email-only sessions don't allow the login page (`GetSessionAccessRule.js:41`, `SessionAccess/index.js:69-74`).
**Fix:** let Email-only visitors log in with their email (the backend supports it), or let a repeat registration give access again. Hide the button when login isn't possible.
**Ref:** TestRail C1419 (R37). QA id SP12.

## 6. SP13 · `FE' Portal | Session page | Session page loads twice when opening a session`
Priority: Medium

**What happens**
When a visitor opens a session (after registering or directly), the page visibly loads twice.

**Steps**
1. Register for a session; it opens. Or open a session you already have access to.
2. Watch the page and the Network tab.

**Expected:** the page loads once.
**Actual:** the session details are requested 2–3 times and the layout twice. The page flashes and reloads.
**Cause:** `pages/[portalID]/session/[sessionId].js:42-71` creates a component inside the render function, so the whole session view is rebuilt each time the page updates.
**Fix:** move that component outside the render function.
**Note:** the tester marked this FE+BE. The repeat requests come from the portal, so no backend change seems needed.
**Ref:** TestRail C1422 (R37). QA id SP13.

## 7. SA13 · `FE' Admin | Session Invitees | No CSV upload, and the Download List / Send Invitations buttons look broken`
Priority: Medium

**What happens**
The session's Invitees tab is missing tools the portal Invite page has.

**Steps**
1. Session with Login + Invite only on. Open Registration Access › Invitees.

**Expected:** a CSV upload, and styled Download List / Send Invitations buttons, as on the portal Invite page.
**Actual:**
- There is no CSV upload; invitees can only be added one at a time.
- Download List and Send Invitations show as plain grey browser buttons.
- The downloaded list has "undefined" in the Password column.

**Cause:** the upload exists only on the portal page (`SessionInvitees.js:16-17`). The button styles only apply inside `.invite-user-root` (`inviteUser.scss`). The list prints `item.password`, which session users don't have (`InviteUserTable.js:93-95`).
**Fix:** add the CSV upload to the session tab (saving to the session invitee API); apply the button styles; leave the password empty.
**Ref:** wtv.sharestudio2.0 develop @ 4289f161. TestRail C1413 (R36). QA id SA13.

## 8. SA14 · `FE' Admin | Session Registration Access | Invite only can be turned on for login-only password types`
Priority: Low · label `needs-browser-verification`

**What happens**
The admin can save Invite only together with "Single Password and Email (no registration)" or "Password only (no email)". The matrix says these are login-only, with no invitees. "Password only" has no email, so no invitee could ever log in.

**Expected:** Invite only is disabled for these two types.
**Actual:** nothing stops it (`InviteOnly.js:17-33`, `Login.js:63-76`, `helper.js:75-95`).
**Fix:** disable Invite only for these types, and block the combination before save.
**Note:** this can't be tried in the browser while SB1 blocks these types.
**Ref:** TestRail C1414 (R36, Blocked). QA id SA14.
