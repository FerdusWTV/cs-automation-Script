"""Post Live Session editor on the Webcast Layout tab (CONST-2296).

Covers TestRail project 2, suite 7, section
'Create Portal > Sessions > Webcast Layout > Post Live Session' (C950-C971).
Each test carries `@pytest.mark.testrail(<ids>)`; run with --testrail-out and
upload the file with testrail_upload.py:

    venv\\Scripts\\pytest -v 06_post_live_test.py --env=dev ^
        --testrail-out=post_live_results.json --html=report_post_live.html --self-contained-html
    python testrail_upload.py post_live_results.json --name "Post Live Session - dev" ^
        --comment "Automated: 06_post_live_test.py"

Data contract — the suite only touches its own session:
  * It builds one webcast, SESSION_TITLE, in TARGET_PORTAL with the org account,
    adds a second language to it, and deletes it again in the last test.
  * Cleanup is scoped to the 'Automated PostLive' prefix, so session_test.py's
    'Automated Webcast *' sessions are never deleted from here.
  * The save-failure case is produced in the browser only (DevTools URL
    blocking); nothing on the server is made to fail.

Tests are ordered and share one browser (module-scoped `driver`), so run the
file as a whole.
"""

import os
import time

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait

import locators as L
import post_live_flow as pl
import ui
import webcast_flow as flow

TITLE_PREFIX = "Automated PostLive"
SESSION_TITLE = f"{TITLE_PREFIX} Webcast - 011"

TITLE_EN = "Thanks for joining"
SUBTITLE_EN = "The recording will be available soon."
TITLE_2 = "Danke fürs Zuschauen"
SUBTITLE_2 = "Die Aufzeichnung folgt in Kürze."

STATE = {"default": None, "extra": None}


# ----------------------- FIXTURES ------------------------

@pytest.fixture(scope="module")
def driver():
    options = Options()
    if os.getenv("HEADLESS", "").lower() in ("1", "true", "yes"):
        options.add_argument("--headless=new")
    for arg in ("--window-size=1920,1080", "--disable-gpu", "--no-sandbox",
                "--disable-dev-shm-usage", "--disable-extensions", "--remote-allow-origins=*"):
        options.add_argument(arg)
    options.set_capability("goog:loggingPrefs", {"performance": "ALL"})
    driver_path = os.getenv("DRIVER")
    if driver_path and os.path.exists(driver_path):
        drv = webdriver.Chrome(service=Service(driver_path), options=options)
    else:
        drv = webdriver.Chrome(options=options)
    drv.implicitly_wait(2)
    drv.maximize_window()
    yield drv
    try:
        pl.unblock(drv)
    finally:
        drv.quit()


@pytest.fixture
def wait(driver):
    return WebDriverWait(driver, 30)


@pytest.fixture
def fresh(driver, wait):
    """Each case starts from the saved state: unsaved edits discarded, default
    language selected, toast + network buffers emptied."""
    pl.remount_layout(driver, wait)
    pl.select_language(driver, wait, STATE["default"])
    pl.clear_toasts(driver)
    pl.reset_network(driver)
    return driver


# ----------------------- SETUP ---------------------------

def test_01_login_and_open_portal(driver, wait, config):
    welcome = flow.login(driver, config)
    assert "Welcome" in welcome, "Login failed — 'Welcome' not found."
    title = flow.open_portal(driver, wait, config["target_portal"])
    assert "Portal" in title, "Portal did not open."


def test_02_create_session(driver, wait):
    """Fresh session, so 'no page saved yet' really holds; plus a second language."""
    flow.open_sessions_page(driver, wait)
    flow.delete_all_webcasts(driver, wait, title_prefix=TITLE_PREFIX)
    flow.create_webcast(driver, wait, SESSION_TITLE)
    flow.activate_and_open_manage(driver, wait, SESSION_TITLE)
    ui.find(driver, L.manage_tab("Webcast Layout"), timeout=60)
    ui.wait_for_spinner(driver)
    time.sleep(3)  # let the Manage page finish loading the session before clicking on

    # A session with no webcast type crashes the Webcast Layout tab
    # ("Cannot read properties of undefined (reading 'value')" -> error page),
    # so give it one first, as session_test.py does before configure_layout.
    flow.set_webcast_type(driver, wait, "Video only")

    # The type save's own toast must be gone, or the recorder files it under
    # the layout's first load (C952).
    pl.wait_for_no_toast(driver)
    pl.install_toast_recorder(driver)
    pl.reset_network(driver)
    pl.open_layout(driver, wait)
    STATE["default"] = pl.current_language(driver)
    STATE["extra"] = "de" if STATE["default"] != "de" else "es"
    print(f"  default language '{STATE['default']}', adding '{STATE['extra']}'")


# ----------------------- FIRST LOAD ----------------------

@pytest.mark.testrail(952)
def test_10_no_page_yet_loads_quietly(driver, tr):
    """Runs straight after the first open of the tab in test_02."""
    gets = pl.calls(driver, method="GET")
    tr.check(952, gets, "no GET to post-live-session on first open")
    status = pl.wait_for_response(driver, gets[-1]["id"]) if gets else None
    tr.check(952, status == 404, f"first GET answered {status}, expected 404")
    tr.check(952, not pl.toasts(driver), f"toast(s) shown on first open: {pl.toasts(driver)}")
    tr.check(952, pl.values(driver) == ("", ""), f"inputs not empty: {pl.values(driver)}")
    tr.done()


@pytest.mark.testrail(950, 969, 970)
def test_11_block_layout_and_placeholders(driver, tr):
    tr.check(950, ui.exists(driver, L.POST_LIVE_HEADING), "'Post Live Session' heading missing")
    tr.check(950, ui.exists(driver, L.POST_LIVE_TITLE_INPUT), "Title input missing")
    tr.check(950, ui.exists(driver, L.POST_LIVE_SUBTITLE_INPUT), "Subtitle input missing")
    tr.check(950, pl.values(driver) == ("", ""), f"inputs not empty: {pl.values(driver)}")

    tr.check(970, pl.title_input(driver).get_attribute("placeholder") == "Title",
             "title placeholder is not 'Title'")
    tr.check(970, pl.subtitle_input(driver).get_attribute("placeholder") == "Subtitle",
             "subtitle placeholder is not 'Subtitle'")

    heading = pl.geometry(driver, L.POST_LIVE_HEADING)
    title = pl.geometry(driver, L.POST_LIVE_TITLE_INPUT)
    subtitle = pl.geometry(driver, L.POST_LIVE_SUBTITLE_INPUT)
    block = pl.geometry(driver, L.POST_LIVE_BLOCK)
    update = pl.geometry(driver, L.UPDATE_CONTENT_BLOCK)
    tr.check(969, heading["y"] < title["y"] < subtitle["y"],
             f"order heading/title/subtitle wrong: {heading['y']}, {title['y']}, {subtitle['y']}")
    tr.check(969, abs(title["width"] - subtitle["width"]) <= 2,
             f"inputs differ in width: {title['width']} vs {subtitle['width']}")
    # 'full width' = the inputs span their block (minus its left padding).
    tr.check(969, title["width"] >= block["width"] * 0.9,
             f"title input {title['width']}px is not full width of block {block['width']}px")
    tr.check(969, block["x"] >= update["x"] + update["width"] - 2 and abs(block["y"] - update["y"]) < 40,
             f"block is not beside Update Content: block {block}, update content {update}")
    tr.done()


# ----------------------- EMPTY SAVE ----------------------

@pytest.mark.testrail(962)
def test_12_empty_fields_create_no_page(driver, wait, fresh, tr):
    pl.toggle_switch(driver, wait, "Enable Q&A")   # 'change any other layout setting'
    pl.save(driver, wait)
    tr.check(962, pl.wait_for_layout_toast(driver), f"layout not saved; toasts: {pl.toasts(driver)}")
    time.sleep(4)                     # let any stray request go out
    writes = pl.calls(driver, method="PUT") + pl.calls(driver, method="DELETE")
    tr.check(962, not writes, f"post-live request(s) sent: {[w['method'] for w in writes]}")
    tr.check(962, not any("post live" in t.lower() for t in pl.toasts(driver)),
             f"post live toast shown: {pl.toasts(driver)}")
    tr.done()


# ----------------------- VALIDATION ----------------------

@pytest.mark.testrail(956, 960, 971)
def test_20_title_without_subtitle(driver, wait, fresh, tr):
    lang = STATE["default"]
    pl.fill(driver, wait, title=TITLE_EN)
    pl.save(driver, wait)
    toast = pl.wait_for_toast(driver, pl.VALIDATION_TOAST, timeout=10)
    tr.check(956, toast and toast.strip().endswith(lang), f"validation toast: {toast!r}")
    tr.check(956, pl.inline_error(driver) == "Subtitle is required",
             f"inline error: {pl.inline_error(driver)!r}")
    tr.check(956, not pl.calls(driver, method="PUT"), "a post-live PUT was sent")

    # C971 — small red text right under the Subtitle input.
    if pl.inline_error(driver):
        err = pl.geometry(driver, L.POST_LIVE_ERROR)
        sub = pl.geometry(driver, L.POST_LIVE_SUBTITLE_INPUT)
        color = pl.computed_rgb(driver, L.POST_LIVE_ERROR)
        size = float(pl.computed_style(driver, L.POST_LIVE_ERROR, "font-size").rstrip("px"))
        body = float(pl.computed_style(driver, "//body", "font-size").rstrip("px"))
        tr.check(971, _is_red(color), f"error colour is rgb{color}")
        tr.check(971, size <= min(body, 14), f"error font-size {size}px is not small (body {body}px)")
        tr.check(971, 0 <= err["y"] - (sub["y"] + sub["height"]) <= 12,
                 f"error not directly below subtitle: error y={err['y']}, subtitle bottom={sub['y'] + sub['height']}")
    else:
        tr.check(971, False, "no inline error to inspect")

    # C960 — typing into the field clears the inline error.
    pl.type_into_subtitle(driver, "x")
    tr.check(960, pl.inline_error(driver) is None,
             f"inline error still shown after typing: {pl.inline_error(driver)!r}")
    tr.done()


@pytest.mark.testrail(957)
def test_21_subtitle_without_title(driver, wait, fresh, tr):
    pl.fill(driver, wait, subtitle=SUBTITLE_EN)
    pl.save(driver, wait)
    toast = pl.wait_for_toast(driver, pl.VALIDATION_TOAST, timeout=10)
    tr.check(957, toast and STATE["default"] in toast, f"validation toast: {toast!r}")
    tr.check(957, pl.inline_error(driver) == "Title is required",
             f"inline error: {pl.inline_error(driver)!r}")
    tr.check(957, not pl.calls(driver, method="PUT"), "a post-live PUT was sent")
    tr.done()


@pytest.mark.testrail(958)
def test_22_whitespace_title_is_empty(driver, wait, fresh, tr):
    pl.fill(driver, wait, title="     ", subtitle=SUBTITLE_EN)
    pl.save(driver, wait)
    toast = pl.wait_for_toast(driver, pl.VALIDATION_TOAST, timeout=10)
    tr.check(958, toast, f"save not blocked; toasts: {pl.toasts(driver)}")
    tr.check(958, pl.inline_error(driver) == "Title is required",
             f"inline error: {pl.inline_error(driver)!r}")
    tr.check(958, not pl.calls(driver, method="PUT"), "a post-live PUT was sent")
    tr.done()


@pytest.mark.testrail(961)
def test_23_error_blocks_whole_layout_save(driver, wait, fresh, tr):
    qa_before = pl.switch_state(driver, "Enable Q&A")
    pl.toggle_switch(driver, wait, "Enable Q&A")
    pl.fill(driver, wait, title=TITLE_EN)
    pl.save(driver, wait)
    toast = pl.wait_for_toast(driver, pl.VALIDATION_TOAST, timeout=10)
    if not toast:
        driver.save_screenshot("failure_post_live_c961.png")
    tr.check(961, toast, f"no validation toast; toasts: {pl.toasts(driver)}")
    tr.check(961, pl.inline_error(driver) == "Subtitle is required",
             f"inline error: {pl.inline_error(driver)!r} — did Save run?")
    time.sleep(3)
    layout_writes = [c for c in pl.calls(driver, pl.LAYOUT_API_FRAGMENT) if c["method"] in ("PUT", "POST")]
    text_writes = pl.calls(driver, pl.INITIAL_TEXT_FRAGMENT, "PUT")
    tr.check(961, not layout_writes, f"webcast-layout request sent: {layout_writes}")
    tr.check(961, not text_writes, "initial-text request sent")
    pl.remount_layout(driver, wait)
    tr.check(961, pl.switch_state(driver, "Enable Q&A") == qa_before,
             "the Q&A change was persisted despite the blocked save")
    tr.done()


# ----------------------- SAVE / LOAD ---------------------

@pytest.mark.testrail(953, 965)
def test_30_save_title_and_subtitle_trimmed(driver, wait, fresh, tr):
    lang = STATE["default"]
    pl.fill(driver, wait, title=f"   {TITLE_EN}  ", subtitle=f"  {SUBTITLE_EN}   ")
    pl.save(driver, wait)
    tr.check(953, pl.wait_for_toast(driver, pl.SAVED_TOAST), f"toasts: {pl.toasts(driver)}")
    put = pl.wait_for_call(driver, "PUT")
    tr.check(953, put, "no PUT to post-live-session")
    if put:
        tr.check(953, pl.wait_for_response(driver, put["id"]) in (200, 201, 204),
                 f"PUT answered {pl.status_of(driver, put['id'])}")
        payload = pl.put_payload(driver) or {}
        entry = payload.get(lang, {})
        tr.check(953, entry.get("header", "").strip() == TITLE_EN and entry.get("body", "").strip() == SUBTITLE_EN,
                 f"PUT payload {payload}")
        tr.check(965, entry == {"header": TITLE_EN, "body": SUBTITLE_EN},
                 f"payload not trimmed: {entry}")
    pl.remount_layout(driver, wait)
    tr.check(965, pl.values(driver) == (TITLE_EN, SUBTITLE_EN), f"stored values: {pl.values(driver)}")
    tr.done()


@pytest.mark.testrail(951)
def test_31_saved_page_is_loaded(driver, wait, fresh, tr):
    """`fresh` remounted the tab, which re-runs the GET."""
    gets = pl.calls(driver, method="GET")
    if not gets:   # the GET may have fired before the network buffer was reset
        pl.remount_layout(driver, wait)
        gets = pl.calls(driver, method="GET")
    tr.check(951, gets, "no GET to post-live-session on open")
    if gets:
        tr.check(951, pl.wait_for_response(driver, gets[-1]["id"]) == 200,
                 f"GET answered {pl.status_of(driver, gets[-1]['id'])}")
    tr.check(951, pl.values(driver) == (TITLE_EN, SUBTITLE_EN), f"loaded: {pl.values(driver)}")
    tr.done()


@pytest.mark.testrail(954)
def test_32_values_persist_after_reload(driver, wait, tr):
    pl.reload_layout(driver, wait)
    pl.select_language(driver, wait, STATE["default"])
    tr.check(954, pl.values(driver) == (TITLE_EN, SUBTITLE_EN), f"after reload: {pl.values(driver)}")
    tr.done()


@pytest.mark.testrail(966)
def test_33_legacy_html_subtitle_loads_as_text(driver, wait, fresh, tr):
    lang = STATE["default"]
    pl.remount_layout(driver, wait)   # makes sure a GET (with auth) is in the log
    status = pl.put_raw(driver, {lang: {"header": TITLE_EN,
                                        "body": "<p>Thanks for <b>watching</b></p>"}})
    tr.check(966, status in (200, 201, 204), f"seeding the legacy page answered {status}")
    pl.remount_layout(driver, wait)
    tr.check(966, pl.values(driver)[1] == "Thanks for watching",
             f"subtitle shows {pl.values(driver)[1]!r}")
    # Put the plain page back for the following cases.
    pl.fill(driver, wait, title=TITLE_EN, subtitle=SUBTITLE_EN)
    pl.save(driver, wait)
    pl.wait_for_toast(driver, pl.SAVED_TOAST)
    tr.done()


# ----------------------- LANGUAGES -----------------------

@pytest.mark.testrail(955)
def test_40_stored_per_language(driver, wait, tr):
    pl.add_language(driver, wait, STATE["extra"])
    pl.open_layout(driver, wait)
    pl.clear_toasts(driver)
    pl.reset_network(driver)
    default, extra = STATE["default"], STATE["extra"]

    pl.select_language(driver, wait, extra)
    tr.check(955, pl.values(driver) == ("", ""),
             f"'{extra}' shows another language's values: {pl.values(driver)}")
    pl.fill(driver, wait, title=TITLE_2, subtitle=SUBTITLE_2)
    pl.select_language(driver, wait, default)
    tr.check(955, pl.values(driver) == (TITLE_EN, SUBTITLE_EN),
             f"'{default}' changed after editing '{extra}': {pl.values(driver)}")
    pl.save(driver, wait)
    tr.check(955, pl.wait_for_toast(driver, pl.SAVED_TOAST), f"toasts: {pl.toasts(driver)}")
    pl.wait_for_call(driver, "PUT")
    payload = pl.put_payload(driver) or {}
    tr.check(955, payload.get(default) == {"header": TITLE_EN, "body": SUBTITLE_EN}
             and payload.get(extra) == {"header": TITLE_2, "body": SUBTITLE_2},
             f"PUT payload {payload}")

    pl.reload_layout(driver, wait)
    pl.select_language(driver, wait, default)
    tr.check(955, pl.values(driver) == (TITLE_EN, SUBTITLE_EN), f"'{default}' after reload: {pl.values(driver)}")
    pl.select_language(driver, wait, extra)
    tr.check(955, pl.values(driver) == (TITLE_2, SUBTITLE_2), f"'{extra}' after reload: {pl.values(driver)}")
    tr.done()


@pytest.mark.testrail(959)
def test_41_error_lists_every_incomplete_language(driver, wait, fresh, tr):
    default, extra = STATE["default"], STATE["extra"]
    pl.fill(driver, wait, title=TITLE_EN, subtitle="")
    pl.select_language(driver, wait, extra)
    pl.fill(driver, wait, title="", subtitle=SUBTITLE_2)
    pl.save(driver, wait)
    toast = pl.wait_for_toast(driver, pl.VALIDATION_TOAST, timeout=10) or ""
    listed = [c.strip() for c in toast.split(":", 1)[-1].split(",")]
    tr.check(959, sorted(listed) == sorted([default, extra]),
             f"toast lists {listed}, expected {default} and {extra}: {toast!r}")
    tr.check(959, not pl.calls(driver, method="PUT"), "a post-live PUT was sent")
    tr.done()


@pytest.mark.testrail(964)
def test_42_clearing_one_language_keeps_others(driver, wait, fresh, tr):
    default, extra = STATE["default"], STATE["extra"]
    pl.select_language(driver, wait, extra)
    pl.fill(driver, wait, title="", subtitle="")
    pl.save(driver, wait)
    tr.check(964, pl.wait_for_toast(driver, pl.SAVED_TOAST), f"toasts: {pl.toasts(driver)}")
    pl.wait_for_call(driver, "PUT")
    payload = pl.put_payload(driver) or {}
    tr.check(964, list(payload) == [default], f"PUT carries {list(payload)}, expected only '{default}'")

    pl.reload_layout(driver, wait)
    pl.select_language(driver, wait, default)
    tr.check(964, pl.values(driver) == (TITLE_EN, SUBTITLE_EN), f"'{default}' after reload: {pl.values(driver)}")
    pl.select_language(driver, wait, extra)
    tr.check(964, pl.values(driver) == ("", ""), f"'{extra}' after reload: {pl.values(driver)}")
    tr.done()


# ----------------------- FAILURE / REMOVE ----------------

@pytest.mark.testrail(968)
def test_50_save_failure_shows_error(driver, wait, fresh, tr):
    pl.fill(driver, wait, title=f"{TITLE_EN}!", subtitle=SUBTITLE_EN)
    pl.block_api(driver)
    try:
        pl.save(driver, wait)
        tr.check(968, pl.wait_for_layout_toast(driver), f"layout save did not complete: {pl.toasts(driver)}")
        time.sleep(3)
        known = (pl.SAVED_TOAST, pl.REMOVED_TOAST, "Content updated successfully", *pl.LAYOUT_TOASTS)
        errors = [t for t in pl.toasts(driver) if not any(k in t for k in known)]
        tr.check(968, errors, f"no error toast for the failed post-live save; toasts: {pl.toasts(driver)}")
        tr.check(968, not any(pl.SAVED_TOAST in t for t in pl.toasts(driver)),
                 "success toast shown although the request failed")
        print(f"  error toast(s): {errors}")
    finally:
        pl.unblock(driver)
    pl.remount_layout(driver, wait)
    tr.check(968, pl.values(driver)[0] == TITLE_EN, f"failed save changed the page: {pl.values(driver)}")
    tr.done()


@pytest.mark.testrail(963)
def test_51_clearing_every_language_removes_page(driver, wait, fresh, tr):
    for code in (STATE["default"], STATE["extra"]):
        pl.select_language(driver, wait, code)
        pl.fill(driver, wait, title="", subtitle="")
    pl.save(driver, wait)
    tr.check(963, pl.wait_for_toast(driver, pl.REMOVED_TOAST), f"toasts: {pl.toasts(driver)}")
    delete = pl.wait_for_call(driver, "DELETE")
    tr.check(963, delete, "no DELETE to post-live-session")
    tr.check(963, not pl.calls(driver, method="PUT"), "a PUT was sent as well")

    pl.reset_network(driver)
    pl.reload_layout(driver, wait)
    for code in (STATE["default"], STATE["extra"]):
        pl.select_language(driver, wait, code)
        tr.check(963, pl.values(driver) == ("", ""), f"'{code}' after reload: {pl.values(driver)}")
    gets = pl.calls(driver, method="GET")
    if gets:
        tr.check(963, pl.wait_for_response(driver, gets[-1]["id"]) == 404,
                 f"GET after removal answered {pl.status_of(driver, gets[-1]['id'])}")
    tr.done()


# ----------------------- NOT AUTOMATABLE HERE ------------

@pytest.mark.testrail(967)
def test_60_portal_shows_page_after_live_ends():
    pytest.skip("Needs a session whose live window has ended, viewed on the attendee "
                "portal; a fresh automation session is scheduled in the future.")


# ----------------------- CLEANUP -------------------------

def test_99_delete_session(driver, wait):
    ui.click(driver, wait, L.BACK_BTN, scroll=True, settle=2)
    flow.delete_all_webcasts(driver, wait, title_prefix=TITLE_PREFIX)


def _is_red(rgb):
    """True when the red channel clearly dominates an (r, g, b) colour."""
    r, g, b = rgb
    return r > 150 and r > g * 1.5 and r > b * 1.5
