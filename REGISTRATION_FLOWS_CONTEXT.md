# Registration & Login Flows: how the system SHOULD behave

> **Use this file as the reference for expected behaviour.** It records how the product owner
> says registration and login must work. It does not describe how the code happens to be
> written. When the code or a test disagrees with this file, that is a finding: report it,
> don't "fix" the expectation. Update this file when the product owner decides something new.
>
> Sources:
> - the registration matrix the product owner gave on 12 Dec 2026, saved as `images/image.png`;
> - the user's explanations of 12 Dec 2026;
> - decisions recorded on 8 Dec and 10 Dec 2026, see `SESSION_REGISTRATION_STATUS_20261210.md`.

---

## 1. Column meanings (the user's definitions)

| Column | Meaning |
|---|---|
| **Registration** | The visitor must **register** (fill the registration form) before getting in. |
| **Invitee** | Invite-only is **on**: only people on the invitee list get in, and **registration is disabled**: no registration page and no "register" link. |
| **Email** | The **login** asks for an email. |
| **Password** | The **login** asks for a password. *Don't send*: the password is **not** emailed; the visitor already knows it, because the organiser shares it. *Send*: the password **is** emailed to the visitor. |
| **Single Password** | Only the **one password the admin set** is valid; there are no per-user passwords. |
| **Login** | **Yes**: after registering, the visitor must still **log in**; registering does not let them in. **No**: registering or entering the email lets them straight in. **Only**: there is only a login page, with no registration at all. |

---

## 2. Portal level (Access Level = Whole Portal): all 8 types

The admin sets these on Portal → Registration Access. `authType` is the backend value. "Invite-only" is the Invitees switch.

| # | Type | Admin setting (authType, switches) | Registration | Invitee | Email | Password | Single PW | Login |
|---|---|---|---|---|---|---|---|---|
| P1 | **Email only** | `EMAIL_ONLY`, Registration Required on, invite-only off | Yes | No | Yes | No | No | No |
| P2 | **Email only Invitee** | `EMAIL_ONLY`, invite-only on | No | Yes | Yes | No | No | No |
| P3 | **Email & Password** | `EMAIL_AND_PASSWORD`, Registration Required on | Yes | No | Yes | Yes | No | Yes |
| P4 | **Email & Password Invitee** | `EMAIL_AND_PASSWORD`, invite-only on | No | Yes | Yes | Yes | No | Only |
| P5 | **Single Password** | `PASSWORD_ONLY`, Registration Required on, single password set | Yes | No | Yes | Yes (don't send) | Yes | Yes |
| P6 | **Single Password Invitee** | `PASSWORD_ONLY`, invite-only on, single password set | No | Yes | Yes | Yes (send) | Yes | Only |
| P7 | **No Reg Single Password** | `PASSWORD_ONLY_WITHOUT_REGISTRATION`: "Login via Single Password and Email (no registration)" | No | No | Yes | No* | Yes | Only |
| P8 | **Password only [new]** | `OPEN_PORTAL_PASSWORD_ONLY`: "Login via Password only (no email)" | No | No | No | No* | Yes | Only |

\* In P7 and P8 the "Password" column is **No** because nobody gets a personal password. The visitor still types the **single** password, which is what the Single Password column means.

### Expected visitor journey per type

- **P1 Email only**
  - `/registration` shows the form, with the email and the configured fields.
  - Submitting it **lets the visitor in**, with no separate login.
  - A returning visitor logs in with the **email only**; there is no password box.
- **P2 Email only Invitee**
  - There is no registration page, and `/registration` must not offer a form.
  - The login page asks for the **email only**.
  - An email on the invitee list gets in. Any other email is refused with a clear message.
- **P3 Email & Password**
  - The visitor registers, and registering does **not** let them in.
  - The visitor **waits for the emailed password** and then logs in with email + password. This is by design (decision of 10 Dec 2026).
  - Forgot / reset password are available.
- **P4 Email & Password Invitee**
  - The visitor sees the **login page only**, with email + password.
  - Only invitees get in, each with the password for their account.
  - There is no registration form or link.
- **P5 Single Password**
  - The visitor registers. The password is **not** emailed, because the visitor already has the organiser's single password.
  - After registering, the visitor **logs in** with email + the single password.
  - An unregistered email together with the right password is refused ("Bad Credentials"). This is by design.
- **P6 Single Password Invitee**
  - The visitor sees the **login page only**.
  - Invitees **receive the single password by email**, then log in with email + single password.
  - A non-invitee is refused even with the right password.
- **P7 No Reg Single Password**
  - The visitor sees the **login page only**: any email + the single password lets them in.
  - There is no registration form.
  - A wrong password is refused.
- **P8 Password only [new]**
  - The visitor sees the **login page only**, with **no email field** and only the single password.
  - The right password lets them in. A wrong one is refused.

### Rules that hold for every type

- When **registration is disabled** (P2, P4, P6, P7, P8), the portal shows no registration form and no "Register" link, and `/registration` does not let anyone register.
- Where the Password column is **No**, the login shows **no password box**. P7 and P8 are the exception: they show the single-password box.
- With **Single Password** on, no other password works: not an old one, not a per-user one.
- Turning invite-only on **disables registration**: Registration Required goes off.
- The admin must not silently change the login type when Registration Required or invite-only is toggled. This was CONST-2450 on dev.

---

## 3. Session level (Access Level = Each Session): available types only

At **Each Session**, the portal-wide `/registration` and `/login` are closed. Each gated session has its own `/session/<id>/register`, `/login`, `/forgot-password` and `/reset-password` pages. Gated sessions show a **lock** on their card.

**Available at session level:** S1–S6 below. **Not available:** P7 *No Reg Single Password* and P8 *Password only [new]*. Since admin PR #981 these two are **portal-only by design** (decision of 8 Dec 2026): a session neither offers them nor accepts them, and the API returns 400.

| # | Type | authType, switches | Registration | Invitee | Email | Password | Single PW | Login |
|---|---|---|---|---|---|---|---|---|
| S1 | Email only | `EMAIL_ONLY`, Registration Required on | Yes | No | Yes | No | No | No |
| S2 | Email only Invitee | `EMAIL_ONLY`, invite-only on | No | Yes | Yes | No | No | No |
| S3 | Email & Password | `EMAIL_AND_PASSWORD`, Registration Required on | Yes | No | Yes | Yes | No | Yes |
| S4 | Email & Password Invitee | `EMAIL_AND_PASSWORD`, invite-only on | No | Yes | Yes | Yes | No | Only |
| S5 | Single Password | `PASSWORD_ONLY`, Registration Required on, session password | Yes | No | Yes | Yes (don't send) | Yes | Yes |
| S6 | Single Password Invitee | `PASSWORD_ONLY`, invite-only on, session password | No | Yes | Yes | Yes (send) | Yes | Only |

### Session-specific rules

- The session registration form asks for **no password**. This is by design (8 Dec 2026). Passwords are emailed (S3) or are the session's single password (S5).
- Registering for or logging in to session A opens **only A**. Other gated sessions stay locked, and ungated sessions stay open.
- Invite-only sessions (S2, S4, S6) open on the **login** page, with no register form.
- After an S3 registration the visitor lands on the session login page and waits for the emailed password. This is by design (10 Dec 2026).
- **S6, Single Password Invitee:** an invitee can log in only **after their invitation has been sent** (status SENT in the Invitees list). An invitee still **PENDING**, because the email was never sent, must be refused even with the correct session password. The same rule applies to every invite-only type, S2/S4/S6 and P2/P4/P6 (confirmed by the user, 12 Dec 2026). On prod a PENDING invitee is let in for S6, S2, P6 and P2: CONST-2482. S4 and P4 hold only because the password exists only in the invitation email.
- A session with S5/S6 and **no password set** must not save, because nobody could get in. This was CONST-2347 on dev.
- Switching the portal back to Whole Portal turns session-level registration off on every session, but **must keep each session's rules**. This was CONST-2455 on dev.
- Opening a custom page must not remove a visitor's session access. This was CONST-2356 on dev.

---

## 4. How the admin sets each type (observed on prod, 12 Dec 2026)

All 14 types passed on prod. See `PROD_REGRESSION_REPORT_20261212.md`.

- **Pages.** Portal level is set on three Registration pages. Each has its own Save & Next, and all three write `branding.portalAccessRules`:
  - **Registration Access** (`/usermanagement`): the Access Level radio and Registration Required;
  - **Invite Attendees** (`/inviteuser`): the invite-only switch, CSV upload (First Name, Last Name, Email), "+ Add Single Attendee", and "Send Invitations" with a "Send all / Send only new" menu;
  - **Access Management** (`/access-management`): Login Required, the 5 login-type checkboxes and the Single Password box.
- **Login Required is on for every gated type.** The matrix's "Login" column is the visitor journey, not this switch. Turning Registration Required on turns Login Required on, and turning Login Required off turns Registration Required off.
- **Session level** is the session's Manage → REGISTRATION ACCESS tab. It has Registration Required, Login Required, Only invited, the 3 login types and a Save button. Its **Invitees** tab has "+ Add Attendee", "Download List" and "Send Invitations". The session's rules are at `session_management/api/v1/session/{id}/access-rules`.
- **Invitations.** "Send Invitations" sends the password that the type needs: the invitee's own for Email & Password Invitee, the single password for Single Password Invitee. The email reads "Username: … / Password (if required): …".

## 4a. Live Registration (approval), portal level

Live Registration is set in the admin under Registration Access > **Live Registration** tab, with its switch and approval list. It applies to the types that register visitors: Email only, Email & Password and Single Password. Per the user (12 Dec 2026):

- **While Live Registration is on, nobody gets in by registering.** The visitor sees "Thank you for your registration, the organiser will review your access request shortly". Logging in is refused with "You are not authorised to access this event, please contact the organiser for assistance". The admin list shows them as PENDING.
- **Approve** (✓ in the Action column): status APPROVED, and the usual email goes out.
  - Email only: the email has the username.
  - Email & Password: it carries the password.
  - Single Password: it carries no password, because the visitor uses the organiser's single password.

  After approval the visitor logs in as their login type requires.
- **Reject** (red button): status DECLINED. The visitor stays out, even if they register again. On prod (12 Dec) **no rejection email** is sent; nobody has said one is required (open product question).
- Verified on prod on 12 Dec 2026 (TestRail C1541–C1543, run R72).

## 5. Environment notes

- **Prod:** use only Test Organization For Production, Internal Testing ConnecStudio and Wtv Developers (`ALLOWED_ORGS_PROD`). Settings that change portal-wide registration are only ever changed on a portal the run created itself.
- Registrations on a real portal **send real emails**, so use addresses the team owns. The Email & Password and Single Password Invitee flows need the emailed password: ask the user for it.
- Earlier defect reports, for context only (they are not the expectation):
  - `REGISTRATION_DEFECTS.md`
  - `REGISTRATION_ACCESS_LEVEL_DEFECTS.md`
  - `SESSION_REGISTRATION_DEFECTS.md`
  - `ADMIN_REGISTRATION_DEFECTS.md`
