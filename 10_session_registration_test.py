"""Session-level registration end to end: admin + attendee portal (dev only).

Feature: wtv.sharestudio2.0 PR #980 + wtv.sharestudio-portal PR #1104 (Jira epic CONST-2308).
Defects: SESSION_REGISTRATION_DEFECTS.md (SA1-SA12, SP1-SP10 = CONST-2345..2366, + CONST-2332).
Process: .claude/skills/feature-qa/SKILL.md.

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
from selenium.webdriver.common.keys import Keys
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
    if os.getenv("SLOW_DEV"):
        # 8 Dec 2026: dev admin served its scripts at ~5-10 KB/s, so the first page load took minutes.
        # SLOW_DEV=1 lets a load run for up to 15 minutes (the scripts are cached after that).
        drv.command_executor.client_config.timeout = 900
        drv.set_page_load_timeout(900)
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
    """Admin login (same steps as 09_ test_01), with waits that survive a slow dev (SLOW_DEV=1)."""
    _load_state()
    patience = 900 if os.getenv("SLOW_DEV") else 60
    driver.get(base_url)
    vl.wait(driver, patience).until(EC.presence_of_element_located((By.ID, "email"))).send_keys(config["email_org"])
    driver.find_element(By.ID, "password").send_keys(config["password_org"])
    driver.find_element(By.CLASS_NAME, "login-button").click()
    try:
        title = vl.wait(driver, patience).until(EC.presence_of_element_located((By.CLASS_NAME, "header-title"))).text
    except TimeoutException:
        pytest.fail(f"Login failed. {vl.dump(driver, 'sessreg_login')}")
    assert "Welcome" in title


def test_02_portal(driver, base_url, config):
    """Reuse the suite's portal, or create it once."""
    if S["portal_id"]:
        driver.get(f"{base_url}/{S['portal_id']}/usermanagement")
        time.sleep(6)
        if "/usermanagement" in driver.current_url:
            print(f"   Reusing portal {S['portal_id']}")
            adm.STATE["portal_id"] = S["portal_id"]
            return
        # A slow network or a failed login also lands here, so never replace the suite's portal
        # automatically (8 Dec 2026: a timed-out login nearly created a second portal).
        pytest.fail(f"Could not open the stored portal {S['portal_id']} (now on {driver.current_url}). "
                    "Check the login and the network. If the portal really is gone, clear portal_id and "
                    "sessions in session_reg_state.json to create a new one.")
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
# Since admin PR #981 / portal 990e098c (8 Dec 2026):
#  - the two no-registration types are portal-only: a session refuses them (400) and its tab hides them;
#  - session registration never adds a password field; an admin who wants the visitor to choose one
#    adds a password field to the session's registration form.
NO_REG_TYPES = {"PASSWORD_ONLY_WITHOUT_REGISTRATION": "Single Password and Email (no registration",
                "OPEN_PORTAL_PASSWORD_ONLY": "Password only (no email"}
PASSWORD_FIELD = {"label": "Password", "inputName": "password", "inputType": "password", "required": True}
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
    api(driver, "PUT", fields_url(sid("C")), {"en": []})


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
    put_rules(driver, sid("C"), registrationRequired=True, authType="EMAIL_ONLY")
    # Since ~10 Dec the rules carry registrationInputForLanguage inline; an inline list (even [])
    # means the portal never requests the fields, so clear the map to force the fetch path.
    api(driver, "PUT", fields_url(sid("C")), {})
    v = chrome(react_probe=True)
    try:
        v.execute_cdp_cmd("Fetch.enable", {"patterns": [{"urlPattern": "*additional-fields?*"}]})  # never answered
        v.get(portal(f"/session/{sid('C')}/register"))
        time.sleep(8)
        c1 = v.execute_script("return window.__commits")
        time.sleep(5)
        c2 = v.execute_script("return window.__commits")
        held = [json.loads(e["message"])["message"]["params"]["request"]["url"] for e in v.get_log("performance")
                if '"Network.requestWillBeSent"' in e["message"] and "additional-fields?" in e["message"]]
        print(f"   field requests held: {len(held)}; React commits while pending: {c1} -> {c2} (+{c2 - c1} in 5 s)")
        if not held:
            pytest.skip("Blocked: the portal took the fields from the inline access rules, so no field request "
                        "was pending; the loop path was not exercised")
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
    """SA4 / CONST-2349 (updated 8 Dec, admin PR #981): at Each Session the portal Registration Access
    page writes nothing ('Next', no access-rules/branding PUT), so it can no longer flip the portal back
    to PORTAL; the session tab keeps its session controls."""
    try:
        adm._open(driver, base_url)
        level_ui = rf.selected_level(driver)
        reg_shown = ui.exists(driver, rf.REG_BLOCK)
        nxt = ui.exists(driver, rf.NEXT)
        print(f"   portal page at SESSION: radio={level_ui} registration section={reg_shown} Next button={nxt}")
        tr.check(1398, level_ui == "SESSION", f"Access Level radio shows {level_ui}, backend is SESSION")
        tr.check(1398, not reg_shown, "portal Registration section shown at Each Session (stale portal settings)")
        vl.reset_network_log(driver)
        if nxt:
            ui.js_click(driver, driver.find_element(By.XPATH, rf.NEXT))
        elif ui.exists(driver, rf.SAVE_NEXT):
            ui.js_click(driver, driver.find_element(By.XPATH, rf.SAVE_NEXT))
        time.sleep(8)
        writes = [r["url"] for r in vl.requests(driver, "/branding", "PUT") + vl.requests(driver, "/access-rules", "PUT")]
        level = branding(driver).get("registrationLevel")
        print(f"   after Next: writes={writes} backend level={level}")
        for case_id in (1353, 1398):
            tr.check(case_id, level == "SESSION",
                     f"SA4: the portal page's button moved the portal to {level} (writes {writes})")
        tr.check(1398, not writes, f"the portal page wrote settings at Each Session: {writes}")
        rf.spa_push(driver, f"/{S['portal_id']}/session/{sid('C')}?isNewSession=true")
        ui.find(driver, L.manage_tab("Registration Access"), timeout=60)
        time.sleep(3)
        ui.js_click(driver, driver.find_element(By.XPATH, L.manage_tab("Registration Access")))
        time.sleep(4)
        info = vl.visible(driver.find_elements(By.XPATH, PORTAL_LEVEL_INFO))
        print(f"   session tab (no reload): portal-level info={bool(info)} session switch on="
              f"{ui.exists(driver, rf.SESSION_LEVEL_BLOCK) and rf.is_on(driver, rf.SESSION_LEVEL_BLOCK)}")
        tr.check(1353, not info, "session tab shows the portal-level notice while the portal is at SESSION")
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


# ================= GAP CASES (added 2 Dec 2026) =================
#
# C1394-C1412 came from the Jira/TestRail audit (SESSION_REGISTRATION_JIRA_AUDIT.md).
# Scratch session C is reconfigured per test and restored by baseline().

def claims(v):
    """Decoded payload of the visitor's access token ({} when there is none)."""
    import base64
    t = token(v)
    if not t or t.count(".") != 2:
        return {}
    part = t.split(".")[1]
    part += "=" * (-len(part) % 4)
    try:
        return json.loads(base64.urlsafe_b64decode(part))
    except ValueError:
        return {}


def visitor_api(v, url):
    """GET `url` with the visitor's own bearer token; returns the HTTP status."""
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token(v)}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return res.status
    except urllib.error.HTTPError as err:
        return err.code


def responses(v, fragment):
    """(method-less) [(status, url)] of responses seen since the last call, from the perf log."""
    out = []
    for entry in v.get_log("performance"):
        msg = json.loads(entry["message"])["message"]
        if msg["method"] == "Network.responseReceived" and fragment in msg["params"]["response"]["url"]:
            out.append((msg["params"]["response"]["status"], msg["params"]["response"]["url"]))
    return out


def page_message(v):
    """Visible toast (SweetAlert / Toastify) and session-access notice texts on the attendee page."""
    return v.execute_script(
        "return Array.from(document.querySelectorAll('.swal2-popup, .session-access-notice, .Toastify__toast'))"
        r".map(e => e.textContent.replace(/[×\s]+/g, ' ').replace(/OK ?No ?Cancel/, '').trim())"
        ".filter(Boolean).join(' | ');") or ""


def wait_message(v, timeout=12):
    """Every distinct message seen during `timeout` seconds (a toast can come and go)."""
    seen, end = [], time.time() + timeout
    while time.time() < end:
        text = page_message(v)
        if text and text not in seen:
            seen.append(text)
        time.sleep(0.25)
    return " | ".join(seen)


def wait_email_form(v, what, timeout=40):
    """Login / forgot / reset pages have no firstName field (pf.wait_for_form waits for one)."""
    try:
        WebDriverWait(v, timeout).until(lambda d: d.find_elements(By.CSS_SELECTOR, "form input[name='email']"))
    except TimeoutException:
        pf.fail(v, f"{what}: form never rendered (url now {v.current_url})")


def session_login(v, key, email, password):
    """Fill and submit a session login page; return (url after, message shown)."""
    v.get(portal(f"/session/{sid(key)}/login"))
    wait_email_form(v, f"session {key} login page")
    for name, value in (("email", email), ("password", password)):
        boxes = v.find_elements(By.NAME, name)
        if boxes:
            pf.set_text(boxes[0], value)
    responses(v, "/login")   # drain
    pf.submit(v)
    message = wait_message(v, 10)
    time.sleep(3)
    return v.current_url, message


@pytest.mark.testrail(1407, suite=8)
def test_15_grant_scoped_to_session(driver, ready, visitor, tr):
    """C1407 / CONST-2326: a grant for A must not open gated session B, in the UI or the API."""
    email, state, detail = register(visitor, "A", "scope")
    assert state == "success", f"precondition: registration for A {state}: {detail}"
    ok_a, url_a = can_watch(visitor, "A")
    assert ok_a, f"precondition: A not open after registering ({url_a})"
    ok_b, url_b = can_watch(visitor, "B")
    grants = claims(visitor).get("sessionGrants") or {}
    st_a = visitor_api(visitor, f"{S['session_api']}/session/{sid('A')}")
    st_b = visitor_api(visitor, f"{S['session_api']}/session/{sid('B')}")
    print(f"   grants={list(grants)}; B lands on {url_b}; API A={st_a} B={st_b}")
    tr.check(1407, not ok_b, f"a grant for A opened gated session B ({url_b})")
    tr.check(1407, st_b == 403, f"GET session B with A's token returned {st_b}, expected 403")
    tr.check(1407, st_a == 200, f"GET session A with A's token returned {st_a}, expected 200")
    tr.check(1407, sid("B") not in grants, f"token carries a grant for B: {grants}")
    tr.done()


@pytest.mark.testrail(1408, suite=8)
def test_16_session_password_login(driver, ready, visitor, tr):
    """C1408 (updated 8 Dec): session B (PASSWORD_ONLY) - a registered visitor logs in with email + the
    shared session password; a wrong password is refused and gated session A stays locked.
    (The no-registration types that needed no registration are portal-only since admin PR #981.)"""
    b = sid("B")
    try:
        assert put_rules(driver, b, registrationRequired=True, loginRequired=True,
                         authType="PASSWORD_ONLY")["status"] == 200
        email, state, detail = register(visitor, "B", "pwlogin")
        assert state == "success", f"precondition: registration on B {state}: {detail}"
        fresh(visitor)
        open0, url0 = can_watch(visitor, "B")
        tr.check(1408, not open0, f"B opened without logging in ({url0})")
        url_bad, msg_bad = session_login(visitor, "B", email, "wrong-" + B_PASSWORD)
        print(f"   wrong password -> {url_bad} message={msg_bad!r}")
        tr.check(1408, "/login" in url_bad, f"wrong password left the login page ({url_bad})")
        tr.check(1408, bool(msg_bad), "no error shown for a wrong password")
        url_ok, msg_ok = session_login(visitor, "B", email, B_PASSWORD)
        print(f"   right password -> {url_ok} message={msg_ok!r}")
        ok_b, url_b = can_watch(visitor, "B")
        ok_a, url_a = can_watch(visitor, "A")
        tr.check(1408, ok_b, f"right password did not open B ({url_b}; message {msg_ok!r})")
        tr.check(1408, not ok_a, f"B's password opened gated session A ({url_a})")
    finally:
        baseline(driver)
    tr.done()


def no_reg_type_refused(driver, tr, case_id, auth, invited=False):
    """The backend refuses `auth` for a session, and the session tab (login on) doesn't offer it."""
    c = sid("C")
    res = put_rules(driver, c, loginRequired=True, invited=invited, authType=auth)
    body = res.get("body")
    msg = body.get("message") if isinstance(body, dict) else body
    print(f"   {auth} (invited={invited}) on a session: API {res['status']} {msg!r}")
    tr.check(case_id, res["status"] == 400, f"the backend accepted {auth} for a session (API {res['status']})")
    assert put_rules(driver, c, loginRequired=True, invited=invited,
                     authType="EMAIL_AND_PASSWORD")["status"] == 200, "precondition: login rules on C"
    open_session_tab(driver, "C")
    text = driver.find_element(By.TAG_NAME, "body").text.lower()
    offered = NO_REG_TYPES[auth].lower() in text
    print(f"   session tab offers {auth}: {offered}")
    tr.check(case_id, not offered, f"the session Registration Access tab still offers {auth}")


@pytest.mark.testrail(1380, suite=8)
def test_17_email_and_password_optional_password(driver, ready, visitor, tr):
    """C1380 (updated 8 Dec, portal 990e098c): EMAIL_AND_PASSWORD session registration shows NO password
    field; registering without one succeeds and the backend generates and mails it (contract 2.2)."""
    c = sid("C")
    try:
        assert put_rules(driver, c, registrationRequired=True, loginRequired=True,
                         authType="EMAIL_AND_PASSWORD")["status"] == 200
        visitor.get(portal(f"/session/{c}/register"))
        pf.wait_for_form(visitor, "session C register page")
        has_pw = bool(visitor.find_elements(By.CSS_SELECTOR, "form input[type='password']"))
        email = pf.new_email(EMAIL_TEMPLATE, "nopw")
        pf.record_requests(visitor)
        pf.fill(visitor, email)
        pf.submit(visitor)
        state, detail = pf.outcome(visitor, "/register")
        sent = [r["body"].get("password") for r in pf.requests(visitor, "/register") if isinstance(r["body"], dict)]
        print(f"   password field shown={has_pw}; register: {state} {detail}; password sent={sent}")
        tr.check(1380, not has_pw, "EMAIL_AND_PASSWORD register form still shows a password field")
        tr.check(1380, not any(sent), f"a password was sent with the registration: {sent}")
        tr.check(1380, state == "success", f"registration without a password: {state} ({detail})")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1409, suite=8)
def test_18_forgot_reset_password_messages(driver, ready, visitor, tr):
    """C1409 / CONST-2362: session reset-password and forgot-password must confirm success."""
    c = sid("C")
    password, new_password = "Automation1!", "Automation2!"
    try:
        assert put_rules(driver, c, registrationRequired=True, loginRequired=True,
                         authType="EMAIL_AND_PASSWORD")["status"] == 200
        # Since 990e098c the visitor only picks a password when the admin adds a password field.
        assert api(driver, "PUT", fields_url(c), {"en": [PASSWORD_FIELD]})["status"] == 200
        visitor.get(portal(f"/session/{c}/register"))
        pf.wait_for_form(visitor, "session C register page")
        email = pf.new_email(EMAIL_TEMPLATE, "reset")
        pf.fill(visitor, email, values={"password": password})
        pf.submit(visitor)
        state, detail = pf.outcome(visitor, "/register")
        assert state == "success", f"precondition: registration {state}: {detail}"

        # reset first: it needs the current password, which forgot-password would replace
        visitor.delete_all_cookies()
        visitor.get(portal(f"/session/{c}/reset-password"))
        wait_email_form(visitor, "session C reset-password page")
        pf.set_text(visitor.find_element(By.NAME, "email"), email)
        boxes = visitor.find_elements(By.CSS_SELECTOR, "form input[type='password']")
        for i, box in enumerate(boxes):
            pf.set_text(box, password if i == 0 else new_password)
        responses(visitor, "/reset-password")
        ui.js_click(visitor, pf.form(visitor).find_element(By.XPATH, ".//button[@type='submit']"))
        msg_reset = wait_message(visitor, 10)
        time.sleep(2)
        st_reset = responses(visitor, "/reset-password")
        print(f"   reset: {len(boxes)} password boxes; API {st_reset}; message={msg_reset!r}; now {visitor.current_url}")
        assert any(s < 300 for s, _ in st_reset), f"precondition: reset-password API {st_reset}"
        tr.check(1409, "changed" in msg_reset.lower(),
                 f"reset-password succeeded (API {st_reset[-1][0]}) but showed {msg_reset!r}, not 'Your password has been changed'")

        visitor.get(portal(f"/session/{c}/forgot-password"))
        wait_email_form(visitor, "session C forgot-password page")
        pf.set_text(visitor.find_element(By.NAME, "email"), email)
        responses(visitor, "/forgot-password")
        ui.js_click(visitor, pf.form(visitor).find_element(By.XPATH, ".//button[@type='submit']"))
        msg_forgot = wait_message(visitor, 10)
        time.sleep(2)
        st_forgot = responses(visitor, "/forgot-password")
        print(f"   forgot: API {st_forgot}; message={msg_forgot!r}; now {visitor.current_url}")
        assert any(s < 300 for s, _ in st_forgot), f"precondition: forgot-password API {st_forgot}"
        tr.check(1409, "emailed" in msg_forgot.lower(),
                 f"forgot-password succeeded (API {st_forgot[-1][0]}) but showed {msg_forgot!r}, "
                 "not 'A new password has been emailed to you'")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1410, suite=8)
def test_19_failed_refresh_keeps_visitor_id(driver, ready, visitor, tr):
    """C1410 / CONST-2364: a failed token refresh on a session access page must keep the visitor id."""
    def attempt(tag, corrupt):
        visitor.delete_all_cookies()
        visitor.get(portal(f"/session/{sid('A')}/register"))
        pf.wait_for_form(visitor, "session A register page")
        before = claims(visitor).get("userSessionId")
        if corrupt:
            names = {c["name"]: c for c in visitor.get_cookies()}
            for suffix, bad in (("__access_token", "eyJhbGciOiJIUzI1NiJ9.e30.invalid"),
                                ("__refresh_token", "corrupt")):
                cookie = names.get(f"{S['portal_id']}{suffix}")
                assert cookie, f"precondition: cookie {suffix} missing"
                visitor.add_cookie({"name": cookie["name"], "value": bad, "path": cookie.get("path", "/")})
        pf.fill(visitor, pf.new_email(EMAIL_TEMPLATE, tag))
        pf.submit(visitor)
        time.sleep(12)
        after = claims(visitor).get("userSessionId")
        print(f"   {tag}: visitor id before={before} after={after}; now {visitor.current_url}")
        return before, after

    # control: does a normal registration keep the visitor id? If not, the check can't tell.
    c_before, c_after = attempt("refresh-control", corrupt=False)
    if not c_before or c_after != c_before:
        pytest.skip(f"Blocked: a normal registration already changes the visitor id "
                    f"({c_before} -> {c_after}), so a failed refresh can't be measured this way")
    before, after = attempt("refresh", corrupt=True)
    tr.check(1410, before and after == before,
             f"register: after a failed refresh the visitor id changed ({before} -> {after}); "
             "a normal registration keeps it")
    tr.done()


@pytest.mark.testrail(1412, suite=8)
def test_19b_no_redirect_loop_two_tabs(driver, ready, visitor, tr):
    """C1412 / CONST-2359: a second tab taking another session grant must not make tab 1 bounce."""
    try:
        assert put_rules(driver, sid("C"), registrationRequired=True, authType="EMAIL_ONLY")["status"] == 200
        email, state, detail = register(visitor, "A", "tab1")
        assert state == "success", f"precondition: registration for A {state}: {detail}"
        tab1 = visitor.current_window_handle
        visitor.switch_to.new_window("tab")
        _, state_c, detail_c = register(visitor, "C", "tab2")
        assert state_c == "success", f"precondition: registration for C {state_c}: {detail_c}"
        visitor.switch_to.window(tab1)
        visitor.get(portal(f"/session/{sid('A')}?isNewSession=true"))
        seen, end = [visitor.current_url], time.time() + 25
        while time.time() < end:
            url = visitor.current_url
            if url != seen[-1]:
                seen.append(url)
            time.sleep(0.3)
        bounces = sum(1 for u in seen if "/register" in u)
        print(f"   tab 1 URLs over 25 s: {seen}")
        tr.check(1412, len(seen) <= 3 and bounces <= 1,
                 f"tab 1 kept navigating ({len(seen)} URLs, {bounces} visits to the access page): {seen[:6]}")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1397)
def test_26_level_switch_refreshes_settings(driver, base_url, ready, tr):
    """C1397 / CONST-2348 (updated 8 Dec, admin PR #981): after switching Whole Portal -> Each Session
    the page must not keep (or re-save) the portal settings the backend just turned off."""
    try:
        for k in ("A", "B"):
            api(driver, "DELETE", rules_url(sid(k)))
        set_level(driver, "PORTAL")
        adm._open(driver, base_url)
        if not rf.is_on(driver, rf.REG_BLOCK):
            rf.set_registration(driver, True)
            adm._save_next(driver)
            adm._open(driver, base_url)
        assert branding(driver).get("registrationLevel") == "PORTAL", "precondition: portal not at PORTAL level"
        vl.dismiss_toast(driver)
        rf.click_level(driver, "SESSION")
        dialog = rf.confirm_dialog(driver)
        print(f"   dialog: {dialog}")
        rf.confirm_click(driver, "Switch to session level")
        time.sleep(5)
        b = branding(driver)
        backend_reg = bool((b.get("portalAccessRules") or {}).get("registrationRequired"))
        ui_reg = ui.exists(driver, rf.REG_BLOCK) and rf.is_on(driver, rf.REG_BLOCK)
        print(f"   after the switch (no reload): backend level={b.get('registrationLevel')} "
              f"registrationRequired={backend_reg}; radio={rf.selected_level(driver)}; page shows Registration ON={ui_reg}")
        tr.check(1397, rf.selected_level(driver) == "SESSION", f"radio shows {rf.selected_level(driver)} after the switch")
        tr.check(1397, not (ui_reg and not backend_reg),
                 "SA3: the backend turned portal registration off, but the page still shows it ON")
        btn = rf.NEXT if ui.exists(driver, rf.NEXT) else rf.SAVE_NEXT
        ui.js_click(driver, driver.find_element(By.XPATH, btn))
        time.sleep(8)
        level = branding(driver).get("registrationLevel")
        print(f"   page button after the switch, no reload -> level {level}")
        tr.check(1397, level == "SESSION",
                 f"SA3: the page button after the switch re-sent the stale settings; the portal is back at {level}")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1400)
def test_27_session_load_error_message(driver, ready, tr):
    """C1400 / CONST-2353: a failed access-rules load must not leave Save enabled with a wrong message."""
    try:
        vl.block_urls(driver, ["*access-rules*"])
        open_session_tab(driver, "A")
        alerts = [e.text.strip() for e in driver.find_elements(By.CSS_SELECTOR, ".ant-alert")
                  if e.is_displayed() and e.text.strip()]
        save = driver.find_elements(By.XPATH, rf.SESSION_SAVE)
        save_enabled = bool(save) and save[0].is_enabled()
        toast = session_save(driver) if save_enabled else None
        print(f"   load blocked: alerts={alerts} save enabled={save_enabled} toast={toast!r}")
        tr.check(1400, not save_enabled or any("load" in a.lower() or "error" in a.lower() for a in alerts),
                 f"SA8: the rules failed to load, yet Save is enabled with no load error (alerts {alerts})")
        tr.check(1400, "another session" not in (toast or "").lower(),
                 f"SA8: Save after a failed load says {toast!r}")
    finally:
        vl.block_urls(driver, [])
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1401)
def test_28_session_users_list(driver, ready, tr):
    """C1401 / CONST-2355: the admin should list the session's registered users."""
    users = api(driver, "GET", f"{S['attendees_api']}/session/{sid('A')}/users")["body"]
    rows = users if isinstance(users, list) else (users or {}).get("data") or []
    emails = [u.get("email") for u in rows if isinstance(u, dict) and u.get("email")]
    assert emails, f"precondition: session A has no registered users ({str(users)[:200]})"
    open_session_tab(driver, "A")
    texts = [driver.find_element(By.TAG_NAME, "body").text]
    for label in ("Users", "Registered Users", "Registrations", "Attendees"):
        tabs = driver.find_elements(By.XPATH, rf.tab(label))
        if tabs:
            ui.js_click(driver, tabs[0])
            time.sleep(4)
            texts.append(driver.find_element(By.TAG_NAME, "body").text)
    shown = [e for e in emails if any(e in t for t in texts)]
    print(f"   {len(emails)} registered users via API; shown in the admin: {len(shown)}")
    tr.check(1401, shown, f"SA11: none of session A's {len(emails)} registered users is listed in the admin")
    tr.done()


@pytest.mark.testrail(1402, 1403, 1404)
def test_29_admin_setup_needed():
    """C1402-C1404 need setup the suite's portal does not have yet (see SESSION_REGISTRATION_JIRA_AUDIT.md)."""
    pytest.skip("Blocked: needs the session-mode Metrics report (C1402, CONST-2324), session domain/IP rules "
                "and special access tokens (C1403, CONST-2323) and session Live Registration approval "
                "(C1404, CONST-2322) configured on the dev portal; their admin screens are not automated yet")


@pytest.mark.testrail(1411, suite=8)
def test_30_ip_restricted_access_pages():
    """C1411 / CONST-2365 needs an IP allowlist that excludes the runner's IP."""
    pytest.skip("Blocked: needs an IP-restricted Session-level portal; enabling it on the suite's portal "
                "would also lock out the runner, so this stays manual until a second portal is set up")


# ============ TESTER NOTES + REGISTRATION MATRIX (added 7 Dec 2026) ============
#
# images/bug image.jpg (tester notes) and images/registration matrix.png. Matrix rows → authType:
#   Single Password = PASSWORD_ONLY, No Reg Single Password = PASSWORD_ONLY_WITHOUT_REGISTRATION,
#   Password only [new] = OPEN_PORTAL_PASSWORD_ONLY. Cases C1413-C1422.

SORRY = ("does not exist", "404 page not found", "page not found")


def wait_any_form(v, what, timeout=40):
    """Wait for any visible form input (password-only login has no email box)."""
    try:
        WebDriverWait(v, timeout).until(lambda d: [e for e in d.find_elements(
            By.CSS_SELECTOR, "form input:not([type='checkbox']):not([type='hidden'])") if e.is_displayed()])
    except TimeoutException:
        pf.fail(v, f"{what}: no form rendered (url now {v.current_url})")
    time.sleep(1)


def form_inputs(v):
    """Names (or types) of the visible, non-checkbox inputs of the page's form."""
    return sorted({e.get_attribute("name") or e.get_attribute("type") for e in v.find_elements(
        By.CSS_SELECTOR, "form input:not([type='checkbox']):not([type='hidden'])") if e.is_displayed()})


def sorry_page(v):
    text = (v.find_element(By.TAG_NAME, "body").text or "").lower()
    return next((s for s in SORRY if s in text), None)


def submit_form(v):
    boxes = [b for b in v.find_elements(By.CSS_SELECTOR, "form input[type='checkbox']") if not b.is_selected()]
    for b in boxes:
        ui.js_click(v, b)
    ui.js_click(v, v.find_element(By.CSS_SELECTOR, "form button[type='submit']"))


def gets(v, pattern):
    """GET request URLs matching regex `pattern` since the last call (perf log)."""
    out = []
    for entry in v.get_log("performance"):
        msg = json.loads(entry["message"])["message"]
        if msg["method"] == "Network.requestWillBeSent":
            req = msg["params"]["request"]
            if req["method"] == "GET" and re.search(pattern, req["url"]):
                out.append(req["url"])
    return out


def fresh(v):
    v.delete_all_cookies()
    v.get(portal("/"))
    v.execute_script("try{localStorage.clear();sessionStorage.clear()}catch(e){}")
    v.delete_all_cookies()


@pytest.mark.testrail(1416, suite=8)
def test_31_password_only_no_email(driver, ready, visitor, tr):
    """C1416 (updated 8 Dec): matrix row 'Password only [new]' = OPEN_PORTAL_PASSWORD_ONLY is portal-only
    since admin PR #981: a session refuses it and does not offer it."""
    try:
        no_reg_type_refused(driver, tr, 1416, "OPEN_PORTAL_PASSWORD_ONLY")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1417, suite=8)
def test_32_no_registration_single_password(driver, ready, visitor, tr):
    """C1417 (updated 8 Dec): matrix row 'No Reg Single Password' = PASSWORD_ONLY_WITHOUT_REGISTRATION is
    portal-only since admin PR #981; a refused save must not change what visitors get on the session."""
    c = sid("C")
    try:
        res = put_rules(driver, c, loginRequired=True, authType="PASSWORD_ONLY_WITHOUT_REGISTRATION")
        rules = (get_rules(driver, c)["body"] or {}).get("accessRules") or {}
        print(f"   PUT {res['status']}; stored authType={rules.get('authType')}")
        tr.check(1417, res["status"] == 400 and rules.get("authType") != "PASSWORD_ONLY_WITHOUT_REGISTRATION",
                 f"the session stored PASSWORD_ONLY_WITHOUT_REGISTRATION (API {res['status']}, rules {rules})")
        open_now, url = can_watch(visitor, "C")
        tr.check(1417, open_now, f"refused save still changed what visitors get on C ({url})")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1418, suite=8)
def test_33_invite_only_opens_login(driver, ready, visitor, tr):
    """C1418: matrix rows 'Email & Password Invitee' and 'Single Password Invitee' are login only."""
    c = sid("C")
    try:
        for auth in ("EMAIL_AND_PASSWORD", "PASSWORD_ONLY"):
            assert put_rules(driver, c, loginRequired=True, invited=True, authType=auth)["status"] == 200
            fresh(visitor)
            url = lands(visitor, f"/session/{c}?isNewSession=true", 15)
            has_names = bool(visitor.find_elements(By.CSS_SELECTOR, "form input[name='firstName']"))
            print(f"   invited {auth}: lands {url}; register form shown={has_names}")
            tr.check(1418, "/login" in url and not has_names,
                     f"invite-only {auth} session opened on {url} (register form shown={has_names}); expected login only")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1419, suite=8)
def test_34_existing_user_message(driver, ready, visitor, tr):
    """C1419 / tester note 'For existing user showing wrong msg' on session A (EMAIL_ONLY)."""
    email, state, detail = register(visitor, "A", "twice")
    assert state == "success", f"precondition: first registration {state}: {detail}"
    fresh(visitor)
    visitor.get(portal(f"/session/{sid('A')}/register"))
    pf.wait_for_form(visitor, "session A register page")
    pf.fill(visitor, email)
    pf.submit(visitor)
    msg = wait_message(visitor, 10)
    print(f"   second registration: url={visitor.current_url} message={msg!r}")
    tr.check(1419, bool(msg), "no message for an already registered email")
    tr.check(1419, "bad request" not in msg.lower() and "error" not in msg.lower(),
             f"unclear message for an already registered email: {msg!r}")
    links = [b for b in visitor.find_elements(By.XPATH, "//*[self::button or self::a]"
                                                         "[contains(translate(.,'LOGIN','login'),'log in')]")
             if b.is_displayed()]
    if links:
        ui.js_click(visitor, links[0])
        time.sleep(8)
    ok_a, url_a = can_watch(visitor, "A") if not links else (not re.search(r"/(register|login)", visitor.current_url),
                                                              visitor.current_url)
    print(f"   'log in' action shown={bool(links)}; after it: {visitor.current_url}")
    tr.check(1419, ok_a, f"the returning visitor cannot get back into A (action shown={bool(links)}, now {url_a})")
    tr.done()


@pytest.mark.testrail(1420, suite=8)
def test_35_email_password_register_then_login(driver, ready, visitor, tr):
    """C1420 / tester notes 'Login via email & pass → direct entry; need login after registration'
    and 'Login (email & pass) → sorry page'."""
    c = sid("C")
    password = "Automation1!"
    try:
        assert put_rules(driver, c, registrationRequired=True, loginRequired=True,
                         authType="EMAIL_AND_PASSWORD")["status"] == 200
        # The admin adds a password field so the visitor chooses one (portal 990e098c).
        assert api(driver, "PUT", fields_url(c), {"en": [PASSWORD_FIELD]})["status"] == 200
        visitor.get(portal(f"/session/{c}/register"))
        pf.wait_for_form(visitor, "session C register page")
        boxes = visitor.find_elements(By.CSS_SELECTOR, "form input[type='password']")
        print(f"   admin-added password field rendered: {len(boxes)} box(es)")
        tr.check(1420, len(boxes) == 1, f"admin-added password field: {len(boxes)} password boxes (expected 1)")
        email = pf.new_email(EMAIL_TEMPLATE, "eplogin")
        pf.fill(visitor, email, values={"password": password})
        pf.submit(visitor)
        state, detail = pf.outcome(visitor, "/register")
        assert state == "success", f"precondition: registration {state}: {detail}"
        time.sleep(5)
        direct = bool(token(visitor)) and not re.search(r"/(register|login)", visitor.current_url)
        print(f"   after register: {visitor.current_url}; token={bool(token(visitor))}; direct entry={direct}")
        tr.check(1420, not direct, f"registration logged the visitor straight into C ({visitor.current_url}); "
                                   "matrix expects register, then login")
        # d173a854 does not store the register response: the visitor keeps only the anonymous
        # portal token, which must carry no grant for C (11 Dec: was "no token", too strict).
        granted = c in (claims(visitor).get("sessionGrants") or {})
        tr.check(1420, "/login" in visitor.current_url and not granted,
                 f"after registering: {visitor.current_url}, grant for C stored={granted}; d173a854 expects "
                 "C's login page with no grant stored")
        fresh(visitor)
        url, msg = session_login(visitor, "C", email, password)
        time.sleep(4)
        print(f"   login -> {visitor.current_url} message={msg!r} sorry={sorry_page(visitor)!r}")
        tr.check(1420, not sorry_page(visitor), f"error page after email+password login: {sorry_page(visitor)!r}")
        ok_c, url_c = can_watch(visitor, "C")
        tr.check(1420, ok_c, f"email + password login did not open C ({url_c}; {msg!r})")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1421, suite=8)
def test_36_single_password_register_and_login(driver, ready, visitor, tr):
    """C1421 (updated 8 Dec, portal 990e098c): PASSWORD_ONLY registration asks for no password; it
    succeeds without 'Something went wrong' (SP11), and the visitor then logs in with email + the
    shared session password. (SB2 'wrong session password still registers' withdrawn: by design.)"""
    b = sid("B")
    try:
        assert put_rules(driver, b, registrationRequired=True, loginRequired=True,
                         authType="PASSWORD_ONLY")["status"] == 200
        visitor.get(portal(f"/session/{b}/register"))
        pf.wait_for_form(visitor, "session B register page")
        pw = visitor.find_elements(By.CSS_SELECTOR, "form input[type='password']")
        print(f"   password field shown on PASSWORD_ONLY registration: {bool(pw)}")
        tr.check(1421, not pw, "PASSWORD_ONLY registration still asks for a password")
        email = pf.new_email(EMAIL_TEMPLATE, "spw")
        responses(visitor, "/register")
        pf.fill(visitor, email)
        pf.submit(visitor)
        msg = wait_message(visitor, 10)
        st = [s_ for s_, u in responses(visitor, "/register") if "api" in u and s_ != 204]
        time.sleep(3)
        print(f"   register: API {st} url={visitor.current_url} message={msg!r}")
        tr.check(1421, any(200 <= x < 300 for x in st), f"registration API {st}")
        tr.check(1421, "went wrong" not in msg.lower(), f"successful registration showed {msg!r} (SP11)")
        print(f"   after register: {visitor.current_url}; token={bool(token(visitor))}")
        # d173a854 does not store the register response: the visitor keeps only the anonymous
        # portal token, which must carry no grant for B (11 Dec: was "no token", too strict).
        granted = b in (claims(visitor).get("sessionGrants") or {})
        tr.check(1421, "/login" in visitor.current_url and not granted,
                 f"after registering: {visitor.current_url}, grant for B stored={granted}; d173a854 expects "
                 "B's login page with no grant stored")
        fresh(visitor)
        url, msg = session_login(visitor, "B", email, B_PASSWORD)
        time.sleep(4)
        print(f"   login -> {visitor.current_url} message={msg!r} sorry={sorry_page(visitor)!r}")
        tr.check(1421, not sorry_page(visitor), f"error page after single-password login: {sorry_page(visitor)!r}")
        ok_b, url_b = can_watch(visitor, "B")
        tr.check(1421, ok_b, f"email + session password login did not open B ({url_b}; {msg!r})")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1422, suite=8)
def test_37_session_entry_loads_once(driver, ready, visitor, tr):
    """C1422 / tester note 'Session entry double load'."""
    a = sid("A")
    email, state, detail = register(visitor, "A", "once")
    assert state == "success", f"precondition: registration {state}: {detail}"
    time.sleep(15)
    first = gets(visitor, rf"/session/{a}(\?|$)|webcast-layout")
    gets(visitor, ".")   # drain
    visitor.get(portal(f"/session/{a}?isNewSession=true"))
    time.sleep(20)
    again = gets(visitor, rf"/session/{a}(\?|$)|webcast-layout")
    for label, urls in (("after register", first), ("direct open", again)):
        n_sess = sum(1 for u in urls if re.search(rf"/session/{a}(\?|$)", u))
        n_lay = sum(1 for u in urls if "webcast-layout" in u)
        print(f"   {label}: GET session x{n_sess}, webcast-layout x{n_lay}")
        tr.check(1422, n_sess <= 1 and n_lay <= 1,
                 f"{label}: session page loaded more than once (GET session x{n_sess}, webcast-layout x{n_lay})")
    tr.done()


@pytest.mark.testrail(1413, 1415)
def test_38_admin_invitees_tab_and_login_types(driver, ready, tr):
    """C1413 / tester note 'invitee - csv upload → Download list / Send invite → Btn'; C1415 login types."""
    c = sid("C")
    email = f"qa-sessreg-csv-{RUN_ID}@example.com"
    try:
        assert put_rules(driver, c, loginRequired=True, invited=True, authType="EMAIL_AND_PASSWORD")["status"] == 200
        add = api(driver, "POST", f"{S['attendees_api']}/session/{c}/invitees",
                  [{"firstName": "Qa", "lastName": "Csv", "email": email, "sessionId": c}])
        assert add["status"] in (200, 201), f"precondition: adding an invitee failed {add}"
        open_session_tab(driver, "C")
        text = driver.find_element(By.TAG_NAME, "body").text
        # Updated 8 Dec (admin PR #981): a session offers the three identity types; the two
        # no-registration types are portal-only.
        wanted = {"Email only": "Login via Email only", "Email and Password": "Login via Email and Password",
                  "Single Password": "Login via Single Password"}
        missing = [k for k, t in wanted.items() if t.lower() not in text.lower()]
        extra = [a for a, t in NO_REG_TYPES.items() if t.lower() in text.lower()]
        print(f"   login types missing: {missing}; no-registration types offered: {extra}")
        tr.check(1415, not missing, f"login types not offered: {missing}")
        tr.check(1415, not extra, f"portal-only types offered on a session: {extra}")
        ui.js_click(driver, driver.find_element(By.XPATH, rf.tab("Invitees")))
        time.sleep(6)
        uploads = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
        print(f"   file inputs on the session Invitees tab: {len(uploads)}")
        tr.check(1413, bool(uploads), "the session Invitees tab has no CSV upload")
        for name in ("Download List", "Send Invitation"):
            btns = [b for b in driver.find_elements(By.XPATH, f"//button[contains(normalize-space(),'{name}')]")
                    if b.is_displayed()]
            if not btns:
                tr.check(1413, False, f"'{name}' button not shown")
                continue
            style = driver.execute_script(
                "const s=getComputedStyle(arguments[0]);return [s.backgroundImage,s.backgroundColor,s.color].join(' ; ')",
                btns[0])
            styled = "gradient" in style
            print(f"   {name}: {style}")
            tr.check(1413, styled, f"'{name}' button has default browser styling ({style})")
    finally:
        api(driver, "DELETE", f"{S['attendees_api']}/session/{c}/invitees/all?status=all")
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1414)
def test_39_invite_only_with_login_only_types(driver, ready, tr):
    """C1414 (updated 8 Dec, admin PR #981): invite-only cannot be combined with the two login-only
    password types: a session refuses them and the tab doesn't offer them (SA14)."""
    try:
        for auth in NO_REG_TYPES:
            no_reg_type_refused(driver, tr, 1414, auth, invited=True)
    finally:
        baseline(driver)
    tr.done()


# ----------------------- 8 Dec 2026 fixes (admin PR #981, portal PR #1109) -----------------------
# New S8 cases C1503/C1504 (testrail_session_registration_updates_20261208.py). The admin Each-Session
# cases are the ones filed with CONST-2451..2453: C1493 sidebar, C1494 by URL, C1491 warning, C1492 Live Registration.
C_CARET, C_PW_MASK = 1503, 1504
C_SIDEBAR, C_BY_URL, C_PUBLIC_WARN, C_LIVE_REG = 1493, 1494, 1491, 1492


@pytest.mark.testrail(C_CARET, suite=8)
def test_40_caret_stays_in_field(driver, ready, visitor, tr):
    """Portal 6fd23836: typing the first character or the Backspace that empties a required field
    used to remount the form and drop the caret. Keys go to whatever has focus, like a real user."""
    visitor.get(portal(f"/session/{sid('A')}/register"))
    pf.wait_for_form(visitor, "session A register page")
    box = visitor.find_element(By.CSS_SELECTOR, "form input[name='firstName']")
    ui.js_click(visitor, box)
    box.click()
    visitor.execute_script("window.__caretEl = arguments[0];", box)
    steps = [("Q", "Q"), ("a", "Qa"), (Keys.BACKSPACE, "Q"), (Keys.BACKSPACE, "")]
    for key, want in steps:
        visitor.switch_to.active_element.send_keys(key)
        time.sleep(0.6)
        same = visitor.execute_script(
            "return document.activeElement === window.__caretEl && document.contains(window.__caretEl);")
        value = visitor.find_element(By.CSS_SELECTOR, "form input[name='firstName']").get_attribute("value")
        label = "Backspace" if key == Keys.BACKSPACE else key
        print(f"   after {label!r}: focus kept={same} value={value!r}")
        tr.check(C_CARET, same and value == want,
                 f"after typing {label!r} the field lost focus (kept={same}) or holds {value!r} instead of {want!r}")
    tr.done()


@pytest.mark.testrail(C_SIDEBAR, C_BY_URL, C_PUBLIC_WARN, C_LIVE_REG)
def test_41_admin_each_session_portal_pages(driver, base_url, ready, tr):
    """Admin PR #981 at Each Session: Invite Attendees / Access Management are disabled in the sidebar
    (NA2: but still open and editable by URL); the Registration Access page should not warn that the
    portal is public (NA6) and Live Registration should not be switchable (NA3)."""
    assert branding(driver).get("registrationLevel") == "SESSION", "precondition: portal at SESSION"
    adm._open(driver, base_url)
    text = driver.find_element(By.TAG_NAME, "body").text
    public = "publicly accessible" in text
    print(f"   Registration Access at Each Session: public-access warning shown={public}")
    tr.check(C_PUBLIC_WARN, not public, "'your portal will be publicly accessible' shown while sessions are gated")
    for label, page in (("Invite Attendees", "inviteuser"), ("Access Management", "access-management")):
        entry = driver.find_elements(By.XPATH, f"//div[contains(@class,'submenu-disabled')][.//span[normalize-space()='{label}']]")
        print(f"   sidebar '{label}' disabled={bool(entry)}")
        tr.check(C_SIDEBAR, bool(entry), f"sidebar '{label}' is not disabled at Each Session")
        if entry:
            before = driver.current_url
            ui.js_click(driver, entry[0])
            time.sleep(3)
            tr.check(C_SIDEBAR, f"/{page}" not in driver.current_url,
                     f"clicking the disabled '{label}' opened {driver.current_url} (from {before})")
        driver.get(f"{base_url}/{S['portal_id']}/{page}")
        time.sleep(12)
        body = driver.find_element(By.TAG_NAME, "body").text
        notice = re.search(r"per session|each session|session level|session-level", body, re.I)
        saves = [b.text.strip() for b in driver.find_elements(By.XPATH, "//button[contains(@class,'custom-save-btn')]")
                 if b.is_displayed()]
        print(f"   by URL /{page}: now {driver.current_url}; session notice={bool(notice)}; save buttons={saves}")
        tr.check(C_BY_URL, f"/{page}" not in driver.current_url or (notice and not saves),
                 f"NA2: /{page} opens by URL at Each Session with no notice and save buttons {saves}")
    adm._open(driver, base_url)
    tabs = driver.find_elements(By.XPATH, rf.tab("Live Registration"))
    if tabs:
        ui.js_click(driver, tabs[0])
        time.sleep(3)
        body = driver.find_element(By.TAG_NAME, "body").text
        sw = driver.find_elements(By.XPATH, f"{rf.LIVE_SWITCH}")
        enabled = bool(sw) and sw[0].is_enabled()
        notice = re.search(r"per session|each session|session level|session-level", body, re.I)
        print(f"   Live Registration tab at Each Session: switch enabled={enabled}; session notice={bool(notice)}")
        tr.check(C_LIVE_REG, not enabled or bool(notice),
                 "NA3: Live Registration can be switched on at Each Session with no notice")
    tr.done()


@pytest.mark.testrail(C_PW_MASK, suite=8)
def test_42_admin_password_field_masked(driver, ready, visitor, tr):
    """NP2: the admin builder offers Text/Number/Select/Conditional only, so the 'password field' an admin
    adds (portal 990e098c) arrives as inputType text; its value becomes the account password."""
    c = sid("C")
    try:
        assert put_rules(driver, c, registrationRequired=True, loginRequired=True,
                         authType="EMAIL_AND_PASSWORD")["status"] == 200
        field = {"label": "Password", "inputName": "password", "inputType": "text", "required": True}
        assert api(driver, "PUT", fields_url(c), {"en": [field]})["status"] == 200
        visitor.get(portal(f"/session/{c}/register"))
        pf.wait_for_form(visitor, "session C register page")
        box = visitor.find_elements(By.CSS_SELECTOR, "form input[name='password']")
        kind = box[0].get_attribute("type") if box else None
        print(f"   admin 'Password' (text) field rendered as type={kind!r}")
        tr.check(C_PW_MASK, kind == "password", f"the admin's Password field is shown in clear text (type={kind!r})")
        email = pf.new_email(EMAIL_TEMPLATE, "pwtext")
        pf.record_requests(visitor)
        pf.fill(visitor, email, values={"password": "Automation1!"})
        pf.submit(visitor)
        state, detail = pf.outcome(visitor, "/register")
        sent = [r["body"] for r in pf.requests(visitor, "/register") if isinstance(r["body"], dict)]
        print(f"   register {state}; body keys={[sorted(b) for b in sent]}; optionalFields={[b.get('optionalFields') for b in sent]}")
        tr.check(C_PW_MASK, all("password" not in (b.get("optionalFields") or {}) for b in sent),
                 "the password travelled in optionalFields")
    finally:
        baseline(driver)
    tr.done()


# ----------------------- 10 Dec 2026 fixes (admin PR #982, portal PR #1111) -----------------------
# New S8 cases C1521/C1522 (testrail_session_registration_updates_20261210.py); C1420/C1421 updated for
# d173a854 (registering on EMAIL_AND_PASSWORD / PASSWORD_ONLY ends on the session's login page).
C_LOGIN_OFF_BOUNCE, C_NULL_IMAGE = 1521, 1522


def url_trail(v, seconds=15):
    """The distinct portal paths the visitor passes through in `seconds`."""
    trail, end = [], time.time() + seconds
    while time.time() < end:
        path = re.sub(r"^https?://[^/]+", "", v.current_url)
        if not trail or trail[-1] != path:
            trail.append(path)
        time.sleep(0.3)
    return trail


@pytest.mark.testrail(C_LOGIN_OFF_BOUNCE, suite=8)
def test_43_register_with_login_off_lands_on_login(driver, ready, visitor, tr):
    """NP3 (d173a854 + GetSessionAccessRule.js:41): after registering on a password session with Login
    Required off the portal sends the visitor to /login, whose rule (canLogin = !canRegister || loginRequired)
    sends them straight back to /register."""
    c = sid("C")
    try:
        for auth in ("EMAIL_AND_PASSWORD", "PASSWORD_ONLY"):
            fresh(visitor)
            assert put_rules(driver, c, registrationRequired=True, loginRequired=False,
                             authType=auth)["status"] == 200
            if auth == "PASSWORD_ONLY":
                api(driver, "PUT", f"{S['attendees_api']}/session/{c}/password", {"password": B_PASSWORD})
            visitor.get(portal(f"/session/{c}/register"))
            pf.wait_for_form(visitor, f"session C register page ({auth})")
            pf.fill(visitor, pf.new_email(EMAIL_TEMPLATE, f"loginoff{auth[:2].lower()}"))
            pf.submit(visitor)
            trail = url_trail(visitor, 15)
            final = trail[-1]
            login_form = bool(visitor.find_elements(By.CSS_SELECTOR, "form input[name='email']")) \
                and not visitor.find_elements(By.CSS_SELECTOR, "form input[name='firstName']")
            print(f"   {auth}, Login Required off: {' -> '.join(trail)}; login form={login_form}")
            tr.check(C_LOGIN_OFF_BOUNCE, "/login" in final and login_form,
                     f"{auth} with Login Required off: after registering the visitor ends on {final} "
                     f"(trail {' -> '.join(trail)}), not a usable login page")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(C_NULL_IMAGE, suite=8)
def test_44_no_null_background_request(driver, ready, visitor, tr):
    """cc30b01f: the auth pages no longer fetch a background image called 'null'."""
    responses(visitor, ".")   # drain
    for key, mode in (("A", "register"), ("B", "login")):
        visitor.get(portal(f"/session/{sid(key)}/{mode}"))
        time.sleep(10)
    nulls = [u for _, u in responses(visitor, "null") if re.search(r"/null(\?|$)|=null(&|$)", u)]
    print(f"   requests for 'null': {nulls}")
    tr.check(C_NULL_IMAGE, not nulls, f"auth pages requested {nulls}")
    tr.done()


@pytest.mark.testrail(1359)
def test_45_second_language_fields_kept(driver, ready, tr):
    """CONST-2366 retest after 28ac6799: the tab still reads only the default language's fields
    (useSessionAccessRules.js:76) and saves the whole map, so a Save must not drop another language's fields."""
    a = sid("A")
    second = {"label": "Firma", "inputName": "firma", "inputType": "text", "required": False}
    try:
        assert api(driver, "PUT", fields_url(a), {"en": COMPANY, "de": [second]})["status"] == 200
        before = api(driver, "GET", f"{S['session_api']}/session/{a}/additional-fields?language=de")["body"]
        if not (isinstance(before, list) and any(f.get("inputName") == "firma" for f in before)):
            pytest.skip(f"Blocked: the backend did not store a 'de' field list for session A ({before})")
        open_session_tab(driver, "A")
        sw = driver.find_elements(By.XPATH, f"{LOGIN_BLOCK}//label[contains(@class,'switch')]")
        assert sw, "precondition: Login Required switch not found"
        ui.js_click(driver, sw[0])
        time.sleep(1)
        toast = session_save(driver)
        time.sleep(3)
        after = api(driver, "GET", f"{S['session_api']}/session/{a}/additional-fields?language=de")["body"]
        names = [f.get("inputName") for f in after] if isinstance(after, list) else after
        print(f"   save toast={toast!r}; 'de' fields after Save: {names}")
        tr.check(1359, isinstance(names, list) and "firma" in names,
                 f"CONST-2366: saving the session tab dropped the 'de' fields (now {names})")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1363)
def test_46_invite_only_advisory(driver, ready, tr):
    """NA7: invite-only with no invitees should say nobody can join (getAccessAdvisory is no longer rendered)."""
    c = sid("C")
    try:
        assert put_rules(driver, c, loginRequired=True, invited=True, authType="EMAIL_ONLY")["status"] == 200
        api(driver, "DELETE", f"{S['attendees_api']}/session/{c}/invitees/all?status=all")
        open_session_tab(driver, "C")
        text = driver.find_element(By.TAG_NAME, "body").text
        shown = "nobody will be able to join" in text.lower()
        print(f"   invite-only advisory shown: {shown}")
        tr.check(1363, shown, "invite-only session with no invitees: no 'nobody will be able to join' advisory")
    finally:
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1413)
def test_47_invitee_download_has_no_undefined(driver, ready, tr):
    """SA13 remainder: Download List writes `${item.password}` (InviteUserTable.js:95) -> 'undefined'."""
    c = sid("C")
    email = f"qa-sessreg-dl-{RUN_ID}@example.com"
    try:
        assert put_rules(driver, c, loginRequired=True, invited=True, authType="EMAIL_ONLY")["status"] == 200
        add = api(driver, "POST", f"{S['attendees_api']}/session/{c}/invitees",
                  [{"firstName": "Qa", "lastName": "Download", "email": email, "sessionId": c}])
        assert add["status"] in (200, 201), f"precondition: adding an invitee failed {add}"
        open_session_tab(driver, "C")
        ui.js_click(driver, driver.find_element(By.XPATH, rf.tab("Invitees")))
        time.sleep(6)
        driver.execute_script("""
            window.__downloads = [];
            const orig = HTMLAnchorElement.prototype.click;
            HTMLAnchorElement.prototype.click = function () {
                if (this.download) { window.__downloads.push(this.href); return; }
                return orig.apply(this, arguments); };""")
        btn = [b for b in driver.find_elements(By.XPATH, "//button[contains(normalize-space(),'Download List')]")
               if b.is_displayed()]
        assert btn, "precondition: Download List button not shown"
        ui.js_click(driver, btn[0])
        time.sleep(2)
        import urllib.parse
        csv = "\n".join(urllib.parse.unquote(h.split(",", 1)[1]) for h in driver.execute_script(
            "return window.__downloads || []"))
        print(f"   downloaded list:\n{csv}")
        tr.check(1413, email in csv, "the downloaded list does not contain the invitee")
        tr.check(1413, "undefined" not in csv, "the downloaded list contains 'undefined' (password column)")
    finally:
        api(driver, "DELETE", f"{S['attendees_api']}/session/{c}/invitees/all?status=all")
        baseline(driver)
    tr.done()


@pytest.mark.testrail(1523)
def test_48_level_round_trip_keeps_rules(driver, ready):
    """Contract §1 / §2 (PUT registration-level PORTAL): every session's flag is turned off but 'their rules
    stay stored, so an admin can turn a session back on later'. Since ~10 Dec the round trip returns A with
    registrationRequired=false. Probe: after the round trip, turn only the flag back on and read the rules."""
    a = sid("A")
    try:
        before = (get_rules(driver, a)["body"] or {}).get("accessRules") or {}
        set_level(driver, "PORTAL")
        at_portal = (get_rules(driver, a)["body"] or {}).get("accessRules") or {}
        set_level(driver, "SESSION")
        at_session = (get_rules(driver, a)["body"] or {}).get("accessRules") or {}
        flag_only = api(driver, "PUT", rules_url(a), {"sessionLevelRegistration": True, "authType": "EMAIL_ONLY"})
        restored = (get_rules(driver, a)["body"] or {}).get("accessRules") or {}
        pick = lambda r: {k: r.get(k) for k in ("sessionLevelRegistration", "registrationRequired",
                                                 "loginRequired", "invited", "authType")}
        print(f"   before={pick(before)}\n   at PORTAL={pick(at_portal)}\n   back at SESSION={pick(at_session)}"
              f"\n   flag-only PUT {flag_only['status']} -> {pick(restored)}")
        assert restored.get("registrationRequired") is True, \
            f"rules not kept across a Portal round trip: before={pick(before)} restored={pick(restored)}"
    finally:
        baseline(driver)


def test_99_restore_baseline(driver, ready):
    baseline(driver)
    _save_state()
