"""Shared page helpers for the attendee-portal registration suites.

Works on all three portal themes (Default, Material, Modern) and on both the
portal-level form (/{portalID}/registration) and the session-level form
(/{portalID}/session/{sessionId}/register), because all of them render the same
react-hook-form inputs, named by each field's `inputName`.

`record_requests` installs an XHR/fetch recorder BEFORE the app's scripts run,
so a test can assert what the form actually SENT, not just what it showed.
"""

import json
import os
import re
import time
import uuid

import pytest
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait

import ui

CORE = ("firstName", "lastName", "email")
FORM = "//form[.//button[@type='submit']]"
# Default outlines an invalid field with one class, Material and Modern with another.
ERROR_CSS = ", ".join(f".{c}[name], .{c} [name]" for c in ("registration-field-error", "field-error"))
LOGIN_LINK_CSS = ".registration-already-register, .not-register"
NOTICE_CSS = ".session-access-notice"
SESSION_TITLE_CSS = ".session-access-session-title"
BACK_CSS = ".session-access-back"
PORTAL_REGISTER_API = "/portal/user/registration"
SESSION_REGISTER_API = "/register?language="
SUBMIT_TIMEOUT = 25
RUN_ID = uuid.uuid4().hex[:6]

_RECORDER = r"""
(() => {
  if (window.__regReqs) return;
  window.__regReqs = [];
  const open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m, u) { this.__m = m; this.__u = u; return open.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function (b) {
    try { window.__regReqs.push({method: this.__m, url: String(this.__u), body: typeof b === 'string' ? b : null}); } catch (e) {}
    return send.apply(this, arguments);
  };
  const f = window.fetch;
  if (f) window.fetch = function (input, init) {
    try { window.__regReqs.push({method: (init && init.method) || 'GET', url: String(input && input.url || input),
                                 body: init && typeof init.body === 'string' ? init.body : null}); } catch (e) {}
    return f.apply(this, arguments);
  };
})();
"""


# ----------------------- ENV / DRIVER ------------------------

def env(config, name, fallback_unsuffixed=False):
    """NAME on dev, NAME_PROD on prod."""
    suffix = "_PROD" if config.getoption("--env") == "prod" else ""
    value = os.getenv(f"{name}{suffix}")
    if value is None and fallback_unsuffixed:
        value = os.getenv(name)
    return value


def make_driver():
    options = Options()
    if os.getenv("HEADED", "").lower() not in ("1", "true", "yes"):
        options.add_argument("--headless=new")
    for arg in ("--window-size=1920,1080", "--disable-gpu", "--no-sandbox",
                "--disable-dev-shm-usage", "--disable-extensions", "--remote-allow-origins=*"):
        options.add_argument(arg)
    # PAGE_LOAD=eager: stop waiting for every static chunk when dev is slow (8 Dec 2026:
    # chunks took 4-15 s and driver.get hit the 120 s client timeout). Waits are explicit.
    if os.getenv("PAGE_LOAD"):
        options.page_load_strategy = os.getenv("PAGE_LOAD")
    driver_path = os.getenv("DRIVER")
    drv = (webdriver.Chrome(service=Service(driver_path), options=options)
           if driver_path and os.path.exists(driver_path) else webdriver.Chrome(options=options))
    drv.implicitly_wait(0)
    return drv


def record_requests(driver):
    """Record every XHR/fetch on every page this driver opens from now on."""
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": _RECORDER})


def requests(driver, fragment):
    """Recorded requests whose URL contains `fragment`; body parsed as JSON when possible."""
    try:
        raw = driver.execute_script("return window.__regReqs || [];") or []
    except WebDriverException:
        return []
    out = []
    for r in raw:
        if fragment not in (r.get("url") or "") or (r.get("method") or "").upper() != "POST":
            continue
        body = r.get("body")
        try:
            body = json.loads(body) if body else None
        except ValueError:
            pass
        out.append({"url": r["url"], "body": body})
    return out


def new_email(template, tag):
    if not template:
        pytest.skip("REG_EMAIL is not set — needed for a real registration")
    return template.format(id=f"{tag}-{RUN_ID}-{uuid.uuid4().hex[:4]}")


def fail(driver, message, prefix="failure_reg_"):
    """Save a screenshot + DOM next to the other failure_* dumps, then fail."""
    name = os.environ.get("PYTEST_CURRENT_TEST", "reg").split(" ")[0].split("::")[-1]
    name = prefix + re.sub(r"[^A-Za-z0-9_-]+", "_", name)
    try:
        driver.save_screenshot(f"{name}.png")
        with open(f"{name}.html", "w", encoding="utf-8") as fh:
            fh.write(driver.page_source)
    except WebDriverException:
        pass
    pytest.fail(message)


# ----------------------- FORM ------------------------

def wait_for_form(driver, what, timeout=40):
    try:
        WebDriverWait(driver, timeout).until(
            lambda d: d.find_elements(By.CSS_SELECTOR, "input[name='firstName']"))
    except Exception:
        fail(driver, f"{what}: registration form never rendered (url now {driver.current_url})")
    time.sleep(1)  # let react-hook-form finish registering every input


def form(driver):
    return driver.find_element(By.XPATH, FORM)


def visible_fields(driver):
    """name -> [elements] for every visible registrable control on the form."""
    fields = {}
    for el in form(driver).find_elements(By.CSS_SELECTOR, "input[name], select[name]"):
        name = el.get_attribute("name")
        kind = (el.get_attribute("type") or "").lower()
        if name == "agree" or kind == "checkbox" or (not el.is_displayed() and kind != "radio"):
            continue
        fields.setdefault(name, []).append(el)
    return fields


def text_inputs(driver):
    return {n: els[0] for n, els in visible_fields(driver).items()
            if els[0].tag_name == "input" and (els[0].get_attribute("type") or "text") in ("text", "password")}


def is_required(elements):
    el = elements[0]
    if el.tag_name == "select":
        hidden = el.find_elements(By.CSS_SELECTOR, "option[hidden]")
        return bool(hidden) and hidden[0].get_attribute("textContent").strip().endswith("*")
    return (el.get_attribute("placeholder") or "").strip().endswith("*")


def custom_required_text(driver):
    """Name of a required, non-core, non-password free-text field, or None."""
    for name, el in text_inputs(driver).items():
        if name not in CORE and el.get_attribute("type") != "password" and is_required([el]):
            return name
    return None


def radio_groups(driver):
    """name -> [radio elements] for each conditional-select on the form."""
    return {n: els for n, els in visible_fields(driver).items()
            if (els[0].get_attribute("type") or "").lower() == "radio"}


def set_text(el, value):
    el.clear()
    el.send_keys(value)


def fill(driver, email, skip=(), values=None, numeric=()):
    """Fill every visible, still-empty field except `skip`; `values` overrides by name.
    Re-scans so conditional children appear."""
    values = values or {}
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
            elif name in values:
                if el.get_attribute("value") != values[name]:
                    set_text(el, values[name])
                    changed = True
            elif not el.get_attribute("value") or name in numeric:
                set_text(el, "1" if name in numeric else
                         email if name == "email" else
                         "Automation1!" if kind == "password" else "Automation")
                changed = True
        if not changed:
            break
        time.sleep(0.5)


def submit(driver, accept=True):
    box = form(driver).find_element(By.CSS_SELECTOR, "input[type='checkbox']")
    if accept and not box.is_selected():
        ui.js_click(driver, box)
    ui.js_click(driver, form(driver).find_element(By.XPATH, ".//button[@type='submit']"))


def flagged_fields(driver):
    try:
        return [el.get_attribute("name") for el in form(driver).find_elements(By.CSS_SELECTOR, ERROR_CSS)
                if el.is_displayed() or el.get_attribute("type") == "radio"]
    except WebDriverException:
        return []


def agree_flagged(driver):
    return bool(driver.find_elements(By.CSS_SELECTOR, ".registration-check-error, .form-check .field-error"))


def toast_text(driver):
    return driver.execute_script(
        "return Array.from(document.querySelectorAll('.swal2-container'))"
        ".map(e => e.textContent.trim()).join(' | ');") or ""


def notice_text(driver):
    els = driver.find_elements(By.CSS_SELECTOR, NOTICE_CSS)
    return els[0].text.strip() if els else ""


def pending_shown(driver):
    """The portal's info toast for a registration awaiting organiser approval
    (response status PENDING). It is an info toast, not an error one."""
    return bool(driver.find_elements(By.CSS_SELECTOR, ".swal2-popup.swal2-icon-info, .swal2-icon.swal2-info"))


def outcome(driver, path_marker, timeout=SUBMIT_TIMEOUT):
    """Wait for a submit to settle: ('success'|'pending'|'rejected'|'timeout', detail).
    'pending' = accepted but awaiting organiser approval (admin-approval portals).
    `path_marker` is the URL fragment of the form page ('/registration' or '/register')."""
    end = time.time() + timeout
    while time.time() < end:
        url = driver.current_url
        if path_marker not in url:
            return "success", f"redirected to {url}"
        if pending_shown(driver):
            return "pending", toast_text(driver)
        text = toast_text(driver)
        if text or flagged_fields(driver) or notice_text(driver):
            time.sleep(1)  # let the toast, notice and field classes land together
            if path_marker not in driver.current_url:
                return "success", f"redirected to {driver.current_url}"
            if "success" in text.lower() and not flagged_fields(driver):
                continue  # success toast shown before the redirect
            return "rejected", " | ".join(filter(None, [toast_text(driver), notice_text(driver)]))
        time.sleep(0.25)
    return "timeout", toast_text(driver)


def no_request_after_submit(driver, fragment, wait=4):
    """True when no POST matching `fragment` was made within `wait` seconds."""
    time.sleep(wait)
    return not requests(driver, fragment)
