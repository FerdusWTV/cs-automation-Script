"""Attendee-portal registration: portal level and session level (TestRail suite 8).

Feature review of 1 Dec 2026; defects in REGISTRATION_DEFECTS.md (R1-R7), cases
created by testrail_registration_cases.py.

  Portal level  (/<lang>/<portalID>/registration)   needs REG_PORTAL_URL
      Registration › Functional / UI                 C262 C263 C264 C265 C270 C272 C280
      Registration › Field Validation & Payload      C1364-C1369, C1373
      Registration › Functional (caret, PR #1109)    C1499 C1500   (test_12, test_13)
  Session level (/<lang>/<portalID>/session/<id>/register)   needs SESSION_REG_URL
      Registration › Session-Level Registration      C1375 C1377 C1378 C1379 C1382
                                                     C1386 C1387 C1388

Tests read the form instead of hard-coding fields, so they run on any portal theme.
A test whose precondition the configured portal does not meet (no conditional field,
no required custom field, no number field named) is SKIPPED and reported as blocked.

PyTestBasics/.env (dev names shown; prod reads NAME_PROD):

    REG_PORTAL_URL=https://<portal-host>/<portalID>     # PORTAL-mode portal, registration on
    REG_LANGUAGES=es,en                    # first = default language (shared with 07)
    REG_EMAIL=qa+reg-{id}@yourdomain.com   # {id} is replaced per registration
    REG_NUMBER_FIELD=age                   # optional: inputName of a REQUIRED number field
    REG_OPTIONAL_NUMBER_FIELD=age2         # optional: inputName of an OPTIONAL number field

    SESSION_REG_URL=https://<portal-host>/<portalID>/session/<sessionId>   # SESSION-mode portal,
                                           # an EMAIL_ONLY session that requires registration
    SESSION_REG_LANG=en

    ..\\venv\\Scripts\\pytest -v 08_registration_test.py --env=dev ^
        --testrail-out=registration_results.json ^
        --html=report_registration.html --self-contained-html
    python testrail_upload.py registration_results.json --suite-id 8 ^
        --name "Registration - dev - automated"

!! Passing runs REGISTER real attendees (about 4 portal + 1 session per run) and the
   portal emails them. Use plus-addressed emails and a dedicated test portal.

Expected to FAIL until fixed in the portal: C265/C1364 (R1), C270/C1367 (R2),
C1366 (R2), C1368/C1369 (R3). C1365 (R7) depends on the backend.
"""

import time
from urllib.parse import urlsplit

import pytest
from dotenv import load_dotenv
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

import registration_flow as rf
import ui

load_dotenv()

SUITE = 8
STATE = {}  # email registered by test_10, reused by test_11


def cases(*ids):
    return pytest.mark.testrail(*ids, suite=SUITE)


# ----------------------- FIXTURES ------------------------

@pytest.fixture(scope="module")
def portal(request):
    url = rf.env(request.config, "REG_PORTAL_URL")
    if not url:
        pytest.skip("REG_PORTAL_URL is not set — see the module docstring")
    parts = urlsplit(url.rstrip("/"))
    langs = rf.env(request.config, "REG_LANGUAGES", True) or "en"
    return {"origin": f"{parts.scheme}://{parts.netloc}", "path": parts.path,
            "lang": langs.split(",")[0].strip()}


@pytest.fixture(scope="module")
def session_page(request):
    url = rf.env(request.config, "SESSION_REG_URL")
    if not url:
        pytest.skip("SESSION_REG_URL is not set — see the module docstring")
    parts = urlsplit(url.rstrip("/"))
    segments = [s for s in parts.path.split("/") if s]
    if len(segments) < 3 or segments[-2] != "session":
        pytest.fail(f"SESSION_REG_URL must end in /<portalID>/session/<sessionId>, got {url}")
    return {"origin": f"{parts.scheme}://{parts.netloc}", "portal": segments[-3],
            "session": segments[-1],
            "lang": rf.env(request.config, "SESSION_REG_LANG", True) or "en"}


@pytest.fixture(scope="module")
def email_template(request):
    return rf.env(request.config, "REG_EMAIL")


@pytest.fixture
def driver():
    drv = rf.make_driver()
    rf.record_requests(drv)
    yield drv
    drv.quit()


def open_portal_form(driver, portal):
    driver.get(f"{portal['origin']}/{portal['lang']}{portal['path']}/registration")
    rf.wait_for_form(driver, f"/{portal['lang']} portal registration")


def session_url(sp, mode="register", session_id=None):
    return f"{sp['origin']}/{sp['lang']}/{sp['portal']}/session/{session_id or sp['session']}/{mode}"


def open_session_form(driver, sp):
    driver.get(session_url(sp))
    rf.wait_for_form(driver, "session register page")


def register_ok(driver, marker):
    """Submit, retrying once with digits in any flagged field (number fields render as text)."""
    rf.submit(driver)
    state, detail = rf.outcome(driver, marker)
    if state == "rejected" and rf.flagged_fields(driver):
        rf.fill(driver, None, numeric=set(rf.flagged_fields(driver)) - set(rf.CORE))
        rf.submit(driver)
        state, detail = rf.outcome(driver, marker)
    return state, detail


# ======================= PORTAL LEVEL =======================

@cases(280)
def test_01_required_fields_marked(driver, portal):
    open_portal_form(driver, portal)
    fields = rf.visible_fields(driver)
    missing = [n for n in rf.CORE if n not in fields]
    if missing:
        rf.fail(driver, f"core field(s) {missing} not on the form; shown: {sorted(fields)}")
    unmarked = [n for n in rf.CORE if not rf.is_required(fields[n])]
    if unmarked:
        rf.fail(driver, f"core field(s) {unmarked} have no asterisk in their placeholder")


@cases(263)
def test_02_empty_required_field_blocks_submit(driver, portal, email_template):
    open_portal_form(driver, portal)
    rf.fill(driver, rf.new_email(email_template, "empty"), skip={"lastName"})
    rf.submit(driver)
    state, detail = rf.outcome(driver, "/registration")
    if state == "success":
        rf.fail(driver, f"registered with Last Name empty ({detail})")
    if "lastName" not in rf.flagged_fields(driver):
        rf.fail(driver, f"Last Name not outlined; outlined: {rf.flagged_fields(driver)}, toast {detail!r}")
    if rf.requests(driver, rf.PORTAL_REGISTER_API):
        rf.fail(driver, "a registration request was sent although Last Name was empty")


@cases(265, 1364)
def test_03_invalid_email_is_not_sent(driver, portal, tr):
    """R1: the core Email has no format rule, so the request goes out."""
    for bad in ("attendee@@test", "not-an-email"):
        open_portal_form(driver, portal)
        rf.fill(driver, bad)
        rf.submit(driver)
        sent = not rf.no_request_after_submit(driver, rf.PORTAL_REGISTER_API)
        tr.check(1364, not sent, f"'{bad}': a POST to {rf.PORTAL_REGISTER_API} was sent (defect R1)")
        tr.check(265, "email" in rf.flagged_fields(driver),
                 f"'{bad}': Email not outlined as invalid; outlined {rf.flagged_fields(driver)}, "
                 f"toast {rf.toast_text(driver)!r}")
    tr.done()


@cases(272)
def test_04_privacy_policy_required(driver, portal, email_template):
    open_portal_form(driver, portal)
    rf.fill(driver, rf.new_email(email_template, "agree"))
    rf.submit(driver, accept=False)
    if not rf.no_request_after_submit(driver, rf.PORTAL_REGISTER_API):
        rf.fail(driver, "registration was sent without accepting the Privacy Policy")
    if "/registration" not in driver.current_url:
        rf.fail(driver, f"left the registration page without accepting the policy: {driver.current_url}")


def _conditional_with_children(driver):
    """(group name, radios, {option index: [child input names]}) for the first
    conditional-select whose options reveal text inputs; None if there is none."""
    for name, radios in rf.radio_groups(driver).items():
        before = set(rf.text_inputs(driver))
        children = {}
        for i, radio in enumerate(radios):
            ui.js_click(driver, radio)
            time.sleep(0.7)
            children[i] = sorted(set(rf.text_inputs(driver)) - before)
        if any(children.values()):
            return name, radios, children
    return None


@cases(270, 1367)
def test_05_switching_conditional_option_clears_children(driver, portal):
    """R2: the reset in the radio onChange never runs (operator precedence)."""
    open_portal_form(driver, portal)
    found = _conditional_with_children(driver)
    if not found:
        pytest.skip("no conditional-select field with dependent text fields on this form")
    name, radios, children = found
    a = next(i for i, c in children.items() if c)
    b = next((i for i in children if i != a), None)
    if b is None:
        pytest.skip("conditional field has a single option")
    ui.js_click(driver, radios[a])
    time.sleep(0.7)
    child = children[a][0]
    rf.set_text(rf.text_inputs(driver)[child], "STALE-VALUE")
    ui.js_click(driver, radios[b]); time.sleep(0.7)
    ui.js_click(driver, radios[a]); time.sleep(0.7)
    value = rf.text_inputs(driver)[child].get_attribute("value")
    if value:
        rf.fail(driver, f"'{child}' (child of {name} option {a}) still holds {value!r} after switching "
                        "away and back — the other option's values are not cleared (defect R2)")


@cases(1366)
def test_06_only_selected_option_children_are_sent(driver, portal, email_template):
    open_portal_form(driver, portal)
    found = _conditional_with_children(driver)
    if not found:
        pytest.skip("no conditional-select field with dependent text fields on this form")
    name, radios, children = found
    a = next(i for i, c in children.items() if c)
    b = next((i for i in children if i != a), None)
    if b is None:
        pytest.skip("conditional field has a single option")
    only_a = set(children[a]) - set(children[b])
    if not only_a:
        pytest.skip("both options reveal the same child fields")
    ui.js_click(driver, radios[a]); time.sleep(0.7)
    for child in only_a:
        rf.set_text(rf.text_inputs(driver)[child], "STALE-VALUE")
    ui.js_click(driver, radios[b]); time.sleep(0.7)
    rf.fill(driver, rf.new_email(email_template, "cond"))
    state, detail = register_ok(driver, "/registration")
    sent = rf.requests(driver, rf.PORTAL_REGISTER_API)
    if not sent:
        rf.fail(driver, f"no registration request was sent ({state}: {detail})")
    optional = (sent[-1]["body"] or {}).get("optionalFields", {})
    leaked = sorted(k for k in only_a if optional.get(k))
    if leaked:
        rf.fail(driver, f"optionalFields carries {leaked} from the unselected option of '{name}': "
                        f"{optional} (defect R2)")


def _number_case(driver, portal, email_template, field, bad_value):
    open_portal_form(driver, portal)
    if field not in rf.visible_fields(driver):
        rf.fail(driver, f"number field '{field}' (from .env) is not on the form")
    rf.fill(driver, rf.new_email(email_template, "num"), values={field: bad_value})
    rf.submit(driver)
    return not rf.no_request_after_submit(driver, rf.PORTAL_REGISTER_API)


@cases(1368, 271)
def test_07_required_number_field(driver, portal, email_template, request, tr):
    field = rf.env(request.config, "REG_NUMBER_FIELD", True)
    if not field:
        pytest.skip("REG_NUMBER_FIELD is not set")
    sent = _number_case(driver, portal, email_template, field, "abc")
    for cid in (1368, 271):
        tr.check(cid, not sent and field in rf.flagged_fields(driver),
                 f"'abc' in required number field '{field}' was accepted (sent={sent}) (defect R3)")
    if not sent:
        rf.set_text(rf.text_inputs(driver)[field], "42")
        rf.submit(driver)
        state, detail = rf.outcome(driver, "/registration")
        for cid in (1368, 271):
            tr.check(cid, state == "success" and field not in rf.flagged_fields(driver),
                     f"'42' in required number field '{field}' was rejected ({state}: {detail}) (defect R3)")
    tr.done()


@cases(1369)
def test_08_optional_number_field_can_be_empty(driver, portal, email_template, request):
    field = rf.env(request.config, "REG_OPTIONAL_NUMBER_FIELD", True)
    if not field:
        pytest.skip("REG_OPTIONAL_NUMBER_FIELD is not set")
    open_portal_form(driver, portal)
    rf.fill(driver, rf.new_email(email_template, "optnum"), skip={field})
    rf.submit(driver)
    state, detail = rf.outcome(driver, "/registration")
    if state != "success":
        rf.fail(driver, f"rejected with optional number '{field}' empty ({state}: {detail}); "
                        f"outlined {rf.flagged_fields(driver)} (defect R3)")


@cases(1365)
def test_09_email_is_trimmed(driver, portal, email_template):
    open_portal_form(driver, portal)
    email = rf.new_email(email_template, "trim")
    rf.fill(driver, email, values={"email": f"  {email}  "})
    rf.submit(driver)
    rf.outcome(driver, "/registration")
    sent = rf.requests(driver, rf.PORTAL_REGISTER_API)
    if not sent:
        rf.fail(driver, "no registration request was sent")
    body_email = (sent[-1]["body"] or {}).get("email")
    if body_email != email:
        rf.fail(driver, f"request carried email {body_email!r}, expected {email!r} (defect R7)")


@cases(262, 1373)
def test_10_register_and_request_body(driver, portal, email_template, tr, request):
    """C262 on an open portal. On a portal that needs organiser approval the
    expected outcome is the 'organiser will review' info toast instead, which is
    C266; C262's precondition is then not met, so it is not reported at all."""
    open_portal_form(driver, portal)
    email = rf.new_email(email_template, "ok")
    rf.fill(driver, email)
    state, detail = register_ok(driver, "/registration")
    if state == "pending":
        # Report against C266 (admin approval) instead of C262 for this portal.
        request.node.add_marker(pytest.mark.testrail(266, 1373, suite=SUITE), append=False)
        tr.check(266, "/registration" in driver.current_url,
                 f"pending registration navigated away to {driver.current_url}")
    else:
        tr.check(262, state == "success", f"registration did not succeed ({state}: {detail}); "
                                          f"outlined {rf.flagged_fields(driver)}")
    if state in ("success", "pending"):
        STATE["email"] = email
    sent = rf.requests(driver, rf.PORTAL_REGISTER_API)
    tr.check(1373, bool(sent), "no registration request was recorded")
    if sent:
        url, body = sent[-1]["url"], sent[-1]["body"] or {}
        tr.check(1373, f"language={portal['lang']}" in url, f"URL lacks language={portal['lang']}: {url}")
        for key in ("portalId", "email", "firstName", "lastName", "authenticationType", "optionalFields", "portalName"):
            tr.check(1373, body.get(key) not in (None, ""), f"body has no {key}: {body}")
        tr.check(1373, body.get("email") == email, f"body email {body.get('email')!r} != {email!r}")
        leaked = [k for k in ("agree", "email", "firstName", "lastName") if k in (body.get("optionalFields") or {})]
        tr.check(1373, not leaked, f"optionalFields contains {leaked}")
    tr.done()


@cases(264)
def test_11_already_registered_email(driver, portal):
    email = STATE.get("email")
    if not email:
        pytest.skip("test_10 did not register an attendee to reuse")
    open_portal_form(driver, portal)
    rf.fill(driver, email)
    rf.submit(driver)
    state, detail = rf.outcome(driver, "/registration")
    if state == "success":
        rf.fail(driver, f"registering {email} a second time succeeded ({detail})")
    if not detail:
        rf.fail(driver, "second registration was refused without any message")


# ---- caret stays in the field while typing (portal PR #1109, 6fd23836 / 10264e53) ----

_CARET_PROBE = ("return [document.activeElement === window.__caretEl, document.contains(window.__caretEl), "
                "window.__caretEl && window.__caretEl.value]")


def _caret_steps(driver, el):
    """Type, keep typing, empty with backspace, type again; record whether the SAME input
    keeps focus after each key (a remount replaces the node and the caret leaves it)."""
    from selenium.webdriver.common.keys import Keys
    el.click()
    driver.execute_script("window.__caretEl = arguments[0];", el)
    problems = []
    for label, keys in (("first character", "Q"), ("more characters", "ab"),
                        ("backspace to empty", Keys.BACKSPACE * 3), ("type again", "Z")):
        driver.switch_to.active_element.send_keys(keys)
        time.sleep(0.6)
        focused, attached, value = driver.execute_script(_CARET_PROBE)
        if not (focused and attached):
            problems.append(f"after {label}: focus left the input (same node focused={focused}, "
                            f"still in page={attached})")
    final = driver.execute_script("return document.activeElement && document.activeElement.value")
    return problems, final


@cases(1499)
def test_12_caret_stays_in_registration_field(driver, portal):
    """C1499: the first key and the emptying backspace used to remount the form (6fd23836)."""
    open_portal_form(driver, portal)
    box = rf.form(driver).find_element(By.CSS_SELECTOR, "input[name='firstName']")
    problems, final = _caret_steps(driver, box)
    print(f"   caret problems: {problems}; final value {final!r}")
    if problems or final != "Z":
        rf.fail(driver, f"registration field lost the caret: {problems}; final value {final!r} (expected 'Z')")


@cases(1500)
def test_13_caret_stays_in_login_email(driver, portal):
    """C1500: the auth pages no longer remount their theme on every render (10264e53)."""
    driver.get(f"{portal['origin']}/{portal['lang']}{portal['path']}/login")
    try:
        box = WebDriverWait(driver, 60).until(
            lambda d: next((e for e in d.find_elements(By.CSS_SELECTOR, "form input[name='email'], form input[type='email']")
                            if e.is_displayed()), None))
    except Exception:
        pytest.skip(f"Blocked: no login email field on {driver.current_url}")
    problems, final = _caret_steps(driver, box)
    print(f"   login caret problems: {problems}; final value {final!r}")
    if problems or final != "Z":
        rf.fail(driver, f"login email field lost the caret: {problems}; final value {final!r} (expected 'Z')")


# ======================= SESSION LEVEL =======================

@cases(1375, 1377)
def test_20_session_register_page(driver, session_page, tr):
    open_session_form(driver, session_page)
    names = [el.get_attribute("name") for el in rf.form(driver).find_elements(By.CSS_SELECTOR, "input[name]")
             if el.is_displayed()]
    tr.check(1375, bool(driver.find_elements(By.CSS_SELECTOR, rf.SESSION_TITLE_CSS)), "no session title shown")
    tr.check(1375, bool(driver.find_elements(By.CSS_SELECTOR, rf.BACK_CSS)), "no 'Back to sessions' link")
    tr.check(1375, all(n in names for n in rf.CORE), f"core fields missing; inputs: {names}")
    dupes = [n for n in rf.CORE if names.count(n) > 1]
    tr.check(1377, not dupes, f"identity field(s) rendered more than once: {dupes}")
    tr.done()


@cases(1378)
def test_21_session_required_field_blocks_submit(driver, session_page, email_template):
    open_session_form(driver, session_page)
    target = rf.custom_required_text(driver)
    if not target:
        pytest.skip("the session form has no required custom text field")
    rf.fill(driver, rf.new_email(email_template, "sreq"), skip={target})
    rf.submit(driver)
    if not rf.no_request_after_submit(driver, rf.SESSION_REGISTER_API):
        rf.fail(driver, f"session registration sent with required '{target}' empty")
    if target not in rf.flagged_fields(driver):
        rf.fail(driver, f"'{target}' not outlined; outlined {rf.flagged_fields(driver)}")


@cases(1379, 1382)
def test_22_session_register_then_register_again(driver, session_page, email_template, tr):
    open_session_form(driver, session_page)
    email = rf.new_email(email_template, "sess")
    rf.fill(driver, email)
    state, detail = register_ok(driver, "/register")
    tr.check(1379, state == "success", f"session registration did not succeed ({state}: {detail})")
    sent = rf.requests(driver, rf.SESSION_REGISTER_API)
    tr.check(1379, bool(sent) and (sent[-1]["body"] or {}).get("email") == email,
             f"register request missing or wrong email: {sent[-1:] }")

    if state == "success":
        second = rf.make_driver()
        try:
            second.get(session_url(session_page))
            rf.wait_for_form(second, "session register page (second visitor)")
            rf.fill(second, email)
            rf.submit(second)
            state2, detail2 = rf.outcome(second, "/register")
            tr.check(1382, state2 == "rejected", f"second registration with {email} was not refused ({state2})")
            buttons = second.find_elements(By.CSS_SELECTOR, f"{rf.NOTICE_CSS} button")
            tr.check(1382, bool(buttons), f"no 'Log in instead' button in the notice ({detail2!r})")
            if buttons:
                ui.js_click(second, buttons[0])
                WebDriverWait(second, 15).until(lambda d: d.current_url.rstrip("/").endswith("/login"),
                                                message="")
                tr.check(1382, second.current_url.rstrip("/").endswith(f"{session_page['session']}/login"),
                         f"'Log in instead' opened {second.current_url}")
        except Exception as exc:  # keep the 1379 result if only the second half breaks
            tr.check(1382, False, f"{type(exc).__name__}: {exc}")
        finally:
            second.quit()
    else:
        tr.check(1382, False, "not run: the first registration failed")
    tr.done()


@cases(1386)
def test_23_unknown_session_shows_no_session_found(driver, session_page):
    driver.get(session_url(session_page, session_id="000000000000000000000000"))
    time.sleep(12)  # the agenda list must load before 'No Session Found' can render
    if driver.find_elements(By.CSS_SELECTOR, "input[name='firstName']"):
        rf.fail(driver, "a register form was rendered for a session id that does not exist")
    if "/register" not in driver.current_url:
        rf.fail(driver, f"unknown session redirected to {driver.current_url} instead of 'No Session Found'")


@cases(1387)
def test_24_portal_pages_closed_on_session_level_portal(driver, session_page, tr):
    for page in ("registration", "login"):
        driver.get(f"{session_page['origin']}/{session_page['lang']}/{session_page['portal']}/{page}")
        try:
            WebDriverWait(driver, 20).until(lambda d: f"/{page}" not in d.current_url)
        except Exception:
            pass
        # The guard sends these to /home; a portal whose homepage is off forwards /home on to
        # its first page (/session, a custom page, ...), so "left the page" is the contract.
        url = driver.current_url
        tr.check(1387, f"/{page}" not in url and "/portal-status" not in url
                 and not driver.find_elements(By.CSS_SELECTOR, "input[name='email']"),
                 f"/{page} on a SESSION-level portal ended on {url} (still a portal {page} form)")
    tr.done()


@cases(1388)
def test_25_session_register_links(driver, session_page, tr):
    open_session_form(driver, session_page)
    links = driver.find_elements(By.CSS_SELECTOR, rf.LOGIN_LINK_CSS)
    if links:
        ui.js_click(driver, links[0])
        try:
            WebDriverWait(driver, 15).until(lambda d: "/register" not in d.current_url)
        except Exception:
            pass
        tr.check(1388, driver.current_url.rstrip("/").endswith(f"{session_page['session']}/login"),
                 f"'Already registered?' opened {driver.current_url}, expected the session login page")
        open_session_form(driver, session_page)
    back = driver.find_elements(By.CSS_SELECTOR, rf.BACK_CSS)
    tr.check(1388, bool(back), "no 'Back to sessions' link")
    if back:
        ui.js_click(driver, back[0])
        try:
            WebDriverWait(driver, 15).until(lambda d: "/register" not in d.current_url)
        except Exception:
            pass
        tr.check(1388, driver.current_url.rstrip("/").endswith(f"{session_page['portal']}/session"),
                 f"'Back to sessions' opened {driver.current_url}")
    tr.done()
