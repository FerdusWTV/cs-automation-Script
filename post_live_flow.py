"""The Post Live Session editor on the Webcast Layout tab (CONST-2296).

The block sits beside 'Update Content' and holds a Title + Subtitle per
language. It has no Save of its own: the layout's Save validates it first, then
fires three requests side by side —

    PUT|POST /session/<id>/webcast-layout     -> 'Layout updated/saved successfully'
    PUT      /session/<id>/initial-text       -> 'Content updated successfully'
    PUT      /session/<id>/post-live-session  -> 'Post live session saved successfully'
    (or DELETE when every language is cleared -> 'Post live session removed')

Each answers with its own SweetAlert toast, and each new toast replaces the
last, so reading the popup once only ever sees whichever landed last. A
MutationObserver therefore records every toast text into `window.__plToasts`,
and the requests themselves are read back from Chrome's performance log (the
driver must be built with `goog:loggingPrefs: {performance: ALL}`).
"""

import json
import time

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

import locators as L
import ui
import video_library_flow as net
import webcast_flow

API_FRAGMENT = "/post-live-session"
LAYOUT_API_FRAGMENT = "/webcast-layout"
INITIAL_TEXT_FRAGMENT = "/initial-text"

SAVED_TOAST = "Post live session saved successfully"
REMOVED_TOAST = "Post live session removed"
VALIDATION_TOAST = "Post Live Session needs a title and a subtitle for:"
LAYOUT_TOASTS = ("Layout updated successfully", "Layout saved successfully")


# ==========================================================================
# Toast recorder
# ==========================================================================

_RECORDER_JS = """
if (!window.__plToasts) {
  window.__plToasts = [];
  // Keyed on the popup element as well as its text: two toasts in a row can
  // carry the same text (e.g. the same validation error twice), and must both
  // be recorded.
  var lastEl = null, lastText = null;
  var grab = function () {
    var e = document.getElementById('%s');
    var t = e && e.textContent.trim();
    if (t && (e !== lastEl || t !== lastText)) { window.__plToasts.push(t); }
    lastEl = t ? e : null;
    lastText = t || null;
  };
  new MutationObserver(grab).observe(document.body,
      {childList: true, subtree: true, characterData: true});
  setInterval(grab, 100);
}
""" % L.SWAL_CONTAINER_ID


def install_toast_recorder(driver):
    """Start recording toasts. Idempotent; a full page reload drops it."""
    driver.execute_script(_RECORDER_JS)


def clear_toasts(driver):
    install_toast_recorder(driver)
    driver.execute_script("window.__plToasts.length = 0;")


def wait_for_no_toast(driver, timeout=15):
    """Wait until no SweetAlert popup is on screen (they auto-close in ~3s)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not driver.execute_script(
                f"var e = document.getElementById('{L.SWAL_CONTAINER_ID}');"
                "return !!(e && e.textContent.trim());"):
            return True
        time.sleep(0.25)
    return False


def toasts(driver):
    return driver.execute_script("return (window.__plToasts || []).slice();") or []


def wait_for_toast(driver, text, timeout=30):
    """Wait for a recorded toast containing `text`; returns it, or None on timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        hit = next((t for t in toasts(driver) if text.lower() in t.lower()), None)
        if hit:
            return hit
        time.sleep(0.25)
    return None


def wait_for_layout_toast(driver, timeout=60):
    """The webcast-layout save's own toast (saved on first save, updated after)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        hit = next((t for t in toasts(driver) if any(x in t for x in LAYOUT_TOASTS)), None)
        if hit:
            return hit
        time.sleep(0.25)
    return None


# ==========================================================================
# Network
# ==========================================================================

def reset_network(driver):
    net.reset_network_log(driver)


def calls(driver, fragment=API_FRAGMENT, method=None):
    """Requests to `fragment` since the last reset, as {id, url, method, body}."""
    return net.requests(driver, fragment, method)


def status_of(driver, request_id):
    """HTTP status the response to `request_id` came back with (None = no response)."""
    for message in net.collect(driver):
        if message["method"] == "Network.responseReceived" and \
                message["params"]["requestId"] == request_id:
            return message["params"]["response"]["status"]
    return None


def failed(driver, request_id):
    """True when the request died without a response (blocked / network error)."""
    return any(
        m["method"] == "Network.loadingFailed" and m["params"]["requestId"] == request_id
        for m in net.collect(driver)
    )


def put_payload(driver):
    """messageBasedLanguage from the latest post-live PUT, or None if none was sent."""
    puts = calls(driver, method="PUT")
    if not puts or not puts[-1]["body"]:
        return None
    return json.loads(puts[-1]["body"]).get("messageBasedLanguage")


def wait_for_call(driver, method, fragment=API_FRAGMENT, timeout=20):
    """Wait until a `method` request to `fragment` has been sent; returns the last one."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = calls(driver, fragment, method)
        if found:
            return found[-1]
        time.sleep(0.5)
    return None


def wait_for_response(driver, request_id, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = status_of(driver, request_id)
        if status is not None or failed(driver, request_id):
            return status
        time.sleep(0.5)
    return None


def block_api(driver):
    """Make every post-live-session request fail, in this browser only."""
    net.block_urls(driver, [f"*{API_FRAGMENT}*"])


def unblock(driver):
    net.block_urls(driver, [])


def put_raw(driver, message_based_language):
    """PUT a post-live page straight to the API, reusing the app's own auth.

    Used only to seed data the current UI can no longer produce (an HTML body
    saved before CONST-2296). The URL and auth headers are copied from the
    app's own GET of this endpoint, so it hits exactly what the page hits.
    """
    gets = calls(driver, method="GET")
    if not gets:
        pytest.fail("No post-live-session GET seen yet — open the layout tab first.")
    request_id = gets[-1]["id"]
    headers = {}
    for m in net.collect(driver):
        if m["method"] == "Network.requestWillBeSent" and m["params"]["requestId"] == request_id:
            headers = m["params"]["request"].get("headers", {})
    keep = {k: v for k, v in headers.items()
            if k.lower() in ("authorization", "accept") or k.lower().startswith("x-")}
    keep["Content-Type"] = "application/json"
    return driver.execute_async_script(
        "var done = arguments[arguments.length - 1];"
        "fetch(arguments[0], {method: 'PUT', headers: arguments[1],"
        " body: JSON.stringify({messageBasedLanguage: arguments[2]})})"
        ".then(function (r) { done(r.status); })"
        ".catch(function (e) { done(String(e)); });",
        gets[-1]["url"], keep, message_based_language,
    )


# ==========================================================================
# Navigating
# ==========================================================================

def open_layout(driver, wait):
    """Open the Webcast Layout tab and wait for the post-live block + its fetch."""
    webcast_flow._open_layout(driver, wait)
    ui.find(wait, L.POST_LIVE_TITLE_INPUT)


def remount_layout(driver, wait):
    """Leave and re-enter the tab. Inactive Manage tabs are unmounted, so this
    discards unsaved edits and re-fetches the saved page from the server."""
    ui.click(driver, wait, L.manage_tab("Webcast details"), settle=2)
    open_layout(driver, wait)


def reload_layout(driver, wait):
    """A real browser reload of the Manage page, then back to the layout tab."""
    driver.refresh()
    ui.wait_for_spinner(driver)
    ui.find(driver, L.manage_tab("Webcast Layout"), timeout=60)
    time.sleep(2)
    install_toast_recorder(driver)
    open_layout(driver, wait)


def add_language(driver, wait, code):
    """Tick `code` under 'Additional Languages' (Language & ECDN) and save."""
    ui.click(driver, wait, L.manage_tab("Language & ECDN"), settle=2)
    box = ui.find(wait, L.additional_language_checkbox(code))
    if not box.is_selected():
        ui.js_click(driver, box)
        time.sleep(0.5)
        ui.click(driver, wait, L.ECDN_SAVE_BTN, scroll=True)
        ui.wait_for_swal(driver, "add_language", timeout=60, expect="success")
        time.sleep(2)
    print(f"  ✅ Additional language '{code}' enabled.")


# ==========================================================================
# The block itself
# ==========================================================================

def title_input(driver):
    return ui.find(driver, L.POST_LIVE_TITLE_INPUT, timeout=15)


def subtitle_input(driver):
    return ui.find(driver, L.POST_LIVE_SUBTITLE_INPUT, timeout=15)


def values(driver):
    """(title, subtitle) as the inputs currently show them."""
    return (title_input(driver).get_attribute("value"),
            subtitle_input(driver).get_attribute("value"))


def fill(driver, wait, title=None, subtitle=None):
    """Replace the title and/or subtitle; None leaves that field alone, '' clears it."""
    if title is not None:
        webcast_flow._fill(driver, wait, L.POST_LIVE_TITLE_INPUT, title)
    if subtitle is not None:
        webcast_flow._fill(driver, wait, L.POST_LIVE_SUBTITLE_INPUT, subtitle)
    time.sleep(0.3)


def type_into_subtitle(driver, text):
    subtitle_input(driver).send_keys(text)
    time.sleep(0.3)


def inline_error(driver):
    """The inline validation message, or None when none is shown."""
    found = ui.find_all(driver, L.POST_LIVE_ERROR)
    return found[0].text.strip() if found else None


def current_language(driver):
    return ui.find(driver, L.LAYOUT_LANGUAGE_SELECTED, timeout=15).get_attribute("title")


def select_language(driver, wait, code):
    """Switch the layout's language picker to `code`."""
    if current_language(driver) == code:
        return
    ui.native_click(driver, wait, L.LAYOUT_LANGUAGE_SELECT)
    time.sleep(0.5)
    ui.click(driver, wait, L.select_option(code), settle=1)
    WebDriverWait(driver, 10).until(
        lambda d: current_language(d) == code, f"layout language did not switch to '{code}'"
    )
    time.sleep(0.5)


def save(driver, wait):
    """Click the layout's Save (the only one on the tab)."""
    ui.click(driver, wait, L.LAYOUT_SAVE_BTN, scroll=True, center=False, pause=0.5)


def switch_state(driver, label):
    return driver.find_element(By.XPATH, L.layout_switch(label)).get_attribute("aria-checked") == "true"


def toggle_switch(driver, wait, label):
    """Flip the layout switch beside `label`; returns its new state."""
    before = switch_state(driver, label)
    switch = ui.find(wait, L.layout_switch(label))
    ui.scroll_into_view(driver, switch)
    ui.js_click(driver, switch)
    WebDriverWait(driver, 5).until(lambda d: switch_state(d, label) != before)
    return not before


def geometry(driver, xpath):
    """{x, y, width, height} of the first match."""
    return ui.find(driver, xpath, timeout=10).rect


def computed_rgb(driver, xpath, prop="color"):
    """A computed colour as (r, g, b), whatever notation the browser reports it
    in (rgb, lab, oklch...): painted onto a 1x1 canvas and read back."""
    el = ui.find(driver, xpath, timeout=10)
    return tuple(driver.execute_script(
        "var c = document.createElement('canvas'); c.width = c.height = 1;"
        "var x = c.getContext('2d');"
        "x.fillStyle = getComputedStyle(arguments[0]).getPropertyValue(arguments[1]);"
        "x.fillRect(0, 0, 1, 1);"
        "return Array.from(x.getImageData(0, 0, 1, 1).data.slice(0, 3));",
        el, prop,
    ))


def computed_style(driver, xpath, prop):
    el = ui.find(driver, xpath, timeout=10)
    return driver.execute_script(
        "return getComputedStyle(arguments[0]).getPropertyValue(arguments[1]);", el, prop
    )
