"""Helpers for the ADMIN Registration Access step (08_registration_test.py).

(Not to be confused with registration_flow.py, which drives the attendee portal's
registration form.)

Pages driven (wtv.sharestudio2.0):

    /<portalId>/usermanagement      Registration Access: 'Registration' + 'Live Registration' tabs
    /<portalId>/live-registration   the standalone Live Registration list
    session Manage page             'Registration Access' vertical tab (session-level registration)

The Registration block and the Portal-level registration block share the class
`registration-required-section`, so every locator is anchored on the block's
label text. Switches are a hidden `<input type=checkbox>` inside `label.switch`;
React listens for its change event, so a JS click on the input toggles it.

Saved state is read back from the branding GET (the same call the admin makes),
and the requests the page sends are read from Chrome's performance log through
video_library_flow's network helpers.
"""

import json
import re
import time

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

import ui
import video_library_flow as vl

# ----------------------------------------------------------------- locators

ROOT = "//div[contains(@class,'user-management-root')]"
PAGE_TITLE = "//p[contains(@class,'user-management-title')]"
PUBLIC_WARNING = "//div[contains(@class,'alert')][contains(normalize-space(),'publicly accessible')]"
SAVE_NEXT = "//button[contains(@class,'custom-save-btn')][normalize-space()='Save & Next']"
SIDEBAR_SELECTED = "//*[contains(@class,'submenu-selected')][normalize-space()='Registration Access']"


def block(label):
    """The `registration-required-section` whose <label> reads `label`."""
    return ("//div[contains(@class,'registration-required-section')]"
            f"[./div[contains(@class,'registration-settings-inner')]/label[normalize-space()='{label}']]")


REG_BLOCK = block("Registration Required?")
# Since admin PR #981 (8 Dec 2026) the portal level is an "Access Level" radio pair
# (Whole Portal / Each Session), not a switch. At Each Session the Registration
# section is hidden and the button reads "Next" instead of "Save & Next".
ACCESS_LEVEL = ("//div[contains(@class,'registration-required-section')]"
                "[./label[normalize-space()='Access Level']]")
LEVEL_LABELS = {"PORTAL": "Whole Portal", "SESSION": "Each Session"}
LEVEL_HINTS = {
    "PORTAL": ("Visitors must register or log in before they can reach any portal content, "
               "as set by the registration and login configuration below."),
    "SESSION": ("Visitors can reach the portal freely. To enter a session they must register or log in, "
                "as set by that session's own registration and login configuration."),
}
LEVEL_DIALOG = {
    "SESSION": "Switch this portal to session-level configuration?",
    "PORTAL": "Switch this portal back to portal-level configuration?",
}
SESSION_LEVEL_BLOCK = block("Session-level Configuration")
NEXT = "//button[contains(@class,'custom-save-btn')][normalize-space()='Next']"


def level_radio(level):
    return (f"{ACCESS_LEVEL}//label[contains(@class,'ant-radio-wrapper')]"
            f"[contains(normalize-space(),'{LEVEL_LABELS[level]}')]")

BUILDER = f"{REG_BLOCK}//div[contains(@class,'registration-more-required-fields-inner')]"
ADD_FIELD = f"{REG_BLOCK}//div[contains(@class,'add-another-button')]"
LABEL_INPUT = f"{REG_BLOCK}//input[@placeholder='Field Label']"
OPTIONS_INPUT = f"{REG_BLOCK}//input[@placeholder='Options (Comma Separated)']"
TYPE_SELECT = f"{REG_BLOCK}//div[contains(@class,'select-input-type')]//div[contains(@class,'ant-select')][1]"
REQUIRED_BOX = f"{REG_BLOCK}//label[contains(@class,'ant-checkbox-wrapper')][normalize-space()='Required?']"
FORM_SAVE = f"{REG_BLOCK}//button[normalize-space()='Save'][not(contains(@class,'field-cancel-button'))]"
FORM_CANCEL = f"{REG_BLOCK}//button[contains(@class,'field-cancel-button')]"
LANGUAGE_SELECT = f"{REG_BLOCK}//div[contains(@class,'language-select-container')]"

CONFIRM = "//div[contains(@class,'ant-modal-confirm')]"
CONFIRM_TITLE = f"{CONFIRM}//*[contains(@class,'ant-modal-confirm-title')]"
CONFIRM_BODY = f"{CONFIRM}//*[contains(@class,'ant-modal-confirm-content')]"

LIVE_HEADER = "//div[contains(@class,'invitees-table-header')]"
LIVE_SWITCH = f"{LIVE_HEADER}//label[contains(@class,'switch')]/input"
LIVE_TABLE = "//div[contains(@class,'invitee-list-table-container')]"
DOWNLOAD_BTN = f"{LIVE_TABLE}//button[normalize-space()='Download List']"
APPROVE_ALL_BTN = f"{LIVE_TABLE}//button[starts-with(normalize-space(),'Approve All')]"

SESSION_SAVE = "//div[contains(@class,'webcast-details-container')]//button[contains(@class,'custom-save-btn')][normalize-space()='Save']"


def tab(label):
    """An antd tab (Registration Access card tabs, session sub-tabs)."""
    return f"//div[@role='tab'][normalize-space()='{label}']"


# ----------------------------------------------------------------- navigation

def open_page(driver, base_url, portal_id, page="usermanagement", settle=5):
    driver.get(f"{base_url}/{portal_id}/{page}")
    root = ROOT if page == "usermanagement" else LIVE_HEADER
    vl.wait(driver, 60).until(EC.presence_of_element_located((By.XPATH, root)))
    time.sleep(settle)   # branding hydrates after the shell renders


def spa_push(driver, path):
    """Client-side navigation (keeps redux), like clicking a menu entry."""
    driver.execute_script("window.next.router.push(arguments[0]);", path)


# ----------------------------------------------------------------- toasts

_RECORDER = """
if (!window.__regToasts) {
  window.__regToasts = [];
  var last = null;
  var grab = function () {
    var e = document.getElementById('swal2-html-container');
    var t = e && e.textContent.trim();
    if (t && t !== last) { window.__regToasts.push(t); }
    last = t || null;
  };
  new MutationObserver(grab).observe(document.body, {childList: true, subtree: true, characterData: true});
  setInterval(grab, 100);
}
window.__regToasts.length = 0;
"""


def record_toasts(driver):
    """Start (or reset) recording every toast text; read them with `toasts`."""
    driver.execute_script(_RECORDER)


def toasts(driver):
    return driver.execute_script("return window.__regToasts || [];")


def wait_recorded_toast(driver, timeout=15):
    try:
        return vl.wait(driver, timeout).until(lambda d: toasts(d) or False)[-1]
    except TimeoutException:
        return ""


# ----------------------------------------------------------------- switches

def _switch_input(driver, block_xpath):
    return driver.find_element(By.XPATH, f"{block_xpath}//label[contains(@class,'switch')]/input")


def is_on(driver, block_xpath):
    return _switch_input(driver, block_xpath).is_selected()


# ----------------------------------------------------------------- access level radio

def selected_level(driver):
    """'PORTAL' / 'SESSION' as the Access Level radio shows it, or None when absent."""
    for level in ("PORTAL", "SESSION"):
        el = driver.find_elements(By.XPATH, level_radio(level))
        if el and "ant-radio-wrapper-checked" in (el[0].get_attribute("class") or ""):
            return level
    return None


def level_hint(driver, level):
    el = driver.find_elements(By.XPATH, f"{level_radio(level)}//span[contains(@class,'access-level-option-hint')]")
    return el[0].text.strip() if el else None


def click_level(driver, level):
    """Click the Access Level radio for `level` (opens the confirm unless it is already selected)."""
    radio = driver.find_element(By.XPATH, f"{level_radio(level)}//input[@type='radio']")
    ui.scroll_into_view(driver, radio)
    driver.execute_script("arguments[0].click();", radio)
    time.sleep(0.6)


def click_switch(driver, block_xpath):
    el = _switch_input(driver, block_xpath)
    ui.scroll_into_view(driver, el)
    driver.execute_script("arguments[0].click();", el)
    time.sleep(0.6)


def set_registration(driver, on):
    if is_on(driver, REG_BLOCK) != on:
        click_switch(driver, REG_BLOCK)
    vl.wait(driver, 10).until(lambda d: is_on(d, REG_BLOCK) == on)


def live_on(driver):
    return driver.find_element(By.XPATH, LIVE_SWITCH).is_selected()


def click_live(driver):
    driver.execute_script("arguments[0].click();", driver.find_element(By.XPATH, LIVE_SWITCH))
    time.sleep(1)


# ----------------------------------------------------------------- builder

def field_rows(driver):
    """Top-level builder rows as dicts {label, options, removable, conditional, subs}."""
    return driver.execute_script("""
        const inner = document.evaluate(arguments[0], document, null, 9, null).singleNodeValue;
        if (!inner) return null;
        const out = [];
        inner.querySelectorAll(':scope > .registration-field-row').forEach(row => {
            const cond = row.querySelector(':scope > .conditional-select-fields');
            if (cond) {
                const head = cond.querySelector(':scope > .mb-2');
                const subs = {};
                cond.querySelectorAll(':scope > .border').forEach(box => {
                    const key = box.querySelector('.select-label').textContent.trim();
                    subs[key] = [...box.querySelectorAll('.registration-field-label')].map(e => e.textContent.trim());
                });
                out.push({label: head.firstChild.textContent.trim(), conditional: true, subs: subs,
                          forms: cond.querySelectorAll("input[placeholder='Field Label']").length,
                          removable: !!head.querySelector('.clear-button')});
            } else {
                const label = row.querySelector(':scope > .registration-field-label');
                const opts = row.querySelector(':scope > .registration-field-options');
                out.push({label: label ? label.textContent.trim() : '', conditional: false,
                          options: opts ? opts.textContent.trim() : '',
                          removable: !!row.querySelector(':scope > .clear-button')});
            }
        });
        return out;
    """, BUILDER)


def labels(driver):
    return [r["label"] for r in (field_rows(driver) or [])]


def add_field_visible(driver):
    return bool(vl.visible(driver.find_elements(By.XPATH, ADD_FIELD)))


def form_open(driver):
    return bool(vl.visible(driver.find_elements(By.XPATH, LABEL_INPUT)))


def open_forms(driver):
    return len(vl.visible(driver.find_elements(By.XPATH, LABEL_INPUT)))


def _conditional_add(parent, option):
    return (f"{BUILDER}//div[contains(@class,'conditional-select-fields')]"
            f"[./div[contains(@class,'mb-2')][starts-with(normalize-space(),'{parent}')]]"
            f"//div[contains(@class,'border')][.//div[contains(@class,'select-label')][normalize-space()='{option}']]"
            "//button[contains(normalize-space(),'Add Field')]")


def open_form(driver, conditional_parent=None, option=None):
    """Open the inline form: the page-level Add Field, or a conditional option's own.

    The page-level button TOGGLES the form, so it is only clicked while the form is
    closed, and clicked again if a click landed on an already-open form.
    """
    if conditional_parent:
        ui.js_click(driver, vl.wait(driver, 10).until(EC.presence_of_element_located(
            (By.XPATH, _conditional_add(conditional_parent, option)))))
    else:
        for _ in range(2):
            if form_open(driver):
                break
            ui.js_click(driver, vl.wait(driver, 10).until(EC.presence_of_element_located((By.XPATH, ADD_FIELD))))
            time.sleep(0.5)
    vl.wait(driver, 10).until(lambda d: form_open(d))
    time.sleep(0.3)


def type_label(driver, text):
    vl.fill(driver.find_element(By.XPATH, LABEL_INPUT), text)


def current_type(driver):
    box = driver.find_element(By.XPATH, TYPE_SELECT)
    for css in (".ant-select-selection-item", ".ant-select-content"):
        found = box.find_elements(By.CSS_SELECTOR, css)
        if found:
            return (found[0].get_attribute("title") or found[0].text or "").strip()
    return ""


def type_options(driver):
    dropdown = vl.open_select(driver, driver.find_element(By.XPATH, TYPE_SELECT))
    names = vl.dropdown_options(dropdown)
    vl.close_dropdown(driver)
    return names


def choose_type(driver, label):
    if current_type(driver) == label:
        return
    dropdown = vl.open_select(driver, driver.find_element(By.XPATH, TYPE_SELECT))
    vl.pick_option(driver, dropdown, label)


def required_ticked(driver):
    return "ant-checkbox-wrapper-checked" in (driver.find_element(By.XPATH, REQUIRED_BOX).get_attribute("class") or "")


def tick_required(driver):
    ui.js_click(driver, driver.find_element(By.XPATH, f"{REQUIRED_BOX}//input"))
    time.sleep(0.3)


def options_visible(driver):
    return bool(vl.visible(driver.find_elements(By.XPATH, OPTIONS_INPUT)))


def type_options_text(driver, text):
    vl.fill(driver.find_element(By.XPATH, OPTIONS_INPUT), text)


def save_enabled(driver):
    return driver.find_element(By.XPATH, FORM_SAVE).is_enabled()


def form_save(driver):
    ui.js_click(driver, driver.find_element(By.XPATH, FORM_SAVE))
    time.sleep(0.6)


def form_cancel(driver):
    ui.js_click(driver, driver.find_element(By.XPATH, FORM_CANCEL))
    time.sleep(0.6)


def add_field(driver, label, ftype="Text", required=False, options=None,
              conditional_parent=None, option=None):
    """Add one field. The type is always picked explicitly: the form keeps the last
    type after Cancel (a defect), so an unpicked 'Text' may really be 'Select'."""
    open_form(driver, conditional_parent, option)
    type_label(driver, label)
    choose_type(driver, ftype)
    if options is not None:
        type_options_text(driver, options)
    if required and not required_ticked(driver):
        tick_required(driver)
    assert save_enabled(driver), f"Save is disabled for field {label!r} ({ftype})"
    form_save(driver)


def remove_field(driver, label):
    """The remove button on a top-level row (rotated '+', or 'x' on a conditional block)."""
    xp = (f"{BUILDER}/div[contains(@class,'registration-field-row')]"
          f"[./span[contains(@class,'registration-field-label')][normalize-space()='{label}']"
          f" or ./div[contains(@class,'conditional-select-fields')]/div[contains(@class,'mb-2')][starts-with(normalize-space(),'{label}')]]"
          "//span[contains(@class,'clear-button')]")
    ui.js_click(driver, driver.find_elements(By.XPATH, xp)[-1])
    time.sleep(0.6)


def remove_sub_field(driver, parent, option, label):
    xp = (f"{BUILDER}//div[contains(@class,'conditional-select-fields')]"
          f"[./div[contains(@class,'mb-2')][starts-with(normalize-space(),'{parent}')]]"
          f"//div[contains(@class,'border')][.//div[contains(@class,'select-label')][normalize-space()='{option}']]"
          f"//div[contains(@class,'registration-field-row')][.//span[normalize-space()='{label}']]"
          "//span[contains(@class,'clear-button')]")
    ui.js_click(driver, driver.find_element(By.XPATH, xp))
    time.sleep(0.6)


def language_options(driver):
    box = driver.find_elements(By.XPATH, f"{LANGUAGE_SELECT}//div[contains(@class,'ant-select')]")
    if not vl.visible(box):
        return None
    dropdown = vl.open_select(driver, box[0])
    names = vl.dropdown_options(dropdown)
    vl.close_dropdown(driver)
    return names


def save_and_next(driver):
    ui.js_click(driver, driver.find_element(By.XPATH, SAVE_NEXT))


# ----------------------------------------------------------------- confirm dialog

def confirm_dialog(driver, timeout=10):
    """(title, body) of the open antd confirm, or None."""
    try:
        vl.wait(driver, timeout).until(lambda d: vl.visible(d.find_elements(By.XPATH, CONFIRM_TITLE)) or False)
    except TimeoutException:
        return None
    body = driver.find_elements(By.XPATH, CONFIRM_BODY)   # the level dialog is title-only since PR #981
    return (driver.find_element(By.XPATH, CONFIRM_TITLE).text.strip(),
            body[0].text.strip() if body else "")


def confirm_buttons(driver):
    return [b.text.strip() for b in driver.find_elements(By.XPATH, f"{CONFIRM}//button") if b.is_displayed()]


def confirm_click(driver, text, wait_closed=True):
    ui.js_click(driver, driver.find_element(By.XPATH, f"{CONFIRM}//button[normalize-space()='{text}']"))
    if wait_closed:
        vl.wait(driver, 30).until(lambda d: not vl.visible(d.find_elements(By.XPATH, CONFIRM_TITLE)))
        time.sleep(0.5)


def dialogs_open(driver):
    return len(vl.visible(driver.find_elements(By.XPATH, CONFIRM_TITLE)))


# ----------------------------------------------------------------- network

def post_data(driver, request):
    """Body of a captured request; multipart bodies are fetched from DevTools when absent."""
    if request.get("body"):
        return request["body"]
    try:
        return driver.execute_cdp_cmd("Network.getRequestPostData", {"requestId": request["id"]}).get("postData")
    except WebDriverException:
        return None


def branding_puts(driver, portal_id):
    """PUTs to the main branding endpoint (…/branding/<portalId>, no sub-path)."""
    return [r for r in vl.requests(driver, f"/branding/{portal_id}", "PUT")
            if r["url"].split("?")[0].rstrip("/").endswith(f"/branding/{portal_id}")]


def branding_payload(driver, request):
    """The JSON in the `data` part of a branding multipart PUT."""
    body = post_data(driver, request) or ""
    match = re.search(r'name="data"\r?\n\r?\n(.*?)\r?\n--', body, re.S)
    raw = match.group(1) if match else body
    try:
        return json.loads(raw)
    except ValueError:
        return None


def json_body(driver, request):
    try:
        return json.loads(post_data(driver, request) or "null")
    except ValueError:
        return None


def wait_requests(driver, fragment, method, count=1, timeout=20):
    deadline = time.monotonic() + timeout
    found = []
    while time.monotonic() < deadline:
        found = vl.requests(driver, fragment, method)
        if len(found) >= count:
            return found
        time.sleep(0.5)
    return found
