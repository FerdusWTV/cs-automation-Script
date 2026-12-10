"""ADMIN Registration Access end-to-end suite (ConnectStudio 2.0 admin, TestRail suite 7).

(The attendee-portal registration form is covered by 07_ and 08_registration_test.py,
suite 8. This file drives the admin side that configures it.)

Covers TestRail project 2, suite 7, the sections created by
cs-testcase/registration_admin_cases.py (C1266-C1363):

    Create Portal > Registration > Registration Access   (+ Custom Fields, Multi-language Fields)
    Create Portal > Registration > Registration Level
    Create Portal > Registration > Live Registration
    Create Portal > Sessions > Registration Access        (session-level registration)

Cases that need data this suite cannot make on its own (real attendee
registrations for Live Registration, a multi-language portal, an embedded
session, a 409 from a gated session) are left for manual runs and are not marked.
Open defects found by this suite: ADMIN_REGISTRATION_DEFECTS.md.

Since admin PR #981 (develop 847c9532, 8 Dec 2026) the level is an 'Access Level' radio
(Whole Portal / Each Session). New tests: test_31-33 login-type pairing (C1495-C1498,
CONST-2450), test_54 Each Session pages (C1491-C1494, CONST-2451/2452/2453), test_65 stale
state after Each Session -> Whole Portal (C1490, CONST-2348). REGISTRATION_ACCESS_LEVEL_DEFECTS.md.
Set PAGE_LOAD=eager when the dev admin is slow.

    ..\\venv\\Scripts\\pytest -v 09_admin_registration_test.py --env=dev ^
        --testrail-out=admin_registration_results.json ^
        --html=report_admin_registration.html --self-contained-html
    python testrail_upload.py admin_registration_results.json ^
        --name "Registration Access (admin) - dev - automated"

Safety contract - the same as 05_video_library_test.py:
  * It builds its OWN portals ("Automated Reg Portal <run>" and "... B <run>") on an
    existing client and changes registration only on those. The registration-level
    switch cascades portal-wide on the backend, so it must never run on a shared portal.
  * `_delete_portal_card` refuses any portal name this run did not create; the last test
    deletes both and checks every pre-existing portal is still listed
    (REG_KEEP_PORTALS=1 keeps them for debugging).
  * Failures are produced in the browser only (DevTools URL blocking / throttling).
  * DEV ONLY: the module skips itself on --env=prod.

Optional .env: REG_CLIENT (client to build the portals under; default the first client
whose name does not contain 'Embed'), PORTAL_ORG, PORTAL_LOGO_PATH (as for 05_).

Tests are ordered and share one browser (module-scoped `driver`): run the file as a whole.
"""

import os
import time
import uuid

import pytest
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

import admin_registration_flow as rf
import locators as L
import org_flow
import ui
import video_library_flow as vl
import webcast_flow as flow

RUN_ID = uuid.uuid4().hex[:6]
PORTAL_NAME = f"Automated Reg Portal {RUN_ID}"
PORTAL_B = f"Automated Reg Portal B {RUN_ID}"
SESSION_TITLE = f"Automated Reg Session {RUN_ID}"
DEFAULTS = ["First Name(Required)", "Last Name(Required)", "Email(Required)"]

CREATED_PORTALS = set()
PORTAL_BASELINE = []
CONTEXT = {"org": None, "client": None, "portal_list_url": None}
STATE = {"portal_id": None, "portal_b": None, "branding_api": None, "session_url": None}


# ----------------------- FIXTURES ------------------------

@pytest.fixture(scope="module", autouse=True)
def _dev_only(request):
    if request.config.getoption("--env") == "prod":
        pytest.skip("09_admin_registration_test.py switches portal-wide registration settings: dev only.")


@pytest.fixture(scope="module")
def driver():
    options = Options()
    if os.getenv("HEADLESS", "").lower() in ("1", "true", "yes"):
        options.add_argument("--headless=new")
    for arg in ("--window-size=1920,1080", "--disable-gpu", "--no-sandbox",
                "--disable-dev-shm-usage", "--disable-extensions", "--remote-allow-origins=*"):
        options.add_argument(arg)
    options.set_capability("goog:loggingPrefs", {"performance": "ALL", "browser": "ALL"})
    # PAGE_LOAD=eager: stop waiting for every static chunk when dev is slow (8 Dec 2026:
    # chunks took 4-15 s and driver.get hit the 120 s client timeout). Waits are explicit.
    if os.getenv("PAGE_LOAD"):
        options.page_load_strategy = os.getenv("PAGE_LOAD")
    driver_path = os.getenv("DRIVER")
    if driver_path and os.path.exists(driver_path):
        drv = webdriver.Chrome(service=Service(driver_path), options=options)
    else:
        drv = webdriver.Chrome(options=options)
    drv.implicitly_wait(2)
    yield drv
    try:
        vl.block_urls(drv, [])
        vl.unthrottle(drv)
    finally:
        drv.quit()


@pytest.fixture(scope="module")
def base_url(request, config):
    return (request.config.getoption("--base-url") or config["url_org"]).rstrip("/")


def _need_portal():
    if not STATE["portal_id"]:
        pytest.skip("The run's portal was not created (test_03 failed).")


def _open(driver, base_url, page="usermanagement"):
    _need_portal()
    vl.block_urls(driver, [])
    vl.dismiss_toast(driver)
    rf.open_page(driver, base_url, STATE["portal_id"], page)


def _branding(driver, portal_id=None):
    assert STATE["branding_api"], "Branding endpoint not seen yet."
    res = vl.api(driver, "GET", f"{STATE['branding_api']}/{portal_id or STATE['portal_id']}")
    assert res["status"] == 200, f"Branding GET failed: {res}"
    return res["body"]


def _rules(driver, portal_id=None):
    return _branding(driver, portal_id).get("portalAccessRules") or {}


def _save_next(driver):
    """Save & Next and return (branding payload, toast)."""
    vl.reset_network_log(driver)
    vl.dismiss_toast(driver)
    rf.save_and_next(driver)
    toast = vl.wait_toast(driver, 20)
    rf.wait_requests(driver, f"/branding/{STATE['portal_id']}", "PUT")
    puts = rf.branding_puts(driver, STATE["portal_id"])
    payload = rf.branding_payload(driver, puts[-1]) if puts else None
    return payload, toast


def _inputs(payload):
    return ((payload or {}).get("portalAccessRules") or {}).get("registrationInputs") or []


def _by_label(fields, label):
    return next((f for f in fields if f.get("label") == label), None)


# ----------------------- SETUP ----------------------------

def test_01_login(driver, base_url, config):
    driver.get(base_url)
    vl.wait(driver).until(EC.presence_of_element_located((By.ID, "email"))).send_keys(config["email_org"])
    driver.find_element(By.ID, "password").send_keys(config["password_org"])
    driver.find_element(By.CLASS_NAME, "login-button").click()
    try:
        title = vl.wait(driver, 60).until(EC.presence_of_element_located((By.CLASS_NAME, "header-title"))).text
    except TimeoutException:
        pytest.fail(f"Login failed. {vl.dump(driver, 'reg_login')}")
    assert "Welcome" in title


def _open_client_portals(driver, config):
    w = vl.wait(driver)
    time.sleep(4)
    for _ in range(3):
        ui.js_click(driver, w.until(EC.presence_of_element_located(
            (By.XPATH, "//div[normalize-space()='Organization']"))))
        try:
            vl.wait(driver, 15).until(EC.url_contains("/organization"))
            break
        except TimeoutException:
            time.sleep(4)
    CONTEXT["org"] = org_flow.open_organization(driver, config["portal_org"])
    buttons = w.until(lambda d: d.find_elements(By.CSS_SELECTOR, "td.portal-view-button") or False)
    wanted = CONTEXT["client"] or os.getenv("REG_CLIENT")
    for button in buttons:
        cell = button.find_elements(By.XPATH, "./preceding-sibling::td[2]")
        name = cell[0].text.strip() if cell else ""
        if (wanted and name == wanted) or (not wanted and "embed" not in name.lower()):
            CONTEXT["client"] = name
            ui.js_click(driver, button)
            break
    assert CONTEXT["client"], f"No usable client (REG_CLIENT={wanted!r})."
    w.until(EC.presence_of_element_located((By.XPATH, "//div[@class='con-title'][normalize-space()='Portals']")))
    time.sleep(3)


def test_02_open_client_and_snapshot_portals(driver, config):
    try:
        _open_client_portals(driver, config)
    except (AssertionError, TimeoutException) as exc:
        pytest.fail(f"Could not open the client list: {exc} {vl.dump(driver, 'reg_clients')}")
    CONTEXT["portal_list_url"] = driver.current_url
    PORTAL_BASELINE.extend(e.text.strip() for e in driver.find_elements(By.CSS_SELECTOR, ".portal-name-text"))
    print(f"   Org '{CONTEXT['org']}', client '{CONTEXT['client']}', {len(PORTAL_BASELINE)} portal(s) protected")


def _create_portal(driver, config, name):
    """Create Portal from the portal list (in-app clicks only): branding + home name. Returns the id."""
    w = vl.wait(driver)
    logo = os.getenv("PORTAL_LOGO_PATH") or config.get("headshot_path")
    if not logo or not os.path.exists(logo) or os.path.getsize(logo) > 200 * 1024:
        pytest.fail(f"Set PORTAL_LOGO_PATH (or HEADSHOT_PATH) to an image under 200 KB. Got {logo!r}")
    ui.js_click(driver, w.until(EC.presence_of_element_located((By.XPATH, "//div[normalize-space()='Create Portal']"))))
    w.until(EC.url_contains("/new/branding"))
    time.sleep(3)
    if org_flow.has_branding_org_select(driver):
        org_flow.pick_branding_option(driver, "Organization", config["portal_org"] or CONTEXT["org"])
        time.sleep(3)
    org_flow.pick_branding_option(driver, "Client", CONTEXT["client"])
    org_flow.upload_branding_logos(driver, logo)
    ui.js_click(driver, w.until(EC.element_to_be_clickable(
        (By.CSS_SELECTOR, "button[data-testid='branding-next-button']"))))
    vl.wait(driver, 120).until(EC.url_matches(r".*/[0-9a-f]{6,}/home"))
    portal_id = driver.current_url.rstrip("/").split("/")[-2]
    CREATED_PORTALS.add(name)
    box = w.until(EC.presence_of_element_located((By.ID, "eventName")))
    box.clear()
    box.send_keys(name)
    time.sleep(1)
    ui.js_click(driver, w.until(EC.element_to_be_clickable(
        (By.XPATH, "//button[@type='submit'][contains(normalize-space(),'Save')]"))))
    time.sleep(8)
    print(f"   Portal '{name}' created (id {portal_id})")
    return portal_id


def test_03_create_portal(driver, config):
    try:
        STATE["portal_id"] = _create_portal(driver, config, PORTAL_NAME)
    except (AssertionError, TimeoutException) as exc:
        pytest.fail(f"Portal creation failed: {exc} {vl.dump(driver, 'reg_create')}")


def test_04_record_branding_endpoint(driver, base_url):
    vl.reset_network_log(driver)
    _open(driver, base_url)
    pid = STATE["portal_id"]
    for req in vl.requests(driver, f"/branding/{pid}", "GET"):
        if "/branding/" in req["url"] and "/org/" not in req["url"]:
            STATE["branding_api"] = req["url"].split(f"/{pid}")[0]
    assert STATE["branding_api"], "The page never fetched the portal's branding."


# ----------------------- PAGE, UI --------------------------

@pytest.mark.testrail(1284, 1285, 1266, 1268, 1286)
def test_10_page_layout_and_defaults(driver, base_url, tr):
    _open(driver, base_url)
    tr.check(1284, driver.find_element(By.XPATH, rf.PAGE_TITLE).text.strip() == "Registration Access", "page title")
    tabs = [t.text.strip() for t in driver.find_elements(By.XPATH, "//div[@role='tab']") if t.is_displayed()]
    tr.check(1284, tabs[:2] == ["Registration", "Live Registration"], f"tabs {tabs}")
    selected = driver.find_elements(By.XPATH, "//div[@role='tab'][@aria-selected='true']")
    tr.check(1284, selected and selected[0].text.strip() == "Registration", "Registration tab not selected")
    tr.check(1284, ui.exists(driver, rf.REG_BLOCK) and ui.exists(driver, rf.SAVE_NEXT), "registration block / Save & Next missing")

    # Since admin PR #981 the level is an "Access Level" radio pair (Whole Portal / Each Session).
    level = ui.exists(driver, rf.ACCESS_LEVEL)
    tr.check(1285, level, "no 'Access Level' radio group")
    if level:
        for lv in ("PORTAL", "SESSION"):
            hint = rf.level_hint(driver, lv)
            tr.check(1285, hint == rf.LEVEL_HINTS[lv], f"{rf.LEVEL_LABELS[lv]} hint {hint!r}")
        tr.check(1285, rf.selected_level(driver) == "PORTAL", "a new portal is not at Whole Portal")

    tr.check(1266, vl.visible(driver.find_elements(By.XPATH, rf.PUBLIC_WARNING)), "public-access warning not shown")
    tr.check(1268, not rf.is_on(driver, rf.REG_BLOCK), "Registration Required is on for a new portal")
    sub = driver.find_element(By.XPATH, f"{rf.REG_BLOCK}//span[contains(@class,'sub-title')]").text.strip()
    tr.check(1268, sub == "Attendees will need to register to access the portal", f"subtitle {sub!r}")
    tr.check(1268, not ui.exists(driver, rf.BUILDER) and not rf.add_field_visible(driver), "builder shown while off")
    tr.check(1286, vl.visible(driver.find_elements(By.XPATH, rf.SIDEBAR_SELECTED)),
             "sidebar 'Registration Access' is not marked selected")
    tr.done()


@pytest.mark.testrail(1269, 1267, 1270, 1315)
def test_11_switch_on_shows_defaults(driver, tr):
    rf.set_registration(driver, True)
    time.sleep(1)
    tr.check(1267, not vl.visible(driver.find_elements(By.XPATH, rf.PUBLIC_WARNING)), "public warning still shown")
    title = driver.find_elements(By.XPATH, f"{rf.BUILDER}/label[contains(@class,'registration-more-fields-title')]")
    tr.check(1269, title and "What information would you like to capture?" in title[0].text
             and "(maximum 10 fields)" in title[0].text, "builder title")
    rows = rf.field_rows(driver) or []
    tr.check(1269, [r["label"] for r in rows] == DEFAULTS, f"rows {[r['label'] for r in rows]}")
    tr.check(1269, rf.add_field_visible(driver), "no + Add Field")
    tr.check(1270, rows and not any(r["removable"] for r in rows[:3]), "a default field has a remove button")
    langs = rf.language_options(driver)   # a new portal has only its default language
    tr.check(1315, langs is None, f"Select Language dropdown shown on a single-language portal: {langs}")
    tr.done()


# ----------------------- CUSTOM FIELDS --------------------

@pytest.mark.testrail(1288, 1289, 1290)
def test_20_inline_form(driver, tr):
    rf.open_form(driver)
    focused = driver.execute_script("return document.activeElement && document.activeElement.placeholder")
    tr.check(1288, focused == "Field Label", f"focus on {focused!r}")
    tr.check(1288, rf.current_type(driver) == "Text", f"default type {rf.current_type(driver)!r}")
    tr.check(1288, ui.exists(driver, rf.REQUIRED_BOX) and ui.exists(driver, rf.FORM_CANCEL)
             and ui.exists(driver, rf.FORM_SAVE), "Required? / Cancel / Save missing")
    opts = rf.type_options(driver)
    tr.check(1289, opts == ["Text", "Number", "Select", "Conditional-select"], f"type options {opts}")
    tr.check(1290, not rf.save_enabled(driver), "Save enabled with an empty label")
    rf.type_label(driver, "x")
    tr.check(1290, rf.save_enabled(driver), "Save still disabled after typing")
    rf.type_label(driver, "")
    rf.form_cancel(driver)
    tr.done()


@pytest.mark.testrail(1291)
def test_21_whitespace_label(driver):
    rf.open_form(driver)
    rf.type_label(driver, "   ")
    enabled = rf.save_enabled(driver)
    if enabled:
        rf.form_save(driver)
    rows = rf.labels(driver)
    blank = [r for r in rows if not r.strip()]
    if blank:
        rf.remove_field(driver, "")
    elif rf.form_open(driver):
        rf.form_cancel(driver)
    assert not enabled and not blank, f"A whitespace-only label could be saved (Save enabled={enabled}, rows={rows})."


@pytest.mark.testrail(1294, 1298)
def test_22_select_types_need_options(driver, tr):
    rf.open_form(driver)
    rf.type_label(driver, "Size")
    rf.choose_type(driver, "Select")
    tr.check(1294, rf.options_visible(driver), "no options input for Select")
    tr.check(1294, not rf.save_enabled(driver), "Save enabled for Select without options")
    rf.choose_type(driver, "Conditional-select")
    tr.check(1298, rf.options_visible(driver), "no options input for Conditional-select")
    tr.check(1298, not rf.save_enabled(driver), "Save enabled for Conditional-select without options")
    rf.choose_type(driver, "Text")
    rf.type_label(driver, "")
    rf.form_cancel(driver)
    tr.done()


@pytest.mark.testrail(1305, 1306)
def test_23_cancel(driver, tr):
    before = rf.labels(driver)
    rf.open_form(driver)
    rf.type_label(driver, "Temp")
    rf.choose_type(driver, "Select")
    rf.tick_required(driver)
    rf.form_cancel(driver)
    tr.check(1305, not rf.form_open(driver), "form still open after Cancel")
    tr.check(1305, rf.labels(driver) == before, "a row was added by Cancel")
    rf.open_form(driver)
    label = driver.find_element(By.XPATH, rf.LABEL_INPUT).get_attribute("value")
    tr.check(1306, label == "", f"label kept after Cancel: {label!r}")
    tr.check(1306, rf.current_type(driver) == "Text", f"type kept after Cancel: {rf.current_type(driver)!r}")
    tr.check(1306, not rf.required_ticked(driver), "Required? ticked after Cancel")
    tr.check(1306, not rf.options_visible(driver), "options input shown after Cancel")
    rf.type_label(driver, "")
    rf.choose_type(driver, "Text")
    rf.form_cancel(driver)
    tr.done()


@pytest.mark.testrail(1292, 1295, 1296, 1297, 1307, 1308, 1299, 1300, 1301,
                      1274, 1271, 1275, 1313)
def test_24_build_fields_and_save(driver, base_url, tr):
    """Builds every field type, saves once, and checks the payload + saved branding."""
    # Hidden 'Required?' state: tick it, cancel, then add a field with the box left unticked.
    rf.open_form(driver)
    rf.tick_required(driver)
    rf.form_cancel(driver)
    rf.add_field(driver, "Notes")

    rf.add_field(driver, "company name")
    rf.add_field(driver, "Size", "Select", options="S, M , L")
    rf.open_form(driver)
    tr.check(1308, driver.find_element(By.XPATH, rf.LABEL_INPUT).get_attribute("value") == "", "label not reset after save")
    tr.check(1308, rf.current_type(driver) == "Text", f"type not reset after save: {rf.current_type(driver)!r}")
    tr.check(1308, not rf.required_ticked(driver), "Required? not reset after save")
    rf.form_cancel(driver)
    # One field covers both option checks; the 10-field cap leaves no room for two.
    rf.add_field(driver, "Shirt", "Select", options="S,,M, S,")
    rf.add_field(driver, "Attending", "Conditional-select", options="Yes, No")
    rf.add_field(driver, "Travelling", "Conditional-select", options="Yes, No")
    rf.open_form(driver, "Attending", "Yes")
    forms = rf.open_forms(driver)
    tr.check(1301, forms == 1, f"'+ Add Field' under Attending > Yes opened {forms} inline forms")
    rf.type_label(driver, "Dietary needs")
    rf.choose_type(driver, "Text")
    rf.form_save(driver)

    rows = {r["label"]: r for r in rf.field_rows(driver)}
    tr.check(1292, "Company name" in rows, f"'Company name' row missing: {list(rows)}")
    tr.check(1295, rows.get("Size", {}).get("options") == "S, M, L", f"Size options shown as {rows.get('Size', {}).get('options')!r}")
    att = rows.get("Attending", {})
    tr.check(1299, att.get("conditional") and set(att.get("subs", {})) == {"Yes", "No"}, f"Attending block {att}")
    tr.check(1300, att.get("subs", {}).get("Yes") == ["Dietary needs"] and att.get("subs", {}).get("No") == [],
             f"Attending subs {att.get('subs')}")
    trav = rows.get("Travelling", {})
    tr.check(1301, trav.get("subs", {}).get("Yes") == [], f"sub-field leaked into Travelling > Yes: {trav.get('subs')}")
    order = rf.labels(driver)

    payload, toast = _save_next(driver)
    tr.check(1274, payload is not None, "no branding PUT captured")
    tr.check(1274, "Access Rule set successfully" in toast, f"toast {toast!r}")
    rules = (payload or {}).get("portalAccessRules") or {}
    tr.check(1271, rules.get("registrationRequired") is True and rules.get("loginRequired") is True,
             f"registrationRequired/loginRequired = {rules.get('registrationRequired')}/{rules.get('loginRequired')}")
    fields = _inputs(payload)
    company = _by_label(fields, "Company name") or {}
    tr.check(1292, company.get("inputName") == "companyName" and company.get("inputType") == "text"
             and company.get("required") is False, f"Company name payload {company}")
    size = _by_label(fields, "Size") or {}
    tr.check(1295, size.get("inputType") == "select" and size.get("values") == ["S", "M", "L"], f"Size payload {size}")
    shirt = (_by_label(fields, "Shirt") or {}).get("values") or []
    tr.check(1296, "" not in shirt, f"empty options stored: {shirt}")
    tr.check(1297, len(shirt) == len(set(shirt)), f"duplicate options stored: {shirt}")
    notes = _by_label(fields, "Notes") or {}
    tr.check(1307, notes.get("required") is False,
             f"'Notes' saved with required={notes.get('required')} although Required? was unticked")
    att_p = _by_label(fields, "Attending") or {}
    cond = att_p.get("conditionalValues") or {}
    tr.check(1299, att_p.get("inputType") == "conditional-select" and set(cond) == {"Yes", "No"}, f"Attending payload {att_p}")
    tr.check(1300, [s.get("label") for s in cond.get("Yes", [])] == ["Dietary needs"] and cond.get("No") == [],
             f"Attending conditionalValues {cond}")

    try:
        vl.wait(driver, 30).until(EC.url_contains(f"/{STATE['portal_id']}/session"))
        landed = True
    except TimeoutException:
        landed = False
    tr.check(1275, landed, f"Save & Next landed on {driver.current_url}")

    _open(driver, base_url)
    tr.check(1313, rf.labels(driver) == order, f"order after reload {rf.labels(driver)} != {order}")
    tr.done()


@pytest.mark.testrail(1277)
def test_25_saved_settings_after_reload(driver, tr):
    tr.check(1277, rf.is_on(driver, rf.REG_BLOCK), "Registration Required off after reload")
    rows = {r["label"]: r for r in rf.field_rows(driver) or []}
    for label in ("Company name", "Shirt", "Size", "Attending"):
        tr.check(1277, label in rows, f"{label} missing after reload")
    tr.check(1277, rows.get("Size", {}).get("options") == "S, M, L", f"Size options {rows.get('Size')}")
    tr.done()


@pytest.mark.testrail(1293, 1310, 1311, 1312)
def test_26_number_field_and_label_collisions(driver, base_url, tr):
    """A required Number field, then duplicate / reserved / symbol-only labels."""
    # Make room under the 10-field cap first.
    for label in ("Notes", "Shirt", "Size"):
        if label in rf.labels(driver):
            rf.remove_field(driver, label)
    rf.add_field(driver, "Employees", "Number", required=True)
    rf.add_field(driver, "Company name")
    rf.add_field(driver, "Email")
    rf.add_field(driver, "???")
    labels = rf.labels(driver)
    tr.check(1310, labels.count("Company name") == 1, f"duplicate 'Company name' accepted: {labels}")
    tr.check(1311, "Email" not in labels, "a field labelled 'Email' was accepted")
    payload, _ = _save_next(driver)
    names = [f.get("inputName") for f in _inputs(payload)]
    emp = _by_label(_inputs(payload), "Employees") or {}
    tr.check(1293, emp.get("inputType") == "number" and emp.get("required") is True, f"Employees payload {emp}")
    tr.check(1310, names.count("companyName") == 1, f"inputName companyName saved {names.count('companyName')}x")
    tr.check(1311, names.count("email") == 1, f"inputName email saved {names.count('email')}x")
    tr.check(1312, "" not in names, f"a field was saved with an empty inputName: {names}")
    _open(driver, base_url)
    email_rows = [r for r in rf.field_rows(driver) if r["label"] == "Email"]
    tr.check(1311, not email_rows or email_rows[0]["removable"],
             "the custom 'Email' field has no remove button (treated as the built-in field)")
    _reset_fields(driver, base_url)
    tr.done()


def _reset_fields(driver, base_url):
    """Registration off + save clears every field (the custom 'Email' one cannot be removed
    otherwise), then rebuild what test_27 needs: two conditional fields and a plain one."""
    rf.set_registration(driver, False)
    _save_next(driver)
    _open(driver, base_url)
    rf.set_registration(driver, True)
    rf.add_field(driver, "Company name")
    rf.add_field(driver, "Employees", "Number")
    rf.add_field(driver, "Attending", "Conditional-select", options="Yes, No")
    rf.open_form(driver, "Attending", "Yes")
    rf.type_label(driver, "Dietary needs")
    rf.choose_type(driver, "Text")
    rf.form_save(driver)
    rf.add_field(driver, "Travelling", "Conditional-select", options="Yes, No")
    _save_next(driver)


@pytest.mark.testrail(1302, 1303, 1304)
def test_27_remove_fields(driver, base_url, tr):
    _open(driver, base_url)
    rf.open_form(driver, "Travelling", "Yes")
    rf.type_label(driver, "Car")
    rf.choose_type(driver, "Text")
    rf.form_save(driver)
    rows = {r["label"]: r for r in rf.field_rows(driver)}
    before_att = rows.get("Attending", {}).get("subs", {}).get("Yes")
    rf.remove_sub_field(driver, "Travelling", "Yes", "Car")
    rows = {r["label"]: r for r in rf.field_rows(driver)}
    tr.check(1302, "Car" not in rows.get("Travelling", {}).get("subs", {}).get("Yes", []),
             f"Car still under Travelling: {rows.get('Travelling')}")
    tr.check(1302, rows.get("Attending", {}).get("subs", {}).get("Yes") == before_att,
             f"removing Travelling > Yes > Car changed Attending > Yes: {before_att} -> {rows.get('Attending', {}).get('subs')}")
    rf.remove_field(driver, "Travelling")
    tr.check(1303, "Travelling" not in rf.labels(driver), "Travelling still listed")
    rf.remove_field(driver, "Employees")
    tr.check(1304, "Employees" not in rf.labels(driver), "Employees still listed")
    payload, _ = _save_next(driver)
    names = [f.get("label") for f in _inputs(payload)]
    tr.check(1303, "Travelling" not in names, f"Travelling still saved: {names}")
    tr.check(1304, "Employees" not in names, f"Employees still saved: {names}")
    tr.done()


@pytest.mark.testrail(1309)
def test_28_max_ten_fields(driver, base_url):
    _open(driver, base_url)
    added = []
    n = 0
    while rf.add_field_visible(driver) and len(rf.labels(driver)) < 12:
        n += 1
        rf.add_field(driver, f"Extra {n}")
        added.append(f"Extra {n}")
    count = len(rf.labels(driver))
    visible = rf.add_field_visible(driver)
    for label in added:
        rf.remove_field(driver, label)
    assert count == 10 and not visible, f"Add Field stopped at {count} fields (still visible={visible})."


@pytest.mark.testrail(1278)
def test_29_save_disabled_while_saving(driver, base_url):
    _open(driver, base_url)
    vl.reset_network_log(driver)
    vl.throttle(driver, latency_ms=3000)
    try:
        rf.save_and_next(driver)
        # Poll: the button swaps its label for a spinner, so re-find it by class.
        disabled = False
        for _ in range(20):
            # The page's own Save & Next; conditional blocks have custom-save-btn buttons too.
            btns = driver.find_elements(By.XPATH, f"{rf.ROOT}//div[contains(@class,'mt-3')][contains(@class,'mb-4')]"
                                                  "/button[contains(@class,'custom-save-btn')]")
            if btns and btns[0].get_attribute("disabled") is not None:
                disabled = True
                driver.execute_script("arguments[0].click();", btns[0])
                break
            time.sleep(0.1)
        time.sleep(8)
    finally:
        vl.unthrottle(driver)
    puts = rf.branding_puts(driver, STATE["portal_id"])
    assert disabled and len(puts) == 1, f"button disabled while saving={disabled}, branding PUTs sent={len(puts)}"


@pytest.mark.testrail(1279)
def test_30_failed_save(driver, base_url, tr):
    _open(driver, base_url)
    url = driver.current_url
    vl.block_urls(driver, [f"*/branding/{STATE['portal_id']}"])
    try:
        rf.save_and_next(driver)
        toast = vl.wait_toast(driver, 15)
        time.sleep(2)
        tr.check(1279, toast and "Access Rule set successfully" not in toast, f"toast {toast!r}")
        tr.check(1279, driver.current_url == url, f"navigated away to {driver.current_url}")
        tr.check(1279, driver.find_element(By.XPATH, rf.SAVE_NEXT).is_enabled(), "Save & Next stuck disabled")
    finally:
        vl.block_urls(driver, [])
    tr.done()


# ----------------------- LOGIN TYPE PAIRING (PR #981, 8 Dec 2026) --------
#
# Login Required and the login types live on Access Management, Invite-only on Invite
# Attendees, Registration Required on Registration Access; all three write the same
# portalAccessRules. Cases C1495-C1498 (testrail_registration_access_level_cases.py).

LOGIN_SWITCH = "//div[contains(@class,'login-required-container')]//label[contains(@class,'switch')]/input"
INVITE_SWITCH = "//div[contains(@class,'invited-users-required-section')]//label[contains(@class,'switch')]/input"
SINGLE_PASSWORD = "//input[@placeholder='Single Password']"
PAGE_SAVE = "//button[contains(@class,'custom-save-btn')]"
LOGIN_TYPES = {
    "EMAIL_ONLY": "Login via Email only",
    "EMAIL_AND_PASSWORD": "Login via Email and Password",
    "PASSWORD_ONLY_WITHOUT_REGISTRATION": "Login via Single Password and Email (no registration",
    "OPEN_PORTAL_PASSWORD_ONLY": "Login via Password only (no email",
}


def _login_type_box(label):
    return (f"//div[contains(@class,'firstname-checkbox')][.//span[contains(normalize-space(),'{label}')]]"
            "//input[@type='checkbox']")


def _open_page_marker(driver, base_url, page, marker):
    _need_portal()
    vl.block_urls(driver, [])
    vl.dismiss_toast(driver)
    driver.get(f"{base_url}/{STATE['portal_id']}/{page}")
    vl.wait(driver, 90).until(EC.presence_of_element_located((By.XPATH, marker)))
    time.sleep(4)   # branding hydrates after the shell renders


def _access_mgmt(driver, base_url):
    _open_page_marker(driver, base_url, "access-management", LOGIN_SWITCH)


def _js_click_xpath(driver, xpath):
    el = driver.find_element(By.XPATH, xpath)
    ui.scroll_into_view(driver, el)
    driver.execute_script("arguments[0].click();", el)
    time.sleep(0.8)


def _set_login(driver, on):
    if driver.find_element(By.XPATH, LOGIN_SWITCH).is_selected() != on:
        _js_click_xpath(driver, LOGIN_SWITCH)


def _choose_login_type(driver, auth):
    _js_click_xpath(driver, _login_type_box(LOGIN_TYPES[auth]))
    pw = driver.find_elements(By.XPATH, SINGLE_PASSWORD)
    if pw and vl.visible(pw) and len(pw[0].get_attribute("value") or "") < 4:
        pw[0].send_keys("Auto1234")


def _page_save(driver):
    """Save & Next on Access Management / Invite Attendees; returns the saved portalAccessRules."""
    vl.reset_network_log(driver)
    _js_click_xpath(driver, PAGE_SAVE)
    rf.wait_requests(driver, f"/branding/{STATE['portal_id']}", "PUT")
    time.sleep(3)
    return _rules(driver)


@pytest.mark.testrail(1495)
def test_31_registration_on_keeps_identity_login_type(driver, base_url, tr):
    """RL2 / NA4: turning Registration Required on must not silently swap Email and Password for Email only."""
    _access_mgmt(driver, base_url)
    _set_login(driver, True)
    _choose_login_type(driver, "EMAIL_AND_PASSWORD")
    rules = _page_save(driver)
    assert rules.get("authType") == "EMAIL_AND_PASSWORD", f"precondition: Email and Password not saved ({rules})"
    _open(driver, base_url)
    rf.set_registration(driver, False)
    payload, _ = _save_next(driver)
    rules = _rules(driver)
    assert rules.get("authType") == "EMAIL_AND_PASSWORD", f"precondition: type changed when switching off ({rules})"
    _open(driver, base_url)
    rf.set_registration(driver, True)
    payload, toast = _save_next(driver)
    sent = ((payload or {}).get("portalAccessRules") or {}).get("authType")
    print(f"   Registration off -> on: authType sent {sent!r}, saved {_rules(driver).get('authType')!r}")
    tr.check(1495, sent == "EMAIL_AND_PASSWORD",
             f"RL2: turning Registration Required on changed the saved login type to {sent!r} "
             "(was EMAIL_AND_PASSWORD); the admin's tooltip says a type change deletes registered users")
    tr.done()


@pytest.mark.testrail(1496, 1497)
def test_32_no_registration_types_pairing(driver, base_url, tr):
    _access_mgmt(driver, base_url)
    _set_login(driver, True)
    for auth in ("PASSWORD_ONLY_WITHOUT_REGISTRATION", "OPEN_PORTAL_PASSWORD_ONLY"):
        _access_mgmt(driver, base_url)
        _set_login(driver, True)
        _choose_login_type(driver, auth)
        rules = _page_save(driver)
        print(f"   {auth}: saved {rules}")
        tr.check(1496, rules.get("authType") == auth and rules.get("loginRequired") and not rules.get("registrationRequired"),
                 f"{auth}: saved {rules}; expected login on, registration off")
    # C1497: Login Required can be switched off from a no-registration type
    _access_mgmt(driver, base_url)
    _set_login(driver, False)
    time.sleep(1)
    off = not driver.find_element(By.XPATH, LOGIN_SWITCH).is_selected()
    tr.check(1497, off, "Login Required switched itself back on from 'Password only (no email)'")
    _set_login(driver, True)
    _choose_login_type(driver, "EMAIL_ONLY")
    rules = _page_save(driver)
    tr.check(1496, rules.get("authType") == "EMAIL_ONLY" and rules.get("registrationRequired"),
             f"Email only did not switch registration back on: {rules}")
    tr.done()


@pytest.mark.testrail(1498)
def test_33_invite_only_replaces_no_registration_type(driver, base_url, tr):
    _access_mgmt(driver, base_url)
    _set_login(driver, True)
    _choose_login_type(driver, "OPEN_PORTAL_PASSWORD_ONLY")
    assert _page_save(driver).get("authType") == "OPEN_PORTAL_PASSWORD_ONLY", "precondition: type not saved"
    try:
        _open_page_marker(driver, base_url, "inviteuser", INVITE_SWITCH)
        if not driver.find_element(By.XPATH, INVITE_SWITCH).is_selected():
            _js_click_xpath(driver, INVITE_SWITCH)
        rules = _page_save(driver)
        print(f"   invite-only on: saved {rules}")
        tr.check(1498, rules.get("invited") and rules.get("authType") == "EMAIL_ONLY",
                 f"invite-only with 'Password only' saved {rules}; expected authType EMAIL_ONLY")
        _access_mgmt(driver, base_url)
        shown = [a for a, label in LOGIN_TYPES.items() if driver.find_elements(By.XPATH, _login_type_box(label))]
        tr.check(1498, "PASSWORD_ONLY_WITHOUT_REGISTRATION" not in shown and "OPEN_PORTAL_PASSWORD_ONLY" not in shown,
                 f"no-registration types offered under invite-only: {shown}")
    finally:
        _open_page_marker(driver, base_url, "inviteuser", INVITE_SWITCH)
        if driver.find_element(By.XPATH, INVITE_SWITCH).is_selected():
            _js_click_xpath(driver, INVITE_SWITCH)
            _page_save(driver)
        _open(driver, base_url)
        if not rf.is_on(driver, rf.REG_BLOCK):
            rf.set_registration(driver, True)
            _save_next(driver)
    tr.done()


# ----------------------- LIVE REGISTRATION ----------------

def _live_tab(driver, base_url):
    _open(driver, base_url)
    ui.js_click(driver, driver.find_element(By.XPATH, rf.tab("Live Registration")))
    vl.wait(driver, 15).until(EC.presence_of_element_located((By.XPATH, rf.LIVE_SWITCH)))
    time.sleep(1)


@pytest.mark.testrail(1332, 1348)
def test_40_live_registration_default_off(driver, base_url, tr):
    _live_tab(driver, base_url)
    tr.check(1332, not rf.live_on(driver), "Live Registration on by default")
    tr.check(1332, not vl.visible(driver.find_elements(By.XPATH, rf.LIVE_TABLE)), "table shown while off")
    header = driver.find_element(By.XPATH, rf.LIVE_HEADER).text.strip()
    tr.check(1348, header.startswith("Live Registration"), f"header {header!r}")
    tr.done()


@pytest.mark.testrail(1333, 1337, 1348, 1345)
def test_41_live_registration_on(driver, base_url, tr):
    vl.reset_network_log(driver)
    rf.click_live(driver)
    puts = rf.wait_requests(driver, "/live-registration", "PUT")
    body = rf.json_body(driver, puts[-1]) if puts else None
    tr.check(1333, body == {"status": True}, f"live-registration PUT body {body}")
    tr.check(1333, rf.live_on(driver), "switch not on")
    shown = vl.wait(driver, 15).until(lambda d: vl.visible(d.find_elements(By.XPATH, rf.LIVE_TABLE)) or False)
    tr.check(1348, shown and ui.exists(driver, rf.DOWNLOAD_BTN) and ui.exists(driver, rf.APPROVE_ALL_BTN), "buttons missing")
    time.sleep(3)
    heads = [h.text.strip() for h in driver.find_elements(By.XPATH, f"{rf.LIVE_TABLE}//th")]
    tr.check(1337, heads == ["Email", "First Name", "Last Name", "Status", "Action"], f"headers {heads}")
    tr.check(1337, vl.visible(driver.find_elements(By.XPATH, "//*[contains(normalize-space(text()),'No registration found')]")),
             "'No registration found !!' not shown")
    tr.check(1337, not driver.find_element(By.XPATH, rf.APPROVE_ALL_BTN).is_enabled(), "Approve All enabled with nobody pending")
    vl.dismiss_toast(driver)
    ui.js_click(driver, driver.find_element(By.XPATH, rf.DOWNLOAD_BTN))
    toast = vl.wait_toast(driver, 8)
    tr.check(1345, toast and "registration" in toast.lower() and "ip address" not in toast.lower(),
             f"empty-download warning reads {toast!r}")
    tr.done()


@pytest.mark.testrail(1335, 1349)
def test_42_live_registration_persisted(driver, base_url, tr):
    _live_tab(driver, base_url)
    tr.check(1335, rf.live_on(driver), "Live Registration off after reload")
    tr.check(1335, _branding(driver).get("liveRegistration") is True, "branding liveRegistration not true")
    _open(driver, base_url, "live-registration")
    text = driver.find_element(By.TAG_NAME, "body").text
    tr.check(1349, "Live Registration List" in text, "standalone page title missing")
    tr.check(1349, rf.live_on(driver), "standalone page shows the switch off")
    tr.done()


@pytest.mark.testrail(1336)
def test_43_live_registration_failed_toggle(driver, base_url, tr):
    _live_tab(driver, base_url)
    vl.block_urls(driver, ["*/live-registration"])
    try:
        vl.dismiss_toast(driver)
        rf.click_live(driver)          # on -> off, request fails
        toast = vl.wait_toast(driver, 8)
        time.sleep(1)
        shown_on = rf.live_on(driver)
    finally:
        vl.block_urls(driver, [])
    saved = _branding(driver).get("liveRegistration")
    tr.check(1336, bool(toast), "no error toast for a failed toggle")
    tr.check(1336, shown_on == saved, f"switch shows {'on' if shown_on else 'off'} but the saved value is {saved}")
    tr.done()


@pytest.mark.testrail(1334)
def test_44_live_registration_off(driver, base_url, tr):
    _live_tab(driver, base_url)
    if not rf.live_on(driver):
        rf.click_live(driver)
        time.sleep(2)
    vl.reset_network_log(driver)
    rf.click_live(driver)
    puts = rf.wait_requests(driver, "/live-registration", "PUT")
    body = rf.json_body(driver, puts[-1]) if puts else None
    tr.check(1334, body == {"status": False}, f"PUT body {body}")
    tr.check(1334, not vl.visible(driver.find_elements(By.XPATH, rf.LIVE_TABLE)), "table still shown")
    rf.click_live(driver)               # leave it on for the level cascade check (C1326)
    time.sleep(2)
    tr.done()


# ----------------------- REGISTRATION LEVEL ---------------

@pytest.mark.testrail(1322, 1323)
def test_50_level_switch_dialog_and_cancel(driver, base_url, tr):
    _open(driver, base_url)
    vl.reset_network_log(driver)
    rf.click_level(driver, "SESSION")
    dialog = rf.confirm_dialog(driver)
    tr.check(1322, dialog is not None, "no confirmation dialog")
    if dialog:
        title, body = dialog
        # PR #981: the dialog is the title alone; the radio hints state the consequences.
        tr.check(1322, title == rf.LEVEL_DIALOG["SESSION"], f"title {title!r}")
        tr.check(1322, set(rf.confirm_buttons(driver)) >= {"Switch to session level", "Cancel"}, f"buttons {rf.confirm_buttons(driver)}")
        rf.confirm_click(driver, "Cancel")
    tr.check(1323, rf.selected_level(driver) == "PORTAL", "radio moved after Cancel")
    tr.check(1323, not vl.requests(driver, "/registration-level", "PUT"), "a registration-level request was sent")
    tr.done()


@pytest.mark.testrail(1329)
def test_51_level_switch_failure(driver, base_url, tr):
    _open(driver, base_url)
    vl.block_urls(driver, ["*/registration-level"])
    try:
        vl.dismiss_toast(driver)
        rf.click_level(driver, "SESSION")
        rf.confirm_dialog(driver)
        rf.confirm_click(driver, "Switch to session level")
        toast = vl.wait_toast(driver, 10)
    finally:
        vl.block_urls(driver, [])
    tr.check(1329, toast and "per session" not in toast, f"toast {toast!r}")
    tr.check(1329, rf.selected_level(driver) == "PORTAL", "radio shows Each Session after a failed save")
    tr.check(1329, (_branding(driver).get("registrationLevel") or "PORTAL") == "PORTAL", "level changed on the server")
    tr.done()


@pytest.mark.testrail(1330)
def test_52_level_switch_in_flight_guard(driver, base_url, tr):
    """While the level PUT is in flight the dialog stays open (OK shows loading),
    so the switch cannot be clicked again; exactly one PUT is sent."""
    _open(driver, base_url)
    vl.reset_network_log(driver)
    vl.throttle(driver, latency_ms=4000)
    try:
        rf.click_level(driver, "SESSION")
        rf.confirm_dialog(driver)
        rf.confirm_click(driver, "Switch to session level", wait_closed=False)
        time.sleep(1)
        loading = driver.find_elements(By.XPATH, f"{rf.CONFIRM}//button[contains(@class,'ant-btn-loading')]")
        tr.check(1330, rf.dialogs_open(driver) == 1 and loading, "dialog closed / OK not loading while saving")
        vl.wait(driver, 30).until(lambda d: not rf.dialogs_open(d))
        time.sleep(2)
    finally:
        vl.unthrottle(driver)
    puts = vl.requests(driver, "/registration-level", "PUT")
    tr.check(1330, len(puts) == 1, f"{len(puts)} level PUT(s) sent")
    # Put the portal back at portal level for the next tests.
    if _branding(driver).get("registrationLevel") == "SESSION":
        _open(driver, base_url)
        rf.click_level(driver, "PORTAL")
        rf.confirm_dialog(driver)
        rf.confirm_click(driver, "Switch to portal level")
        time.sleep(4)
    tr.done()


@pytest.mark.testrail(1324, 1325, 1328, 1326)
def test_53_switch_to_session_level(driver, base_url, tr):
    _open(driver, base_url)
    if not rf.is_on(driver, rf.REG_BLOCK):   # registration must be on before the cascade
        rf.set_registration(driver, True)
        _save_next(driver)
        _open(driver, base_url)
    vl.reset_network_log(driver)
    vl.dismiss_toast(driver)
    rf.record_toasts(driver)
    rf.click_level(driver, "SESSION")
    rf.confirm_dialog(driver)
    rf.confirm_click(driver, "Switch to session level")
    toast = rf.wait_recorded_toast(driver)
    puts = vl.requests(driver, "/registration-level", "PUT")
    body = rf.json_body(driver, puts[-1]) if puts else None
    tr.check(1324, body == {"registrationLevel": "SESSION"}, f"PUT body {body}")
    tr.check(1324, toast == "This portal now registers visitors per session", f"toast {toast!r}")
    tr.check(1324, rf.selected_level(driver) == "SESSION", "radio not on Each Session")
    # PR #981: at Each Session the portal Registration section is hidden and Save & Next reads "Next".
    tr.check(1325, not ui.exists(driver, rf.REG_BLOCK), "portal Registration section still shown at Each Session")
    tr.check(1325, ui.exists(driver, rf.NEXT) and not ui.exists(driver, rf.SAVE_NEXT), "button is not 'Next' at Each Session")

    _open(driver, base_url)
    tr.check(1328, rf.selected_level(driver) == "SESSION", "level back on Whole Portal after reload")
    tr.check(1328, not ui.exists(driver, rf.REG_BLOCK), "portal Registration section back after reload")
    branding = _branding(driver)
    tr.check(1326, not (branding.get("portalAccessRules") or {}).get("registrationRequired"),
             "portal registrationRequired still true at session level")
    tr.check(1326, not branding.get("liveRegistration"), "liveRegistration still true at session level")
    tr.done()


SIDEBAR_DISABLED = "//div[contains(@class,'submenu-disabled')]"


@pytest.mark.testrail(1493, 1491, 1494, 1492)
def test_54_each_session_portal_pages(driver, base_url, tr):
    """At Each Session (after test_53): sidebar entries disabled (C1493), no public-access
    warning (RL4 / C1491), Invite Attendees and Access Management closed by URL (RL3 / C1494),
    Live Registration tab (RL5 / C1492)."""
    assert _branding(driver).get("registrationLevel") == "SESSION", "precondition: portal not at Each Session"
    _open(driver, base_url)
    disabled = driver.find_elements(By.XPATH, SIDEBAR_DISABLED)
    print(f"   disabled sidebar entries: {len(disabled)}")
    tr.check(1493, len(disabled) == 2, f"{len(disabled)} sidebar entries disabled (expected Invite Attendees + Access Management)")
    url = driver.current_url
    for el in disabled:
        driver.execute_script("arguments[0].click();", el)
        time.sleep(2)
    tr.check(1493, driver.current_url == url, f"clicking a disabled entry navigated to {driver.current_url}")

    tr.check(1491, not vl.visible(driver.find_elements(By.XPATH, rf.PUBLIC_WARNING)),
             "RL4: 'your portal will be publicly accessible' shown at Each Session")

    for page in ("access-management", "inviteuser"):
        driver.get(f"{base_url}/{STATE['portal_id']}/{page}")
        time.sleep(20)
        landed = driver.current_url
        body = driver.find_element(By.TAG_NAME, "body").text
        notice = "each session" in body.lower() or "per session" in body.lower()
        controls = bool(driver.find_elements(By.XPATH, PAGE_SAVE))
        print(f"   direct /{page}: landed {landed}; session notice={notice}; Save & Next shown={controls}")
        tr.check(1494, f"/{page}" not in landed or notice or not controls,
                 f"RL3: /{page} opens with full controls and no notice at Each Session")

    _open(driver, base_url)
    live = driver.find_elements(By.XPATH, rf.tab("Live Registration"))
    usable = bool(live) and live[0].get_attribute("aria-disabled") != "true"
    if usable:
        ui.js_click(driver, live[0])
        time.sleep(3)
        sw = driver.find_elements(By.XPATH, rf.LIVE_SWITCH)
        usable = bool(sw) and sw[0].is_enabled()
    print(f"   Live Registration usable at Each Session: {usable}")
    tr.check(1492, not usable, "RL5: the Live Registration tab and switch are still offered at Each Session")
    tr.done()


# ----------------------- SESSION-LEVEL REGISTRATION -------

def _session_tab(driver):
    driver.get(STATE["session_url"])
    ui.find(driver, L.manage_tab("Registration Access"), timeout=60)
    time.sleep(3)
    ui.js_click(driver, driver.find_element(By.XPATH, L.manage_tab("Registration Access")))
    time.sleep(3)


@pytest.mark.testrail(1350)
def test_60_create_session(driver, base_url):
    _need_portal()
    wait = WebDriverWait(driver, 30)
    driver.get(f"{base_url}/{STATE['portal_id']}/session")
    time.sleep(6)
    flow.create_webcast(driver, wait, SESSION_TITLE)
    flow.activate_and_open_manage(driver, wait, SESSION_TITLE)
    ui.find(driver, L.manage_tab("Webcast details"), timeout=60)
    time.sleep(3)
    STATE["session_url"] = driver.current_url
    # The tab labels are upper-cased by CSS, so compare case-insensitively.
    tabs = [t.text.strip().lower() for t in driver.find_elements(By.XPATH, "//button[@role='tab']") if t.is_displayed()]
    assert "registration access" in tabs, f"No Registration Access tab on a new-wizard session: {tabs}"


@pytest.mark.testrail(1353, 1354, 1355)
def test_61_session_tab_at_session_level(driver, tr):
    if not STATE["session_url"]:
        pytest.skip("No session (test_60 failed).")
    _session_tab(driver)
    subs = [t.text.strip() for t in driver.find_elements(By.XPATH, "//div[@role='tab']") if t.is_displayed()]
    tr.check(1353, "Registration Access" in subs and "Invitees" in subs, f"sub-tabs {subs}")
    tr.check(1353, ui.exists(driver, rf.SESSION_SAVE), "no Save button")
    sub = driver.find_elements(By.XPATH, f"{rf.REG_BLOCK}//span[contains(@class,'sub-title')]")
    tr.check(1354, sub and sub[0].text.strip() == "Attendees will need to register to access this session",
             f"subtitle {sub[0].text.strip() if sub else None!r}")
    invitees = driver.find_elements(By.XPATH, rf.tab("Invitees"))
    tr.check(1355, invitees and invitees[0].get_attribute("aria-disabled") == "true", "Invitees not disabled")
    tr.done()


@pytest.mark.testrail(1356, 1358, 1357)
def test_62_session_save_reload_and_open(driver, tr):
    if not STATE["session_url"]:
        pytest.skip("No session (test_60 failed).")
    _session_tab(driver)
    rf.set_registration(driver, True)
    rf.add_field(driver, "Company")
    vl.reset_network_log(driver)
    vl.dismiss_toast(driver)
    rf.record_toasts(driver)
    ui.js_click(driver, driver.find_element(By.XPATH, rf.SESSION_SAVE))
    toast = rf.wait_recorded_toast(driver, 20)
    rules = rf.wait_requests(driver, "/access-rules", "PUT")
    body = rf.json_body(driver, rules[-1]) if rules else None
    tr.check(1356, body and body.get("sessionLevelRegistration") is True and body.get("registrationRequired") is True
             and body.get("loginRequired") is True and body.get("invited") is False and body.get("authType"),
             f"access-rules body {body}")
    fields = rf.wait_requests(driver, "/additional-fields-multilanguage", "PUT")
    fbody = rf.json_body(driver, fields[-1]) if fields else None
    default = list((fbody or {}).values())[0] if fbody else []
    tr.check(1356, [f.get("label") for f in default][-1:] == ["Company"] and len(default) == 4, f"fields body {fbody}")
    tr.check(1356, toast == "Session access rules updated successfully", f"toast {toast!r}")

    _session_tab(driver)
    tr.check(1358, rf.is_on(driver, rf.REG_BLOCK), "Registration Required off after reload")
    tr.check(1358, "Company" in rf.labels(driver), f"fields after reload {rf.labels(driver)}")

    rf.set_registration(driver, False)
    vl.reset_network_log(driver)
    ui.js_click(driver, driver.find_element(By.XPATH, rf.SESSION_SAVE))
    vl.wait_toast(driver, 20)
    tr.check(1357, rf.wait_requests(driver, "/access-rules", "DELETE"), "no DELETE access-rules")
    tr.check(1357, not vl.requests(driver, "/access-rules", "PUT"), "a PUT access-rules was sent for an open session")
    tr.done()


@pytest.mark.testrail(1327)
def test_63_switch_back_to_portal_level(driver, base_url, tr):
    _open(driver, base_url)
    vl.reset_network_log(driver)
    vl.dismiss_toast(driver)
    rf.record_toasts(driver)
    rf.click_level(driver, "PORTAL")
    dialog = rf.confirm_dialog(driver)
    tr.check(1327, dialog and dialog[0] == rf.LEVEL_DIALOG["PORTAL"], f"dialog {dialog}")
    rf.confirm_click(driver, "Switch to portal level")
    toast = rf.wait_recorded_toast(driver)
    puts = vl.requests(driver, "/registration-level", "PUT")
    body = rf.json_body(driver, puts[-1]) if puts else None
    tr.check(1327, body == {"registrationLevel": "PORTAL"}, f"PUT body {body}")
    tr.check(1327, toast == "This portal now registers visitors once for the whole portal",
             f"toast {toast!r} (all toasts: {rf.toasts(driver)})")
    tr.check(1327, rf.selected_level(driver) == "PORTAL", "radio not back on Whole Portal")
    tr.check(1327, ui.exists(driver, rf.REG_BLOCK), "portal Registration section not shown again")
    tr.done()


@pytest.mark.testrail(1352)
def test_64_session_tab_at_portal_level(driver, tr):
    if not STATE["session_url"]:
        pytest.skip("No session (test_60 failed).")
    _session_tab(driver)
    info = driver.find_elements(By.XPATH, "//div[contains(@class,'ant-alert')][contains(normalize-space(),'registers visitors once for the whole portal')]")
    tr.check(1352, vl.visible(info), "info box missing")
    tr.check(1352, ui.exists(driver, rf.SESSION_LEVEL_BLOCK) and not rf.is_on(driver, rf.SESSION_LEVEL_BLOCK),
             "Session-level Configuration switch missing or on")
    tr.check(1352, not ui.exists(driver, rf.REG_BLOCK) and not ui.exists(driver, rf.SESSION_SAVE),
             "registration settings / Save shown at portal level")
    tr.done()


@pytest.mark.testrail(1490)
def test_65_back_to_whole_portal_shows_backend_state(driver, base_url, tr):
    """RL1 / CONST-2348: Whole Portal -> Each Session -> Whole Portal without a reload must not
    show (and re-save) the Registration Required the backend turned off."""
    _open(driver, base_url)
    if rf.selected_level(driver) != "PORTAL":
        rf.click_level(driver, "PORTAL")
        rf.confirm_click(driver, "Switch to portal level")
        _open(driver, base_url)
    if not rf.is_on(driver, rf.REG_BLOCK):
        rf.set_registration(driver, True)
        _save_next(driver)
        _open(driver, base_url)
    assert _rules(driver).get("registrationRequired"), "precondition: registration not saved on"
    for level, ok in (("SESSION", "Switch to session level"), ("PORTAL", "Switch to portal level")):
        rf.click_level(driver, level)
        rf.confirm_dialog(driver)
        rf.confirm_click(driver, ok)
        time.sleep(4)
    backend = bool(_rules(driver).get("registrationRequired"))
    shown = ui.exists(driver, rf.REG_BLOCK) and rf.is_on(driver, rf.REG_BLOCK)
    warning = vl.visible(driver.find_elements(By.XPATH, rf.PUBLIC_WARNING))
    print(f"   after Each Session -> Whole Portal (no reload): backend registrationRequired={backend}; "
          f"page shows ON={shown}; public warning={bool(warning)}")
    tr.check(1490, shown == backend,
             f"RL1: the backend has registrationRequired={backend}, the page shows Registration Required "
             f"{'ON' if shown else 'OFF'} (stale redux after the level change)")
    if shown and not backend:
        payload, _ = _save_next(driver)
        resent = ((payload or {}).get("portalAccessRules") or {}).get("registrationRequired")
        print(f"   Save & Next then sends registrationRequired={resent}")
        tr.check(1490, not resent, "RL1: Save & Next silently switched portal registration back on")
    tr.done()


# ----------------------- CROSS-PORTAL LEAK ----------------

@pytest.mark.testrail(1273)
def test_70_registration_off_clears_fields(driver, base_url, tr):
    _open(driver, base_url)
    if not rf.is_on(driver, rf.REG_BLOCK):
        rf.set_registration(driver, True)
        rf.add_field(driver, "Company leak")
        _save_next(driver)
        _open(driver, base_url)
    rf.set_registration(driver, False)
    payload, _ = _save_next(driver)
    rules = (payload or {}).get("portalAccessRules") or {}
    tr.check(1273, rules.get("registrationRequired") is False and rules.get("loginRequired") is False,
             f"flags {rules.get('registrationRequired')}/{rules.get('loginRequired')}")
    tr.check(1273, rules.get("registrationInputs") == [], f"registrationInputs {rules.get('registrationInputs')}")
    # Turn it on again with a custom field, so portal A has something to leak.
    _open(driver, base_url)
    rf.set_registration(driver, True)
    if "Company leak" not in rf.labels(driver):
        rf.add_field(driver, "Company leak")
    _save_next(driver)
    tr.done()


@pytest.mark.testrail(1282)
def test_71_settings_do_not_leak_into_another_portal(driver, base_url, config):
    """Open portal A, then reach a NEW portal B by in-app navigation only (redux kept)."""
    _open(driver, base_url)
    assert rf.is_on(driver, rf.REG_BLOCK) and "Company leak" in rf.labels(driver), "portal A is not set up"
    # From here on only in-app navigation: a reload would clear redux and hide a leak.
    ui.js_click(driver, vl.wait(driver).until(EC.presence_of_element_located(
        (By.XPATH, "//div[normalize-space()='Organization']"))))
    vl.wait(driver, 15).until(EC.url_contains("/organization"))
    org_flow.open_organization(driver, config["portal_org"])
    buttons = vl.wait(driver).until(lambda d: d.find_elements(By.CSS_SELECTOR, "td.portal-view-button") or False)
    for button in buttons:
        cell = button.find_elements(By.XPATH, "./preceding-sibling::td[2]")
        if cell and cell[0].text.strip() == CONTEXT["client"]:
            ui.js_click(driver, button)
            break
    vl.wait(driver).until(EC.presence_of_element_located((By.XPATH, "//div[@class='con-title'][normalize-space()='Portals']")))
    time.sleep(3)
    STATE["portal_b"] = _create_portal(driver, config, PORTAL_B)
    rf.spa_push(driver, f"/{STATE['portal_b']}/usermanagement")
    vl.wait(driver, 30).until(EC.presence_of_element_located((By.XPATH, rf.ROOT)))
    time.sleep(6)
    shown_on = rf.is_on(driver, rf.REG_BLOCK)
    shown = rf.labels(driver) if shown_on else []
    saved = _rules(driver, STATE["portal_b"])
    assert not shown_on and "Company leak" not in shown, (
        f"New portal B shows portal A's settings: Registration Required={shown_on}, fields={shown}; "
        f"B's saved rules: {saved}")


# ----------------------- CLEANUP --------------------------

def _delete_portal_card(driver, name):
    """HARD GUARD: refuses any portal this run did not create."""
    if name not in CREATED_PORTALS:
        pytest.fail(f"REFUSING to delete '{name}' - not created by this run.")
    box = driver.find_element(By.CSS_SELECTOR, "input.connect-studio-search-input-small")
    box.send_keys(Keys.CONTROL, "a")
    box.send_keys(Keys.BACKSPACE)
    box.send_keys(name)
    time.sleep(4)
    card = vl.wait(driver).until(EC.presence_of_element_located((
        By.XPATH, "//div[contains(@class,'portal-list-card')]"
                  f"[.//div[contains(@class,'portal-name-text')][normalize-space()='{name}']]")))
    ui.js_click(driver, card.find_element(By.CSS_SELECTOR, ".delete-portal"))
    ui.js_click(driver, vl.wait(driver).until(EC.element_to_be_clickable((
        By.XPATH, "//div[contains(@class,'ant-modal')][.//div[normalize-space()='Confirmation']]"
                  "//button[normalize-space()='Confirm']"))))
    vl.wait(driver, 60).until(EC.invisibility_of_element_located((By.CSS_SELECTOR, ".ant-modal-mask")))
    time.sleep(3)


def test_99_cleanup_and_baseline_intact(driver):
    if not CREATED_PORTALS:
        pytest.skip("Nothing was created.")
    if os.getenv("REG_KEEP_PORTALS"):
        pytest.skip(f"REG_KEEP_PORTALS set - keeping {sorted(CREATED_PORTALS)}")
    vl.block_urls(driver, [])
    driver.get(CONTEXT["portal_list_url"])
    vl.wait(driver).until(EC.presence_of_element_located(
        (By.XPATH, "//div[@class='con-title'][normalize-space()='Portals']")))
    time.sleep(3)
    for name in sorted(CREATED_PORTALS):
        _delete_portal_card(driver, name)
    box = driver.find_element(By.CSS_SELECTOR, "input.connect-studio-search-input-small")
    box.send_keys(Keys.CONTROL, "a")
    box.send_keys(Keys.BACKSPACE)
    time.sleep(4)
    names = [e.text.strip() for e in driver.find_elements(By.CSS_SELECTOR, ".portal-name-text")]
    assert not CREATED_PORTALS & set(names), "A run portal is still listed."
    missing = [n for n in PORTAL_BASELINE if n not in names]
    assert not missing, f"Pre-existing portals missing after cleanup: {missing}"
