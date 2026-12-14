"""Create (or reuse) the dev portal that 07_registration_language_test.py runs against.

07_ needs a PORTAL-level portal with registration on, a REQUIRED extra field in the default
language and a DIFFERENT required extra field in an additional language (TestRail S8 section
309 preconditions). No dev portal had that, so this sets one up and records it in
reg_language_state.json:

    Automated Registration Language Portal  (Automated Test ORG, automation@ account)
      languages : en (default) + es
      access    : PORTAL level, Registration Required, Email only
      fields    : en -> core + 'Company' (required); es -> 'Pais' (required)
      home page : open from a week ago to a year ahead

Not collected by a plain `pytest` run (the file name doesn't match *_test.py). Run it explicitly;
it is idempotent (reuses the stored portal, re-applies the configuration):

    HEADLESS=1 ..\\venv\\Scripts\\python -m pytest -v -s setup_registration_language_portal.py --env=dev --no-testrail

Then point 07_ at it (the setup prints the line):

    REG_PORTAL_URL=<attendee url> REG_LANGUAGES=en,es REG_EMAIL='qa-reglang-{id}@example.com' \\
        ..\\venv\\Scripts\\python -m pytest -v -s 07_registration_language_test.py --env=dev
"""

import datetime
import importlib.util
import json
import os
import time

import pytest
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

import video_library_flow as vl

_spec = importlib.util.spec_from_file_location(
    "admin_reg_suite_setup", os.path.join(os.path.dirname(__file__), "09_admin_registration_test.py"))
adm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(adm)

STATE_FILE = os.path.join(os.path.dirname(__file__), "reg_language_state.json")
PORTAL_NAME = "Automated Registration Language Portal"
DEFAULT_LANG, EXTRA_LANG = "en", "es"
DEFAULT_EXTRA = {"label": "Company", "inputName": "company", "inputType": "text", "required": True,
                 "values": None, "conditionalValues": None}
LANG_EXTRA = {"label": "País", "inputName": "pais", "inputType": "text", "required": True,
              "values": None, "conditionalValues": None}

S = {"portal_id": None, "org_id": None, "client_id": None, "branding_api": None, "attendee_url": None}


def _load():
    if os.path.exists(STATE_FILE):
        S.update(json.load(open(STATE_FILE, encoding="utf-8")))


def _save():
    json.dump(S, open(STATE_FILE, "w", encoding="utf-8"), indent=1)


@pytest.fixture(autouse=True)
def _dev_only(request):
    if request.config.getoption("--env") == "prod":
        pytest.skip("Dev only.")


@pytest.fixture(scope="module")
def driver():
    spec = importlib.util.spec_from_file_location(
        "sessreg_chrome", os.path.join(os.path.dirname(__file__), "10_session_registration_test.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    drv = mod.chrome()
    yield drv
    drv.quit()


@pytest.fixture(scope="module")
def base_url(request, config):
    return (request.config.getoption("--base-url") or config["url_org"]).rstrip("/")


def api(driver, method, url, body=None, form=None):
    return vl.api(driver, method, url, json_body=body, form=form)


def branding_put_url():
    root = S["branding_api"].rsplit("/branding", 1)[0]
    return f"{root}/org/{S['org_id']}/client/{S['client_id']}/branding/{S['portal_id']}"


def branding(driver):
    res = api(driver, "GET", f"{S['branding_api']}/{S['portal_id']}")
    assert res["status"] == 200, f"branding GET {res}"
    return res["body"]


def test_01_login(driver, base_url, config):
    _load()
    driver.get(base_url)
    vl.wait(driver, 60).until(EC.presence_of_element_located((By.ID, "email"))).send_keys(config["email_org"])
    driver.find_element(By.ID, "password").send_keys(config["password_org"])
    driver.find_element(By.CLASS_NAME, "login-button").click()
    try:
        vl.wait(driver, 60).until(EC.presence_of_element_located((By.CLASS_NAME, "header-title")))
    except TimeoutException:
        pytest.fail(f"Login failed. {vl.dump(driver, 'reglang_login')}")


def test_02_portal(driver, base_url, config):
    if S["portal_id"]:
        driver.get(f"{base_url}/{S['portal_id']}/usermanagement")
        time.sleep(6)
        if "/usermanagement" in driver.current_url:
            print(f"   Reusing portal {S['portal_id']}")
            adm.STATE["portal_id"] = S["portal_id"]
            return
        pytest.fail(f"Could not open the stored portal {S['portal_id']} (now on {driver.current_url}). "
                    "If it is really gone, clear portal_id in reg_language_state.json.")
    adm._open_client_portals(driver, config)
    S["portal_id"] = adm._create_portal(driver, config, PORTAL_NAME)
    adm.STATE["portal_id"] = S["portal_id"]
    _save()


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
    host = os.getenv("SESSION_PORTAL_HOST", "https://connectstudio-portal-dev.world-television.com")
    S["attendee_url"] = f"{host.rstrip('/')}/{pid}"
    _save()
    print(f"   org={S['org_id']} client={S['client_id']} default language={b.get('portalLanguage')} "
          f"level={b.get('registrationLevel')}")


def test_04_open_home_page(driver):
    """A new portal shows 'not open yet' until the home page dates are set (multipart PUT, YYYY-MM-DD)."""
    url = (f"{S['branding_api'].split('/branding/')[0]}/homepage/api/v1/org/{S['org_id']}"
           f"/client/{S['client_id']}/portal/{S['portal_id']}")
    hp = api(driver, "GET", url)
    assert hp["status"] == 200, f"homepage GET {hp}"
    body, today = hp["body"], datetime.date.today()
    if body.get("date") and body.get("closingDate") and body["date"] <= str(today) <= body["closingDate"]:
        return
    data = {k: body.get(k) for k in ("organizationId", "clientId", "eventName", "homepageButton",
                                     "homepageButtonLink")}
    data.update(date=str(today - datetime.timedelta(days=7)), closingDate=str(today + datetime.timedelta(days=365)),
                homepageActive=bool(body.get("homepageActive")), subTitle=body.get("subTitle") or "",
                eventIntroduction=body.get("eventIntroduction") or "")
    res = api(driver, "PUT", url, form={"data": json.dumps(data)})
    assert res["status"] in (200, 201), f"homepage PUT {res}"


def test_05_languages_and_registration(driver):
    b = branding(driver)
    if b.get("registrationLevel") == "SESSION":
        res = api(driver, "PUT", f"{branding_put_url()}/registration-level",
                  {"registrationLevel": "PORTAL"})
        assert res["status"] in (200, 201, 204), f"registration-level PORTAL {res}"
    default = b.get("portalLanguage") or DEFAULT_LANG
    assert default == DEFAULT_LANG, f"portal default language is {default!r}, expected {DEFAULT_LANG!r}"
    rules = dict(b.get("portalAccessRules") or {})
    core = [f for f in (rules.get("registrationInputs") or [])
            if f.get("inputName") in ("firstName", "lastName", "email")]
    if len(core) < 3:
        core = [{"label": "First Name", "inputName": "firstName", "inputType": "text", "required": True},
                {"label": "Last Name", "inputName": "lastName", "inputType": "text", "required": True},
                {"label": "Email", "inputName": "email", "inputType": "email", "required": True}]
    rules.update(enableSessionTracking=False, authType="EMAIL_ONLY", registrationRequired=True,
                 loginRequired=False, invited=False, registrationInputs=core + [DEFAULT_EXTRA])
    data = {"portalSelectedLanguages": [EXTRA_LANG], "portalAccessRules": rules,
            "isConfirmationEnable": b.get("isConfirmationEnable") is not False,
            "darkModeEnabled": bool(b.get("darkModeEnabled")), "noBotChatEnable": bool(b.get("noBotChatEnable"))}
    res = api(driver, "PUT", branding_put_url(), form={"data": json.dumps(data)})
    assert res["status"] in (200, 201), f"branding PUT {res}"
    res = api(driver, "PUT", f"{branding_put_url()}/additional-fields-multilanguage", {EXTRA_LANG: [LANG_EXTRA]})
    assert res["status"] in (200, 201, 204), f"additional-fields-multilanguage PUT {res}"
    after = branding(driver)
    ar = after.get("portalAccessRules") or {}
    print(f"   languages: {after.get('portalLanguage')} + {after.get('portalSelectedLanguages')}; "
          f"level={after.get('registrationLevel')}; registration={ar.get('registrationRequired')} "
          f"{ar.get('authType')}; en fields={[f.get('inputName') for f in ar.get('registrationInputs') or []]}")
    assert after.get("portalSelectedLanguages") == [EXTRA_LANG]
    assert ar.get("registrationRequired") is True
    assert after.get("registrationLevel") != "SESSION"


def test_06_attendee_forms(config):
    """Both language pages render their own required extra field."""
    spec = importlib.util.spec_from_file_location(
        "sessreg_chrome2", os.path.join(os.path.dirname(__file__), "10_session_registration_test.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    v = mod.chrome()
    try:
        host, pid = S["attendee_url"].rsplit("/", 1)
        seen = {}
        for lang in (DEFAULT_LANG, EXTRA_LANG):
            v.delete_all_cookies()
            v.get(f"{host}/{lang}/{pid}/registration")
            time.sleep(12)
            seen[lang] = [e.get_attribute("name") for e in v.find_elements(By.CSS_SELECTOR, "form input[name]")]
        print(f"   /en fields: {seen[DEFAULT_LANG]}\n   /es fields: {seen[EXTRA_LANG]}")
        assert "company" in seen[DEFAULT_LANG], f"/en form lacks Company: {seen[DEFAULT_LANG]}"
        assert "pais" in seen[EXTRA_LANG], f"/es form lacks País: {seen[EXTRA_LANG]}"
    finally:
        v.quit()
    print(f"\n   07_ settings:\n   REG_PORTAL_URL={S['attendee_url']} REG_LANGUAGES={DEFAULT_LANG},{EXTRA_LANG} "
          "REG_EMAIL='qa-reglang-{id}@example.com'")
