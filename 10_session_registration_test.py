"""Session-level registration end to end: admin + attendee portal (dev only).

Feature: wtv.sharestudio2.0 PR #980 + wtv.sharestudio-portal PR #1104 (Jira epic CONST-2308).
Defects: SESSION_REGISTRATION_DEFECTS.md (SA1-SA11, SP1-SP10 = CONST-2345..2365).

The suite owns ONE dev portal, "Automated Session Reg Portal", in the dev org/client the
other registration suites use. It is created on the first run and its ids are kept in
`session_reg_state.json`, so later runs reuse it instead of creating portals every time.
Switching registration level cascades portal-wide, which is why it must never run on a
shared portal. Delete the JSON file to start from a fresh portal.

    ..\\venv\\Scripts\\pytest -v -s 10_session_registration_test.py --env=dev

Results go to TestRail automatically (conftest, suites 7 + 8).
"""

import importlib.util
import json
import os
import re
import time
import uuid

import pytest
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

import admin_registration_flow as rf
import locators as L
import ui
import video_library_flow as vl
import webcast_flow as flow

_spec = importlib.util.spec_from_file_location(
    "admin_reg_suite", os.path.join(os.path.dirname(__file__), "09_admin_registration_test.py"))
adm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(adm)   # reuse its portal/session helpers; its tests are not collected here

STATE_FILE = os.path.join(os.path.dirname(__file__), "session_reg_state.json")
PORTAL_NAME = "Automated Session Reg Portal"
RUN_ID = uuid.uuid4().hex[:6]

S = {
    "portal_id": None, "org_id": None, "client_id": None, "attendee_url": None,
    "branding_api": None, "session_api": None, "attendees_api": None,
    "sessions": {},          # key -> {"id": ..., "title": ..., "admin_url": ...}
}


def _load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as fh:
            S.update(json.load(fh))


def _save_state():
    with open(STATE_FILE, "w", encoding="utf-8") as fh:
        json.dump(S, fh, indent=1)


# ----------------------- FIXTURES ------------------------

@pytest.fixture(autouse=True)
def _dev_only(request):
    if request.config.getoption("--env") == "prod":
        pytest.skip("Session-level registration switches portal-wide settings: dev only.")


def chrome(react_probe=False):
    """Chrome with the performance log on (network capture), like 09_.

    `react_probe` installs a stub React DevTools hook before any page script runs, so
    `window.__commits` counts React commits (used to measure re-render loops)."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    options = Options()
    if os.getenv("HEADLESS", "").lower() in ("1", "true", "yes"):
        options.add_argument("--headless=new")
    for arg in ("--window-size=1920,1080", "--disable-gpu", "--no-sandbox",
                "--disable-dev-shm-usage", "--disable-extensions", "--remote-allow-origins=*"):
        options.add_argument(arg)
    options.set_capability("goog:loggingPrefs", {"performance": "ALL", "browser": "ALL"})
    path = os.getenv("DRIVER")
    drv = (webdriver.Chrome(service=Service(path), options=options) if path and os.path.exists(path)
           else webdriver.Chrome(options=options))
    drv.implicitly_wait(2)
    if react_probe:
        drv.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": REACT_PROBE})
    return drv


REACT_PROBE = """
window.__commits = 0;
window.__REACT_DEVTOOLS_GLOBAL_HOOK__ = {
  supportsFiber: true, renderers: new Map(), isDisabled: false,
  inject(r) { const id = this.renderers.size + 1; this.renderers.set(id, r); return id; },
  onCommitFiberRoot() { window.__commits++; }, onCommitFiberUnmount() {}, onPostCommitFiberRoot() {},
  checkDCE() {}, onScheduleFiberRoot() {}, setStrictMode() {},
};
"""


@pytest.fixture(scope="module")
def driver():
    drv = chrome()
    yield drv
    drv.quit()


@pytest.fixture
def visitor():
    """A fresh attendee browser per test: no cookies, no grants."""
    drv = chrome(react_probe=True)
    yield drv
    drv.quit()


@pytest.fixture(scope="module")
def base_url(request, config):
    return (request.config.getoption("--base-url") or config["url_org"]).rstrip("/")


# ----------------------- HELPERS -------------------------

def api(driver, method, url, body=None):
    return vl.api(driver, method, url, json_body=body)


def branding(driver):
    res = api(driver, "GET", f"{S['branding_api']}/{S['portal_id']}")
    assert res["status"] == 200, f"branding GET {res}"
    return res["body"]


def level_url():
    root = S["branding_api"].rsplit("/branding", 1)[0]
    return f"{root}/org/{S['org_id']}/client/{S['client_id']}/branding/{S['portal_id']}/registration-level"


def set_level(driver, level):
    res = api(driver, "PUT", level_url(), {"registrationLevel": level})
    assert res["status"] in (200, 201, 204), f"registration-level {level}: {res}"
    return res


def rules_url(sid):
    return f"{S['session_api']}/session/{sid}/access-rules"


def get_rules(driver, sid):
    return api(driver, "GET", rules_url(sid))


def put_rules(driver, sid, **rules):
    body = {"sessionLevelRegistration": True, "registrationRequired": False, "loginRequired": False,
            "invited": False, "authType": "EMAIL_ONLY"}
    body.update(rules)
    return api(driver, "PUT", rules_url(sid), body)


# ----------------------- SETUP ---------------------------

def test_01_login(driver, base_url, config):
    _load_state()
    adm.test_01_login(driver, base_url, config)


def test_02_portal(driver, base_url, config):
    """Reuse the suite's portal, or create it once."""
    if S["portal_id"]:
        driver.get(f"{base_url}/{S['portal_id']}/usermanagement")
        time.sleep(6)
        if "/usermanagement" in driver.current_url:
            print(f"   Reusing portal {S['portal_id']}")
            adm.STATE["portal_id"] = S["portal_id"]
            return
        print(f"   Stored portal {S['portal_id']} is gone; creating a new one")
        S.update(portal_id=None, sessions={})
    adm._open_client_portals(driver, config)
    S["portal_id"] = adm._create_portal(driver, config, PORTAL_NAME)
    adm.STATE["portal_id"] = S["portal_id"]
    _save_state()


def test_03_endpoints(driver, base_url):
    vl.reset_network_log(driver)
    adm._open(driver, base_url)
    pid = S["portal_id"]
    for req in vl.requests(driver, f"/branding/{pid}", "GET"):
        if "/org/" not in req["url"]:
            S["branding_api"] = req["url"].split(f"/{pid}")[0]
    assert S["branding_api"], "branding endpoint not seen"
    b = branding(driver)
    S["org_id"], S["client_id"] = b.get("organizationId"), b.get("clientId")
    print(f"   branding_api={S['branding_api']} org={S['org_id']} client={S['client_id']} "
          f"level={b.get('registrationLevel')}")
    host = os.getenv("SESSION_PORTAL_HOST", "https://connectstudio-portal-dev.world-television.com")
    S["attendee_url"] = f"{host.rstrip('/')}/{S['portal_id']}"
    # the admin's own attendees-api base (session password, invitees)
    S["attendees_api"] = S["branding_api"].split("/branding/")[0] + "/atnd/api/v1"
    print(f"   attendee_url={S['attendee_url']}")
    _save_state()


def test_04_session_level(driver):
    if branding(driver).get("registrationLevel") != "SESSION":
        set_level(driver, "SESSION")
    assert branding(driver).get("registrationLevel") == "SESSION"


def test_04b_portal_open(driver):
    """A new portal has no open/close date, so the attendee side shows 'not open yet'.
    Set them the way the admin Home page Save does (multipart PUT, YYYY-MM-DD)."""
    import datetime
    url = (f"{S['branding_api'].split('/branding/')[0]}/homepage/api/v1/org/{S['org_id']}"
           f"/client/{S['client_id']}/portal/{S['portal_id']}")
    hp = api(driver, "GET", url)
    assert hp["status"] == 200, f"homepage GET {hp}"
    body = hp["body"]
    today = datetime.date.today()
    if body.get("date") and body.get("closingDate") and body["date"] <= str(today) <= body["closingDate"]:
        return
    data = {k: body.get(k) for k in ("homepageActive", "organizationId", "clientId", "eventName", "subTitle",
                                     "eventIntroduction", "homepageButton", "homepageButtonLink")}
    data.update(date=str(today - datetime.timedelta(days=7)), closingDate=str(today + datetime.timedelta(days=365)),
                homepageActive=bool(body.get("homepageActive")), subTitle=body.get("subTitle") or "",
                eventIntroduction=body.get("eventIntroduction") or "")
    res = vl.api(driver, "PUT", url, form={"data": json.dumps(data)})
    assert res["status"] in (200, 201), f"homepage PUT {res}"
    b = branding(driver)
    print(f"   portal open {data['date']} .. {data['closingDate']}; branding date={b.get('date')} close={b.get('closingDate')}")


SESSION_KEYS = {"A": "SR A email-only", "B": "SR B password-only", "C": "SR C open"}


def test_05_sessions(driver, base_url):
    """Three sessions: A (registration, EMAIL_ONLY), B (login, PASSWORD_ONLY), C (open)."""
    wait = WebDriverWait(driver, 30)
    for key, title in SESSION_KEYS.items():
        if key in S["sessions"]:
            continue
        driver.get(f"{base_url}/{S['portal_id']}/session")
        time.sleep(6)
        flow.create_webcast(driver, wait, title)
        flow.activate_and_open_manage(driver, wait, title)
        ui.find(driver, L.manage_tab("Webcast details"), timeout=60)
        time.sleep(3)
        url = driver.current_url
        ids = re.findall(r"[0-9a-f]{24}", url)
        sid = [i for i in ids if i != S["portal_id"]]
        S["sessions"][key] = {"title": title, "admin_url": url, "id": sid[-1] if sid else None}
        print(f"   session {key}: {S['sessions'][key]}")
        _save_state()
    # session-management base URL: seen when the Registration Access tab loads
    if not S["session_api"]:
        vl.reset_network_log(driver)
        driver.get(S["sessions"]["A"]["admin_url"])
        ui.find(driver, L.manage_tab("Registration Access"), timeout=60)
        time.sleep(3)
        ui.js_click(driver, driver.find_element(By.XPATH, L.manage_tab("Registration Access")))
        time.sleep(5)
        for req in vl.requests(driver, "/access-rules", "GET"):
            S["session_api"] = req["url"].split("/session/")[0]
        for req in vl.requests(driver, "/session/"):
            print("   seen:", req.get("method"), req["url"][:160])
        _save_state()
    print(f"   session_api={S['session_api']}")
    assert S["session_api"], "access-rules endpoint not seen"


# ======================= SCENARIOS =======================
#
# Every scenario sets up what it needs through the API and restores this baseline:
#   A  registration, EMAIL_ONLY, custom field Company
#   B  login, PASSWORD_ONLY, password B_PASSWORD
#   C  open (no access-rules record)

import registration_flow as pf   # attendee-portal form helpers (shared with 08_)

B_PASSWORD = "Sess1onPass!"
EMAIL_TEMPLATE = os.getenv("SESSION_REG_EMAIL", "qa-sessreg-{id}@example.com")
COMPANY = [{"label": "Company", "inputName": "company", "inputType": "text", "required": False}]
LOGIN_BLOCK = "//div[contains(@class,'login-required-container')]"   # not the generic block() layout
PORTAL_LEVEL_INFO = ("//div[contains(@class,'ant-alert')]"
                     "[contains(normalize-space(),'registers visitors once for the whole portal')]")


def sid(key):
    return S["sessions"][key]["id"]


def fields_url(s):
    return f"{S['session_api']}/session/{s}/additional-fields-multilanguage"


def baseline(driver):
    if branding(driver).get("registrationLevel") != "SESSION":
        set_level(driver, "SESSION")
    assert put_rules(driver, sid("A"), registrationRequired=True, authType="EMAIL_ONLY")["status"] == 200
    assert api(driver, "PUT", fields_url(sid("A")), {"en": COMPANY})["status"] == 200
    assert put_rules(driver, sid("B"), loginRequired=True, authType="PASSWORD_ONLY")["status"] == 200
    assert api(driver, "PUT", f"{S['attendees_api']}/session/{sid('B')}/password",
               {"password": B_PASSWORD})["status"] == 200
    api(driver, "DELETE", rules_url(sid("C")))


def open_session_tab(driver, key):
    driver.get(S["sessions"][key]["admin_url"])
    ui.find(driver, L.manage_tab("Registration Access"), timeout=60)
    time.sleep(3)
    ui.js_click(driver, driver.find_element(By.XPATH, L.manage_tab("Registration Access")))
    time.sleep(4)


def session_save(driver):
    vl.reset_network_log(driver)
    vl.dismiss_toast(driver)
    rf.record_toasts(driver)
    ui.js_click(driver, driver.find_element(By.XPATH, rf.SESSION_SAVE))
    return rf.wait_recorded_toast(driver, 20)


def portal(path=""):
    return f"{S['attendee_url']}{path}"


def token(v):
    c = v.get_cookie(f"{S['portal_id']}__access_token")
    return c["value"] if c else None


def lands(v, path, settle=12):
    """Open a portal path; return the URL the visitor ends up on."""
    v.get(portal(path))
    time.sleep(settle)
    return v.current_url


def can_watch(v, key):
    url = lands(v, f"/session/{sid(key)}?isNewSession=true")
    return not re.search(r"/(register|login)(\?|$)", url), url


def register(v, key, tag):
    v.get(portal(f"/session/{sid(key)}/register"))
    pf.wait_for_form(v, f"session {key} register page")
    email = pf.new_email(EMAIL_TEMPLATE, tag)
    pf.record_requests(v)
    pf.fill(v, email)
    pf.submit(v)
    state, detail = pf.outcome(v, "/register")
    return email, state, detail


@pytest.fixture(scope="module")
def ready(driver):
    """Scenario tests need the setup above; establish the baseline once."""
    if not S.get("session_api"):
        pytest.skip("setup tests did not complete")
    baseline(driver)
    return True


# ----------------------- ATTENDEE ------------------------

@pytest.mark.testrail(1374, suite=8)
def test_10_agenda_locks(driver, ready, visitor):
    """Locked sessions carry the lock; the open one does not (C1374)."""
    lands(visitor, "/session", 15)
    locked = visitor.execute_script("""
        return [...document.querySelectorAll('.locked-session-icon')].map(i => {
            let n = i;
            for (let k = 0; k < 12 && n; k++) {
                n = n.parentElement;
                if (n && /SR [ABC] /.test(n.innerText)) return n.innerText;
            }
            return null; });""")
    titles = sorted({re.search(r"SR [ABC]", t).group(0) for t in locked if t})
    print(f"   locked cards: {titles}")
    assert titles == ["SR A", "SR B"], f"lock icons on {titles}, expected A and B only"


@pytest.mark.testrail(1375, 1379, suite=8)
def test_11_register_email_only_session(driver, ready, visitor, tr):
    """Register for A: title + Company field, success, A opens, B stays locked."""
    visitor.get(portal(f"/session/{sid('A')}/register"))
    pf.wait_for_form(visitor, "session A register page")
    names = [e.get_attribute("name") for e in pf.form(visitor).find_elements(By.CSS_SELECTOR, "input[name]")
             if e.is_displayed()]
    tr.check(1375, {"firstName", "lastName", "email", "company"} <= set(names), f"inputs {names}")
    tr.check(1375, bool(visitor.find_elements(By.CSS_SELECTOR, pf.SESSION_TITLE_CSS)), "no session title")
    email, state, detail = register(visitor, "A", "a")
    tr.check(1379, state == "success", f"registration {state}: {detail}")
    ok, url = can_watch(visitor, "A")
    tr.check(1379, ok, f"after registering, A redirected to {url}")
    ok_b, url_b = can_watch(visitor, "B")
    tr.check(1379, not ok_b, f"B (not registered) opened without login: {url_b}")
    tr.done()


@pytest.mark.testrail(1385, 1405, suite=8)
def test_12_custom_page_keeps_session_grant(driver, ready, visitor):
    """SP1 / CONST-2356: a custom page must not replace the visitor's token."""
    email, state, detail = register(visitor, "A", "sp1")
    assert state == "success", f"precondition: registration {state}: {detail}"
    ok, url = can_watch(visitor, "A")
    assert ok, f"precondition: A not open after registering ({url})"
    before = token(visitor)
    lands(visitor, "/custom-page/000000000000000000000000", 10)
    after = token(visitor)
    ok_after, url_after = can_watch(visitor, "A")
    print(f"   token changed: {before != after}; A after custom page -> {url_after}")
    assert before == after and ok_after, (
        f"SP1: opening a custom page replaced the access token (changed={before != after}) "
        f"and session A now lands on {url_after}")


@pytest.mark.testrail(1375, 1406, suite=8)
def test_13_register_page_render_loop(driver, ready):
    """SP2 / CONST-2357: while the field request is pending the page must not re-render in a loop."""
    put_rules(driver, sid("C"), registrationRequired=True, authType="EMAIL_ONLY")   # no fields saved
    v = chrome(react_probe=True)
    try:
        v.execute_cdp_cmd("Fetch.enable", {"patterns": [{"urlPattern": "*additional-fields?*"}]})  # never answered
        v.get(portal(f"/session/{sid('C')}/register"))
        time.sleep(8)
        c1 = v.execute_script("return window.__commits")
        time.sleep(5)
        c2 = v.execute_script("return window.__commits")
        print(f"   React commits while fields pending: {c1} -> {c2} (+{c2 - c1} in 5 s)")
        assert c2 - c1 < 20, f"SP2: {c2 - c1} React commits in 5 s while the field request is pending (loop)"
    finally:
        v.quit()
        api(driver, "DELETE", rules_url(sid("C")))


@pytest.mark.testrail(1387, suite=8)
def test_14_portal_pages_closed(driver, ready, visitor, tr):
    for page in ("registration", "login"):
        url = lands(visitor, f"/{page}", 10)
        tr.check(1387, f"/{page}" not in url, f"/{page} on a SESSION portal stayed on {url}")
    tr.done()


# ----------------------- ADMIN ---------------------------

@pytest.mark.testrail(1358, 1353, 1394)
def test_20_level_round_trip_flag(driver, ready, tr):
    """SA1 / CONST-2345: after SESSION->PORTAL->SESSION the admin must not show an open session as gated."""
    try:
        set_level(driver, "PORTAL")
        set_level(driver, "SESSION")
        rules = (get_rules(driver, sid("A"))["body"] or {}).get("accessRules") or {}
        print(f"   A after round trip: {rules}")
        v = chrome()
        try:
            open_now, url = can_watch(v, "A")
        finally:
            v.quit()
        print(f"   anonymous visitor on A -> {url} (open={open_now})")
        open_session_tab(driver, "A")
        shown_on = rf.is_on(driver, rf.REG_BLOCK)
        print(f"   admin shows Registration ON: {shown_on}")
        tr.check(1358, not (rules.get("sessionLevelRegistration") is False and shown_on),
                 f"SA1: backend flag sessionLevelRegistration=false (visitor open={open_now}), "
                 f"but the admin shows Registration ON")
        for case_id in (1353, 1394):
            tr.check(case_id, not (open_now and shown_on),
                     f"SA1: session A is open to anonymous visitors ({url}) while the admin shows it gated")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1357, 1399)
def test_21_all_off_keeps_rules(driver, ready, tr):
    """SA6 / CONST-2351: turning everything off should keep the stored rules (contract 2.2)."""
    try:
        put_rules(driver, sid("C"), sessionLevelRegistration=False, registrationRequired=True,
                  authType="EMAIL_AND_PASSWORD")
        kept = (get_rules(driver, sid("C"))["body"] or {}).get("accessRules")
        print(f"   backend with sessionLevelRegistration=false keeps: {kept}")
        tr.check(1357, bool(kept) and kept.get("authType") == "EMAIL_AND_PASSWORD",
                 f"backend did not keep rules with sessionLevelRegistration=false: {kept}")
        put_rules(driver, sid("C"), registrationRequired=True, authType="EMAIL_AND_PASSWORD")
        open_session_tab(driver, "C")
        rf.set_registration(driver, False)
        session_save(driver)
        deletes = rf.wait_requests(driver, "/access-rules", "DELETE", timeout=10)
        after = (get_rules(driver, sid("C"))["body"] or {}).get("accessRules")
        print(f"   UI sent DELETE={bool(deletes)}; rules after: {after}")
        for case_id in (1357, 1399):
            tr.check(case_id, not deletes and after,
                     f"SA6: the UI sent DELETE access-rules; the stored rules are gone ({after})")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1356, 1395)
def test_22_failed_field_load_then_save(driver, ready, tr):
    """SA2 / CONST-2346: a failed field read must not let Save wipe the custom fields."""
    try:
        vl.block_urls(driver, ["*additional-fields?*"])
        open_session_tab(driver, "A")
        print(f"   fields shown with the read blocked: {rf.labels(driver)}")
        sw = driver.find_elements(By.XPATH, f"{LOGIN_BLOCK}//label[contains(@class,'switch')]")
        if sw:
            ui.js_click(driver, sw[0])
            time.sleep(1)
        save_enabled = driver.find_element(By.XPATH, rf.SESSION_SAVE).is_enabled()
        toast = session_save(driver) if save_enabled else None
        vl.block_urls(driver, [])
        saved = api(driver, "GET", f"{S['session_api']}/session/{sid('A')}/additional-fields?language=en")
        body = saved["body"]
        names = [f.get("inputName") for f in body] if isinstance(body, list) else body
        print(f"   save enabled={save_enabled} toast={toast!r}; fields now: {names}")
        for case_id in (1356, 1395):
            tr.check(case_id, isinstance(names, list) and "company" in names,
                     f"SA2: after Save with the field read failing, the session's fields are {names} (Company lost)")
    finally:
        vl.block_urls(driver, [])
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1356, 1396)
def test_23_password_only_without_password(driver, ready, tr):
    """SA5 / CONST-2347: Password-only must not save without any password."""
    try:
        open_session_tab(driver, "C")
        if not rf.is_on(driver, LOGIN_BLOCK):
            ui.js_click(driver, driver.find_element(By.XPATH, f"{LOGIN_BLOCK}//label[contains(@class,'switch')]"))
            time.sleep(2)
        box = driver.find_element(By.XPATH, "//span[normalize-space()='Login via Single Password']"
                                            "/preceding-sibling::label//input")
        ui.js_click(driver, box)
        time.sleep(2)
        save_enabled = driver.find_element(By.XPATH, rf.SESSION_SAVE).is_enabled()
        toast = session_save(driver) if save_enabled else None
        time.sleep(3)
        rules = (get_rules(driver, sid("C"))["body"] or {}).get("accessRules") or {}
        pw_puts = vl.requests(driver, f"/session/{sid('C')}/password", "PUT")
        print(f"   save enabled={save_enabled} toast={toast!r} rules={rules} password PUTs={len(pw_puts)}")
        for case_id in (1356, 1396):
            tr.check(case_id, not (rules.get("authType") == "PASSWORD_ONLY" and not pw_puts),
                     f"SA5: session saved as PASSWORD_ONLY with no password ever set (toast {toast!r})")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1353, 1398)
def test_24_portal_save_then_session_tab(driver, base_url, ready, tr):
    """SA4 / CONST-2349: after a portal save moves the portal to PORTAL, the session tab must say so."""
    try:
        for k in ("A", "B"):
            api(driver, "DELETE", rules_url(sid(k)))
        adm._open(driver, base_url)
        if not rf.is_on(driver, rf.REG_BLOCK):
            rf.set_registration(driver, True)
        ui.js_click(driver, driver.find_element(By.XPATH, rf.SAVE_NEXT))
        time.sleep(8)
        level = branding(driver).get("registrationLevel")
        print(f"   backend level after the portal save: {level}")
        rf.spa_push(driver, f"/{S['portal_id']}/session/{sid('C')}?isNewSession=true")
        ui.find(driver, L.manage_tab("Registration Access"), timeout=60)
        time.sleep(3)
        ui.js_click(driver, driver.find_element(By.XPATH, L.manage_tab("Registration Access")))
        time.sleep(4)
        info = vl.visible(driver.find_elements(By.XPATH, PORTAL_LEVEL_INFO))
        session_ui = ui.exists(driver, rf.REG_BLOCK)
        print(f"   session tab (no reload): portal-level info={bool(info)} session controls={session_ui}")
        for case_id in (1353, 1398):
            tr.check(case_id, not (level == "PORTAL" and session_ui and not info),
                     "SA4: backend moved the portal to PORTAL, but the session tab (no reload) still shows "
                     "session-level controls; saving there flips the portal back without a warning")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1355)
def test_25_edit_session_invitee(driver, ready, tr):
    """Session invitee edit saves (regression check; CONST-2350 was withdrawn: the admin polyfills
    String.prototype.toLower in custom/prototypes/StringPrototype.js)."""
    c = sid("C")
    email = f"qa-sessreg-inv-{RUN_ID}@example.com"
    try:
        put_rules(driver, c, invited=True, loginRequired=True, authType="EMAIL_ONLY")
        add = api(driver, "POST", f"{S['attendees_api']}/session/{c}/invitees",
                  [{"firstName": "Qa", "lastName": "Invitee", "email": email, "sessionId": c}])
        assert add["status"] in (200, 201), f"precondition: adding an invitee failed {add}"
        open_session_tab(driver, "C")
        ui.js_click(driver, driver.find_element(By.XPATH, rf.tab("Invitees")))
        time.sleep(5)
        driver.get_log("browser")   # drain
        edit = WebDriverWait(driver, 20).until(lambda d: d.find_elements(
            By.CSS_SELECTOR, ".invitee-list-table-container button.antd-icon-button") or False)
        ui.js_click(driver, edit[0])
        box = WebDriverWait(driver, 10).until(EC.visibility_of_element_located((By.NAME, "firstName")))
        from selenium.webdriver.common.keys import Keys
        box.send_keys(Keys.CONTROL, "a")   # clear() bypasses React's onChange
        box.send_keys("QaEdited")
        ui.js_click(driver, driver.find_element(By.CSS_SELECTOR, "button.connect-studio-small-save-button"))
        time.sleep(5)
        errors = [e["message"] for e in driver.get_log("browser") if "toLower" in e["message"]]
        users = api(driver, "GET", f"{S['attendees_api']}/session/{c}/users")["body"]
        rows = users if isinstance(users, list) else (users or {}).get("data") or []
        names = [u.get("firstName") for u in rows if isinstance(u, dict) and u.get("email") == email]
        print(f"   console toLower errors: {errors[:1]}; invitee firstName now: {names}")
        tr.check(1355, not errors, f"editing an invitee threw: {errors[:1]}")
        tr.check(1355, names == ["QaEdited"], f"invitee not updated (firstName {names})")
    finally:
        api(driver, "DELETE", f"{S['attendees_api']}/session/{c}/invitees/all?status=all")
        baseline(driver)
    tr.done()


def test_99_restore_baseline(driver, ready):
    baseline(driver)
    _save_state()
