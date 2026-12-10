"""Portal registration in every portal language (TestRail suite 8, section 309).

Regression guard for the defect where the registration page in a NON-default
language validated the default language's field list instead of the fields it
showed (useRegistrationScope.js `schemaFields`). On /en the form required the
Spanish-only 'País' field, which is never on the page, so every English submit
failed with "Please complete all fields before proceeding" and no field outlined.
The unit-level guard lives in the portal repo:
jest/__test__/components/Theme/Shared/AuthScope/languageRegistration.test.js.

This suite drives a REAL deployed portal, so it also catches config/data shapes
the unit test does not model. It reads the form instead of hard-coding fields:
every visible input is filled by its react-hook-form `name`, so it works on any
portal whose registration form has been set up per language.

Setup — PyTestBasics/.env (dev names shown; prod reads the *_PROD variant):

    REG_PORTAL_URL=https://<portal-host>/<portalID>   # no locale segment
    REG_LANGUAGES=es,en          # FIRST = the portal's default language
    REG_EMAIL=qa+reg-{id}@yourdomain.com   # {id} is replaced per registration

For the full check the portal must have a REQUIRED extra field in the default
language and different REQUIRED extras in each additional language (TestRail
section 309's preconditions). Without REG_PORTAL_URL the whole module is skipped.

    ..\\venv\\Scripts\\pytest -v 07_registration_language_test.py --env=dev ^
        --testrail-out=registration_language_results.json ^
        --html=report_registration_language.html --self-contained-html
    python testrail_upload.py registration_language_results.json --suite-id 8 ^
        --name "Registration languages - dev - automated"

!! Every successful run REGISTERS one attendee per language (and the portal sends
   them an email). Use plus-addressed emails and prefer a dedicated test portal.

HEADLESS defaults to on (HEADED=1 for a visible browser). Each test gets a fresh
browser: a successful registration may sign the attendee in, and the
registration page then redirects away.
"""

import os
import re
import time
import uuid
from urllib.parse import urlsplit

import pytest
from dotenv import load_dotenv
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait

import ui

load_dotenv()

SUITE = 8
RUN_ID = uuid.uuid4().hex[:6]

# TestRail cases, section 309 'Language-Specific Registration Fields' (+ C273).
C_RENDER = 273             # Check the language-specific registration fields
C_ADDITIONAL_OK = 1254     # additional-language page registers with its own fields
C_NO_PHANTOM_ERROR = 1255  # error toast only with a visible field flagged
C_ADDITIONAL_REQUIRED = 1256
C_DEFAULT_OK = 1257
C_DEFAULT_REQUIRED = 1258
C_EVERY_ADDITIONAL = 1259
C_ODD_LAYOUT = 1265

CORE = ("firstName", "lastName", "email")
FORM = "//form[.//button[@type='submit']]"
# Default outlines an invalid field with one class, Material and Modern with another.
ERROR_CSS = ", ".join(f".{c}[name], .{c} [name]" for c in ("registration-field-error", "field-error"))
SUCCESS = (By.CSS_SELECTOR, ".registration-success-header")
SUBMIT_TIMEOUT = 25


# ----------------------- PARAMETRISATION ------------------------

def _env(config, name):
    """NAME on dev, NAME_PROD on prod — no cross-env fallback for the portal or email."""
    suffix = "_PROD" if config.getoption("--env") == "prod" else ""
    return os.getenv(f"{name}{suffix}")


def _languages(config):
    raw = _env(config, "REG_LANGUAGES") or os.getenv("REG_LANGUAGES") or "es,en"
    return [code.strip() for code in raw.split(",") if code.strip()]


def pytest_generate_tests(metafunc):
    """One run per portal language; each run reports to its own TestRail cases."""
    if "lang" not in metafunc.fixturenames:
        return
    codes = _languages(metafunc.config)
    default, additional = codes[0], codes[1:]
    cases_for = getattr(metafunc.function, "_cases", {})
    params = []
    for code in codes:
        role = "default" if code == default else "additional"
        ids = cases_for.get(role, ())
        marks = [pytest.mark.testrail(*ids, suite=SUITE)] if ids else []
        params.append(pytest.param(code, role, marks=marks, id=f"{code}-{role}"))
    if not additional:
        params.append(pytest.param(None, "additional", id="no-additional-language",
                                   marks=pytest.mark.skip("REG_LANGUAGES lists no additional language")))
    metafunc.parametrize("lang,role", params)


def cases(default=(), additional=()):
    """Attach the TestRail case ids per language role to a test function."""
    def wrap(fn):
        fn._cases = {"default": tuple(default), "additional": tuple(additional)}
        return fn
    return wrap


# ----------------------- FIXTURES ------------------------

@pytest.fixture(scope="module")
def portal(request):
    url = _env(request.config, "REG_PORTAL_URL")
    if not url:
        pytest.skip("REG_PORTAL_URL is not set — see the module docstring")
    parts = urlsplit(url.rstrip("/"))
    return {"origin": f"{parts.scheme}://{parts.netloc}", "path": parts.path}


@pytest.fixture(scope="module")
def email_template(request):
    return _env(request.config, "REG_EMAIL")


@pytest.fixture
def driver():
    options = Options()
    if os.getenv("HEADED", "").lower() not in ("1", "true", "yes"):
        options.add_argument("--headless=new")
    for arg in ("--window-size=1920,1080", "--disable-gpu", "--no-sandbox",
                "--disable-dev-shm-usage", "--disable-extensions", "--remote-allow-origins=*"):
        options.add_argument(arg)
    driver_path = os.getenv("DRIVER")
    drv = (webdriver.Chrome(service=Service(driver_path), options=options)
           if driver_path and os.path.exists(driver_path) else webdriver.Chrome(options=options))
    drv.implicitly_wait(0)
    yield drv
    drv.quit()


# ----------------------- PAGE HELPERS ------------------------

def fail(driver, message):
    """Save a screenshot + DOM next to the other failure_* dumps, then fail."""
    name = os.environ.get("PYTEST_CURRENT_TEST", "reg").split(" ")[0].split("::")[-1]
    name = "failure_reg_" + re.sub(r"[^A-Za-z0-9_-]+", "_", name)
    try:
        driver.save_screenshot(f"{name}.png")
        with open(f"{name}.html", "w", encoding="utf-8") as fh:
            fh.write(driver.page_source)
    except WebDriverException:
        pass
    pytest.fail(message)


def open_registration(driver, portal, lang):
    driver.get(f"{portal['origin']}/{lang}{portal['path']}/registration")
    try:
        WebDriverWait(driver, 40).until(
            lambda d: d.find_elements(By.CSS_SELECTOR, "input[name='firstName']"))
    except Exception:
        fail(driver, f"/{lang} registration form never rendered (url now {driver.current_url}). "
                    "Is registration enabled on this portal?")
    time.sleep(1)  # let react-hook-form finish registering every input


def form(driver):
    return driver.find_element(By.XPATH, FORM)


def visible_fields(driver):
    """name -> element for every visible registrable control on the form."""
    fields = {}
    for el in form(driver).find_elements(By.CSS_SELECTOR, "input[name], select[name]"):
        name = el.get_attribute("name")
        kind = (el.get_attribute("type") or "").lower()
        if name == "agree" or kind == "checkbox" or not el.is_displayed() and kind != "radio":
            continue
        fields.setdefault(name, []).append(el)
    return fields


def is_required(elements):
    el = elements[0]
    if el.tag_name == "select":
        hidden = el.find_elements(By.CSS_SELECTOR, "option[hidden]")
        return bool(hidden) and hidden[0].get_attribute("textContent").strip().endswith("*")
    return (el.get_attribute("placeholder") or "").strip().endswith("*")


def custom_required_text(driver):
    """Name of a required, non-core free-text field, or None."""
    for name, els in visible_fields(driver).items():
        el = els[0]
        if name in CORE or el.tag_name != "input" or el.get_attribute("type") not in ("text", None, ""):
            continue
        if is_required(els):
            return name
    return None


def fill(driver, email, skip=(), numeric=()):
    """Fill every visible field except `skip`. Re-scans so conditional fields appear."""
    for _ in range(3):
        changed = False
        for name, els in visible_fields(driver).items():
            if name in skip:
                continue
            el = els[0]
            kind = (el.get_attribute("type") or "").lower()
            if el.tag_name == "select":
                select = Select(el)
                if not select.first_selected_option.get_attribute("value"):
                    options = [o for o in select.options if o.get_attribute("value")]
                    if options:
                        select.select_by_value(options[0].get_attribute("value"))
                        changed = True
            elif kind == "radio":
                if not any(r.is_selected() for r in els):
                    ui.js_click(driver, els[0])
                    changed = True
            elif not el.get_attribute("value") or name in numeric:
                value = ("1" if name in numeric else
                         email if name == "email" else
                         "Automation1!" if kind == "password" else
                         "Automation")
                el.clear()
                el.send_keys(value)
                changed = True
        if not changed:
            break
        time.sleep(0.5)


def accept_and_submit(driver):
    box = form(driver).find_element(By.CSS_SELECTOR, "input[type='checkbox']")
    if not box.is_selected():
        ui.js_click(driver, box)
    ui.js_click(driver, form(driver).find_element(By.XPATH, ".//button[@type='submit']"))


def flagged_fields(driver):
    return [el.get_attribute("name") for el in
            form(driver).find_elements(By.CSS_SELECTOR, ERROR_CSS)
            if el.is_displayed() or el.get_attribute("type") == "radio"]


def toast_text(driver):
    return driver.execute_script(
        "return Array.from(document.querySelectorAll('.swal2-container'))"
        ".map(e => e.textContent.trim()).join(' | ');") or ""


def outcome(driver, timeout=SUBMIT_TIMEOUT):
    """Wait for the submit to settle: ('success'|'rejected'|'timeout', detail)."""
    start_url = driver.current_url
    end = time.time() + timeout
    while time.time() < end:
        if driver.find_elements(*SUCCESS):
            return "success", "success screen"
        if "/registration" not in driver.current_url and driver.current_url != start_url:
            return "success", f"redirected to {driver.current_url}"
        text = toast_text(driver)
        if text or flagged_fields(driver):
            time.sleep(0.5)  # let the error toast text and the field classes land together
            # 11 Dec 2026: the portal now shows a success toast (any language) before or instead of
            # the success screen; only an error toast or an outlined field is a rejection.
            if success_toast(driver) and not flagged_fields(driver):
                return "success", f"success toast: {toast_text(driver)!r}"
            return "rejected", toast_text(driver)
        time.sleep(0.25)
    if success_toast(driver):
        return "success", f"success toast: {toast_text(driver)!r}"
    return "timeout", toast_text(driver)


def success_toast(driver):
    """True when the SweetAlert toast carries the success icon (language-independent)."""
    return bool(driver.execute_script(
        "return Array.from(document.querySelectorAll('.swal2-container .swal2-icon.swal2-success'))"
        ".some(e => getComputedStyle(e).display !== 'none');"))


def register_all(driver, email):
    """Fill everything and submit; retry once with digits in any flagged field
    (number-type fields render as plain text inputs)."""
    fill(driver, email)
    accept_and_submit(driver)
    state, detail = outcome(driver)
    if state == "rejected" and flagged_fields(driver):
        flagged = set(flagged_fields(driver))
        fill(driver, email, numeric=flagged)
        accept_and_submit(driver)
        state, detail = outcome(driver)
    return state, detail


def new_email(template, lang):
    if not template:
        pytest.skip("REG_EMAIL is not set — needed for a real registration")
    return template.format(id=f"{lang}-{RUN_ID}-{uuid.uuid4().hex[:4]}")


# ----------------------- TESTS ------------------------

@cases(additional=[C_RENDER])
def test_01_form_shows_core_fields(driver, portal, lang, role):
    """First name, last name and email are on the form in every language."""
    open_registration(driver, portal, lang)
    names = visible_fields(driver)
    missing = [n for n in CORE if n not in names]
    if missing:
        fail(driver, f"/{lang} registration is missing core field(s) {missing}; shown: {sorted(names)}")


@cases(default=[C_DEFAULT_REQUIRED], additional=[C_ADDITIONAL_REQUIRED])
def test_02_empty_required_extra_blocks_submit(driver, portal, lang, role, email_template):
    """A required field of THIS language's form, left empty, blocks the submit
    and is the field outlined in red."""
    open_registration(driver, portal, lang)
    target = custom_required_text(driver)
    if not target:
        pytest.skip(f"/{lang} form has no required extra text field to leave empty")
    fill(driver, new_email(email_template, lang), skip={target})
    accept_and_submit(driver)
    state, detail = outcome(driver)
    if state == "success":
        fail(driver,
        f"/{lang} registered with required field '{target}' empty ({detail}) — the "
        "language's own fields are not being validated")
    if target not in flagged_fields(driver):
        fail(driver,
        f"/{lang} blocked the submit but did not outline '{target}'; outlined: "
        f"{flagged_fields(driver)}, toast: {detail!r}. The form is validating a "
        "different field list from the one it shows.")


@cases(additional=[C_ODD_LAYOUT])
def test_03_odd_last_field_spans_full_row(driver, portal, lang, role):
    open_registration(driver, portal, lang)
    cols = [c for c in form(driver).find_elements(
        By.XPATH, ".//div[contains(@class,'col-md-6') or contains(@class,'col-md-12')]"
                  "[.//input[@name] or .//select[@name]]")
        if "conditional-select-box" not in (c.get_attribute("class") or "")]
    if len(cols) % 2 == 0:
        pytest.skip(f"/{lang} shows {len(cols)} fields — the rule only applies to an odd count")
    if "col-md-12" not in cols[-1].get_attribute("class"):
        fail(driver,
        f"/{lang} shows {len(cols)} fields but the last one is half width "
        f"({cols[-1].get_attribute('class')}) — the column maths counts fields twice")


@cases(default=[C_DEFAULT_OK], additional=[C_ADDITIONAL_OK, C_NO_PHANTOM_ERROR, C_EVERY_ADDITIONAL])
def test_04_register_with_every_visible_field_filled(driver, portal, lang, role, email_template):
    """THE regression: filling exactly what the page shows must register."""
    open_registration(driver, portal, lang)
    email = new_email(email_template, lang)
    shown = sorted(visible_fields(driver))
    state, detail = register_all(driver, email)
    if state == "success":
        return
    flagged = flagged_fields(driver)
    if state == "rejected" and not flagged:
        fail(driver,
            f"/{lang} ({role} language) rejected a fully filled form with NO visible field "
            f"outlined. Toast: {detail!r}. Fields shown: {shown}. The form is validating "
            "fields that are not on this page — the default-language schema bug "
            "(useRegistrationScope.js schemaFields).")
    fail(driver, f"/{lang} registration did not succeed ({state}). Outlined: {flagged}; "
                f"toast: {detail!r}; email: {email}")
