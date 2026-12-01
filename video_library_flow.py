"""Helpers for the Video Library suite (05_video_library_test.py).

Three groups:

* **Network** - Chrome DevTools hooks. Every request the page makes is read from
  the `performance` log into one buffer (reading the log empties it, so a single
  buffer is the only way two helpers can both see a request). Blocking and
  throttling make the error and in-flight states reachable on demand.
* **Admin** - the Video Library step of the portal wizard
  (wtv.sharestudio2.0 `components/VideoLibrary/`).
* **Portal** - the attendee page `/{portalID}/video-library`
  (wtv.sharestudio-portal, shared markup in `components/Theme/utils/`).

Test assets are generated with ffmpeg into a temp folder, so the suite does not
depend on files someone keeps on their desktop. Without ffmpeg it falls back to
VIDEO_PATH / HEADSHOT_PATH.
"""

import json
import os
import shutil
import subprocess
import time

from selenium.common.exceptions import (
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

import ui


def wait(driver, timeout=30):
    return WebDriverWait(driver, timeout)


def dump(driver, label):
    """Screenshot + page source for post-mortem; returns a note for the failure message."""
    try:
        driver.save_screenshot(f"failure_vl_{label}.png")
        with open(f"failure_vl_{label}.html", "w", encoding="utf-8") as fh:
            fh.write(driver.page_source)
    except WebDriverException:
        return "(diagnostics could not be saved)"
    return f"diagnostics saved to failure_vl_{label}.png / .html"


def visible(elements):
    out = []
    for e in elements:
        try:
            if e.is_displayed():
                out.append(e)
        except StaleElementReferenceException:
            pass
    return out


# ==========================================================================
# Test assets
# ==========================================================================

def _ffmpeg():
    return shutil.which("ffmpeg")


def _run_ffmpeg(args):
    subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", *args], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _blank_file(path, size):
    """A file of exactly `size` bytes without writing them: only the size is checked."""
    with open(path, "wb") as fh:
        fh.seek(size - 1)
        fh.write(b"\0")
    return path


def build_assets(folder, config):
    """Create every file the suite uploads. Returns {name: path}."""
    os.makedirs(folder, exist_ok=True)
    p = lambda name: os.path.join(folder, name)  # noqa: E731
    assets = {}

    if _ffmpeg():
        src = ["-f", "lavfi", "-i", "testsrc=duration=8:size=480x270:rate=24",
               "-f", "lavfi", "-i", "sine=frequency=440:duration=8"]
        _run_ffmpeg([*src, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                     "-shortest", p("vl_clip.mp4")])
        _run_ffmpeg([*src, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                     "-shortest", p("vl_clip.mkv")])
        # A heavier clip, so a throttled upload lasts long enough to watch.
        _run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=duration=10:size=1280x720:rate=30",
                     "-c:v", "libx264", "-b:v", "3000k", "-pix_fmt", "yuv420p",
                     p("vl_progress.mp4")])
        _run_ffmpeg(["-f", "lavfi", "-i", "testsrc=size=640x360", "-frames:v", "1",
                     p("vl_thumb_landscape.jpg")])
        _run_ffmpeg(["-f", "lavfi", "-i", "smptebars=size=360x640", "-frames:v", "1",
                     p("vl_thumb_portrait.jpg")])
        assets.update({
            "mp4": p("vl_clip.mp4"), "mkv": p("vl_clip.mkv"),
            "progress_mp4": p("vl_progress.mp4"),
            "thumb_landscape": p("vl_thumb_landscape.jpg"),
            "thumb_portrait": p("vl_thumb_portrait.jpg"),
        })
    else:
        video = config.get("video_path")
        thumb = config.get("headshot_path")
        if not (video and os.path.exists(video) and thumb and os.path.exists(thumb)):
            raise RuntimeError("ffmpeg is not on PATH and VIDEO_PATH / HEADSHOT_PATH are not set.")
        shutil.copy(video, p("vl_clip.mp4"))
        shutil.copy(video, p("vl_clip.mkv"))
        assets.update({
            "mp4": p("vl_clip.mp4"), "mkv": p("vl_clip.mkv"), "progress_mp4": p("vl_clip.mp4"),
            "thumb_landscape": thumb, "thumb_portrait": thumb,
        })

    # Unsupported containers: real video bytes, wrong extension - the browser
    # derives the MIME type from the extension, which is what the dropzone checks.
    shutil.copy(assets["mp4"], p("vl_clip.mov"))
    shutil.copy(assets["mp4"], p("vl_clip.avi"))
    assets["mov"], assets["avi"] = p("vl_clip.mov"), p("vl_clip.avi")

    # Size-limit files: never uploaded (rejected client-side or blocked).
    assets["oversize_mp4"] = _blank_file(p("vl_oversize.mp4"), 601 * 1000 * 1000)
    assets["edit_size_mp4"] = _blank_file(p("vl_300mb.mp4"), 300 * 1000 * 1000)
    # Over the 1 MB thumbnail limit; content is irrelevant, the size check runs first.
    with open(p("vl_big_thumb.png"), "wb") as fh:
        fh.write(os.urandom(int(1.5 * 1024 * 1024)))
    assets["big_thumb"] = p("vl_big_thumb.png")
    return assets


# ==========================================================================
# Network (Chrome DevTools)
# ==========================================================================

# Every Network.* message read from the performance log, oldest first.
_EVENTS = []


def collect(driver):
    """Move whatever the performance log holds into the buffer and return it."""
    try:
        entries = driver.get_log("performance")
    except WebDriverException:
        return _EVENTS
    for entry in entries:
        try:
            message = json.loads(entry["message"])["message"]
        except (ValueError, KeyError):
            continue
        if message.get("method", "").startswith("Network."):
            _EVENTS.append(message)
    return _EVENTS


def reset_network_log(driver):
    collect(driver)
    _EVENTS.clear()


def requests(driver, fragment, method=None):
    """Requests whose URL contains `fragment` (and match `method`), as dicts."""
    out = []
    for message in collect(driver):
        if message["method"] != "Network.requestWillBeSent":
            continue
        req = message["params"]["request"]
        if fragment in req.get("url", "") and (method is None or req.get("method") == method):
            out.append({
                "id": message["params"]["requestId"],
                "url": req["url"],
                "method": req["method"],
                "body": req.get("postData"),
            })
    return out


def response_json(driver, request_id):
    try:
        raw = driver.execute_cdp_cmd("Network.getResponseBody", {"requestId": request_id})
        return json.loads(raw.get("body") or "null")
    except (WebDriverException, ValueError):
        return None


def enable_network(driver):
    driver.execute_cdp_cmd("Network.enable", {})


def block_urls(driver, patterns):
    """Fail every request matching one of `patterns` (wildcards: *). [] unblocks."""
    enable_network(driver)
    driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": list(patterns)})


def throttle(driver, latency_ms=0, upload_kbps=-1, download_kbps=-1):
    enable_network(driver)
    to_bytes = lambda kbps: -1 if kbps < 0 else int(kbps * 1024 / 8)  # noqa: E731
    driver.execute_cdp_cmd("Network.emulateNetworkConditions", {
        "offline": False,
        "latency": latency_ms,
        "uploadThroughput": to_bytes(upload_kbps),
        "downloadThroughput": to_bytes(download_kbps),
    })


def unthrottle(driver):
    throttle(driver)


def console_errors(driver):
    try:
        return [e["message"] for e in driver.get_log("browser") if e.get("level") == "SEVERE"]
    except WebDriverException:
        return []


# ==========================================================================
# Toasts (SweetAlert)
# ==========================================================================

SWAL = "swal2-html-container"


def toast_text(driver):
    return driver.execute_script(
        f"var e=document.getElementById('{SWAL}');"
        "return e && e.offsetParent !== null ? e.textContent.trim() : '';"
    )


def wait_toast(driver, timeout=15, contains=None):
    """Text of the next toast, or '' when none appears within `timeout`."""
    try:
        return wait(driver, timeout).until(
            lambda d: (lambda t: t if t and (contains is None or contains.lower() in t.lower())
                       else False)(toast_text(d))
        )
    except TimeoutException:
        return ""


def dismiss_toast(driver):
    """Close any toast so the next wait cannot read a stale one."""
    driver.execute_script("if (window.Swal) { Swal.close(); }"
                          "document.querySelectorAll('.swal2-container').forEach(e => e.remove());")
    time.sleep(0.3)


# ==========================================================================
# Admin - authenticated API calls (setup and verification only)
# ==========================================================================

def api(driver, method, url, json_body=None, form=None, timeout=60):
    """Call the admin's backend as the logged-in user.

    The token comes from the admin's own `/api/auth/get-token`, the same route
    its axios client uses. `form` is a {field: string} map sent as multipart.
    Returns {"status": int, "body": parsed-or-text}.
    """
    driver.set_script_timeout(timeout)
    return driver.execute_async_script(
        """
        const [method, url, jsonBody, form, done] = arguments;
        fetch('/api/auth/get-token').then(r => r.json()).then(({accessToken}) => {
            const headers = {Authorization: 'Bearer ' + accessToken};
            let body;
            if (form) {
                body = new FormData();
                Object.entries(form).forEach(([k, v]) => body.append(k, v));
            } else if (jsonBody !== null) {
                body = JSON.stringify(jsonBody);
                headers['Content-Type'] = 'application/json';
            }
            return fetch(url, {method, headers, body});
        }).then(async r => {
            const text = await r.text();
            let parsed = text;
            try { parsed = JSON.parse(text); } catch (e) {}
            done({status: r.status, body: parsed});
        }).catch(e => done({status: 0, body: String(e)}));
        """,
        method, url, json_body, form,
    )


# ==========================================================================
# Admin - the Video Library step
# ==========================================================================

CONTAINER = "//div[contains(@class,'video-library-container')]"
ADD_VIDEO_BTN = "//button[contains(normalize-space(),'+ Add Video')]"
ADD_CATEGORY_BTN = "//button[contains(normalize-space(),'+ Add Category')]"
SAVE_NEXT_BTN = f"{CONTAINER}//button[normalize-space()='Save & Next']"
SEARCH_INPUT = f"{CONTAINER}//input[@placeholder='Search by Title...']"
ROWS_CSS = ".video-dragable-row > div.custom-table-header"
PAGE_SWITCH = f"{CONTAINER}//div[contains(@class,'header-title-container')]//input[@type='checkbox']"
PAGE_SWITCH_LABEL = (f"{CONTAINER}//div[contains(@class,'header-title-container')]"
                     "//div[contains(@class,'switch-button-container')]/div[last()]")


def open_step(driver, admin_url, portal_id, page="videolibrary", settle=6):
    driver.get(f"{admin_url}/{portal_id}/{page}")
    if page == "videolibrary":
        wait(driver, 60).until(EC.presence_of_element_located((By.XPATH, CONTAINER)))
        wait_table_loaded(driver)
    time.sleep(settle if page != "videolibrary" else 1)


def wait_table_loaded(driver, timeout=60):
    """Until the 'Please wait...' row is gone (the list request has settled)."""
    wait(driver, timeout).until(lambda d: not d.find_elements(
        By.XPATH, f"{CONTAINER}//div[contains(normalize-space(),'Please wait...')]"))
    time.sleep(1)


def rows(driver):
    return driver.find_elements(By.CSS_SELECTOR, ROWS_CSS)


def row_cells(row):
    """[thumbnail, title, category, created, type, action] cell texts of one row."""
    cells = row.find_elements(By.XPATH, "./div")
    return [c.text.strip() for c in cells]


def table(driver):
    """Every row on the current page as {title, category, created, type}."""
    out = []
    for row in rows(driver):
        cells = row_cells(row)
        if len(cells) >= 5:
            out.append({"title": cells[1], "category": cells[2], "created": cells[3], "type": cells[4]})
    return out


def row_for(driver, title):
    for row in rows(driver):
        cells = row_cells(row)
        if len(cells) > 1 and cells[1] == title:
            return row
    return None


def total_count(driver):
    text = driver.find_element(By.CSS_SELECTOR, ".total-count-container").text
    return int(text.replace("Total", "").strip() or 0)


def empty_message(driver):
    found = driver.find_elements(
        By.XPATH, f"{CONTAINER}//div[contains(@class,'video-dragable-row')]"
                  "/div[contains(@class,'text-center')]")
    return found[0].text.strip() if found else ""


def search(driver, term):
    box = driver.find_element(By.XPATH, SEARCH_INPUT)
    box.send_keys(Keys.CONTROL, "a")
    box.send_keys(Keys.BACKSPACE)
    if term:
        box.send_keys(term)
    time.sleep(1)


# --- modals -----------------------------------------------------------------

def modal(driver, title, timeout=20):
    """The visible antd modal whose header title is `title`."""
    xpath = (f"//div[contains(@class,'ant-modal-wrap')][.//*[contains(@class,'title')]"
             f"[normalize-space()='{title}']]")

    def find(d):
        found = visible(d.find_elements(By.XPATH, xpath))
        return found[0] if found else False

    return wait(driver, timeout).until(find)


def modal_open(driver, title):
    xpath = (f"//div[contains(@class,'ant-modal-wrap')][.//*[contains(@class,'title')]"
             f"[normalize-space()='{title}']]")
    return bool(visible(driver.find_elements(By.XPATH, xpath)))


def wait_modal_closed(driver, title, timeout=60):
    wait(driver, timeout).until(lambda d: not modal_open(d, title))
    time.sleep(1)


def close_modal(driver, title):
    m = modal(driver, title)
    ui.js_click(driver, m.find_element(By.CSS_SELECTOR, ".right-top-close-container"))
    wait_modal_closed(driver, title)


def open_add_video(driver):
    ui.js_click(driver, driver.find_element(By.XPATH, ADD_VIDEO_BTN))
    return modal(driver, "Add Video")


def open_add_category(driver):
    ui.js_click(driver, driver.find_element(By.XPATH, ADD_CATEGORY_BTN))
    return modal(driver, "Add Category")


def field_errors(m):
    """{field: error text} for the title/description/videoType error slots."""
    out = {}
    for name in ("title", "description", "videoType"):
        found = m.find_elements(
            By.XPATH, f".//*[@name='{name}']/ancestor::div[1]/following-sibling::div[contains(@class,'text-red')]"
                      f" | .//*[@name='{name}']/ancestor::div[contains(@class,'videoLibrary-video-type-container')]"
                      "/div[contains(@class,'text-red')]")
        out[name] = found[0].text.strip() if found else ""
    return out


def fill(element, text):
    element.send_keys(Keys.CONTROL, "a")
    element.send_keys(Keys.BACKSPACE)
    if text:
        element.send_keys(text)


def submit(driver, m):
    ui.js_click(driver, m.find_element(By.CSS_SELECTOR, "button[type='submit']"))


def video_type_radios(m):
    return {r.get_attribute("value"): r for r in m.find_elements(By.CSS_SELECTOR, "input[name='videoType']")}


def choose_type(driver, m, value):
    ui.js_click(driver, video_type_radios(m)[value])
    time.sleep(0.5)


def checked_type(m):
    for value, radio in video_type_radios(m).items():
        if radio.is_selected():
            return value
    return ""


def video_file_input(m):
    return m.find_element(
        By.XPATH, ".//div[contains(@class,'resource-drop-zone')]"
                  "[not(ancestor::div[contains(@class,'video-library-thumbnail-upload')])]//input[@type='file']")


def attach_video(driver, m, path):
    file_input = video_file_input(m)
    driver.execute_script("arguments[0].style.display='block';", file_input)
    file_input.send_keys(os.path.abspath(path))
    time.sleep(1.5)


def attached_video(m):
    """(file name, size label) shown in the preview, or None when nothing is attached."""
    found = m.find_elements(By.CSS_SELECTOR, ".uploaded-files")
    if not found:
        return None
    preview = found[-1]
    name = preview.text.split("\n")[0].strip()
    size = preview.find_elements(By.CSS_SELECTOR, ".upload-file-icon-size")
    return name, (size[0].text.strip() if size else "")


def clear_attached_video(driver, m):
    icon = m.find_elements(By.CSS_SELECTOR, ".uploaded-files .upload-file-clear-icon")[-1]
    ui.js_click(driver, icon)
    time.sleep(1)


def dropzone_text(m):
    zone = m.find_element(
        By.XPATH, ".//div[contains(@class,'resource-drop-zone')]"
                  "[not(ancestor::div[contains(@class,'video-library-thumbnail-upload')])]")
    return zone.text


def thumbnail_input(m):
    return m.find_element(By.CSS_SELECTOR, ".video-library-thumbnail-upload input[type='file']")


def attach_thumbnail(driver, m, path, crop=True):
    """Drop a thumbnail and confirm the crop modal (a crop drag is needed for 'Set')."""
    file_input = thumbnail_input(m)
    driver.execute_script("arguments[0].style.display='block';", file_input)
    file_input.send_keys(os.path.abspath(path))
    if not crop:
        time.sleep(2)
        return
    w = wait(driver, 20)
    w.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".crop-image-modal")))
    handle = w.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".ReactCrop__drag-handle.ord-se")))
    ActionChains(driver).click_and_hold(handle).move_by_offset(-12, -9).release().perform()
    time.sleep(1.5)
    ui.js_click(driver, w.until(EC.element_to_be_clickable(
        (By.XPATH, "//div[contains(@class,'crop-image-modal')]//button[normalize-space()='Set']"))))
    w.until(EC.invisibility_of_element_located((By.CSS_SELECTOR, ".crop-image-modal")))
    time.sleep(1)


# --- antd Select (category, page size) --------------------------------------

OPEN_DROPDOWN = ("//div[contains(concat(' ', normalize-space(@class), ' '), ' ant-select-dropdown ')"
                 " and not(contains(@class,'ant-select-dropdown-hidden'))]")


def _select_box(scope, xpath):
    return scope.find_element(By.XPATH, xpath)


def open_select(driver, select):
    """Open an antd Select with a real click (antd ignores a JS click)."""
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", select)
    time.sleep(0.3)
    target = select.find_elements(By.CSS_SELECTOR, ".ant-select-selector, .ant-select-content") or [select]
    ActionChains(driver).move_to_element(target[0]).click().perform()
    return wait(driver, 10).until(lambda d: visible(d.find_elements(By.XPATH, OPEN_DROPDOWN)) or False)[0]


def dropdown_options(dropdown):
    names = []
    for opt in dropdown.find_elements(By.CSS_SELECTOR, ".ant-select-item-option"):
        label = (opt.get_attribute("title") or opt.text or "").strip()
        if label:
            names.append(label)
    return names


def pick_option(driver, dropdown, label):
    opt = wait(driver, 10).until(lambda d: [
        o for o in dropdown.find_elements(By.CSS_SELECTOR, ".ant-select-item-option")
        if (o.get_attribute("title") or o.text or "").strip() == label] or False)[0]
    ui.js_click(driver, opt)
    time.sleep(0.8)


def close_dropdown(driver):
    ActionChains(driver).send_keys(Keys.ESCAPE).perform()
    time.sleep(0.5)


def category_select(m):
    return m.find_element(
        By.XPATH, ".//p[normalize-space()='Category']/following-sibling::*[contains(@class,'ant-select')][1]"
                  " | .//p[normalize-space()='Category']/following-sibling::*//div[contains(@class,'ant-select')][1]")


def selected_category(m):
    box = category_select(m)
    for css in (".ant-select-selection-item", ".ant-select-content"):
        found = box.find_elements(By.CSS_SELECTOR, css)
        if found:
            text = (found[0].get_attribute("title") or found[0].text or "").strip()
            if text and text != "Select Category":
                return text
    return ""


def choose_category(driver, m, name):
    dropdown = open_select(driver, category_select(m))
    pick_option(driver, dropdown, name)


def clear_category(driver, m):
    box = category_select(m)
    ActionChains(driver).move_to_element(box).perform()
    time.sleep(0.5)
    clear = box.find_element(By.CSS_SELECTOR, ".ant-select-clear")
    ActionChains(driver).move_to_element(clear).click().perform()
    time.sleep(0.8)


def set_page_size(driver, size):
    select = driver.find_element(By.CSS_SELECTOR, ".search-filter-section .ant-select")
    dropdown = open_select(driver, select)
    pick_option(driver, dropdown, str(size))
    wait_table_loaded(driver)


def page_numbers(driver):
    """Page labels in the paginator, e.g. ['1', '2']."""
    labels = []
    for li in driver.find_elements(By.CSS_SELECTOR, ".common-pagination-style ul.pagination li"):
        cls = li.get_attribute("class") or ""
        if "previous" in cls or "next" in cls or "break" in cls:
            continue
        if li.text.strip().isdigit():
            labels.append(li.text.strip())
    return labels


def go_to_page(driver, label):
    link = driver.find_element(
        By.XPATH, f"//div[contains(@class,'common-pagination-style')]//li/a[normalize-space()='{label}']")
    ui.js_click(driver, link)
    wait_table_loaded(driver)


# --- the video form, end to end --------------------------------------------

def add_video(driver, assets, title, description, video_type, category=None,
              thumbnail=None, video="mp4", timeout=180):
    """Create one video through the Add Video modal and wait for its row."""
    m = open_add_video(driver)
    fill(m.find_element(By.ID, "title"), title)
    fill(m.find_element(By.ID, "description"), description)
    if category:
        choose_category(driver, m, category)
    if thumbnail:
        attach_thumbnail(driver, m, assets[thumbnail])
    choose_type(driver, m, video_type)
    attach_video(driver, m, assets[video])
    submit(driver, m)
    wait_modal_closed(driver, "Add Video", timeout)
    wait_table_loaded(driver)


def open_edit(driver, title):
    row = row_for(driver, title)
    assert row is not None, f"No row titled {title!r} on this page: {[r['title'] for r in table(driver)]}"
    edit = row.find_element(By.XPATH, ".//button[.//*[name()='svg']][1]")
    ui.js_click(driver, edit)
    m = modal(driver, "Edit Video")
    time.sleep(1.5)  # enableReinitialize fills the form after the open
    return m


def click_delete(driver, title):
    row = row_for(driver, title)
    assert row is not None, f"No row titled {title!r} on this page."
    buttons = row.find_elements(By.CSS_SELECTOR, ".action-title-container button")
    ui.js_click(driver, buttons[-1])
    return confirmation(driver, "Delete Video")


def confirmation(driver, heading, timeout=15):
    xpath = (f"//div[contains(@class,'confirmation-modal')][.//h5[normalize-space()='{heading}']]")

    def find(d):
        found = visible(d.find_elements(By.XPATH, xpath))
        return found[0] if found else False

    return wait(driver, timeout).until(find)


def confirmation_open(driver, heading):
    xpath = f"//div[contains(@class,'confirmation-modal')][.//h5[normalize-space()='{heading}']]"
    return bool(visible(driver.find_elements(By.XPATH, xpath)))


def confirm(driver, dialog):
    ui.js_click(driver, dialog.find_element(By.XPATH, ".//button[normalize-space()='Confirm']"))


def cancel(driver, dialog, heading):
    ui.js_click(driver, dialog.find_element(By.CSS_SELECTOR, ".ant-modal-close"))
    wait(driver, 15).until(lambda d: not confirmation_open(d, heading))
    time.sleep(0.5)


# --- categories ---------------------------------------------------------------

def chips(driver):
    out = []
    for chip in driver.find_elements(By.CSS_SELECTOR, ".video-category-chip"):
        out.append({
            "name": chip.find_element(By.CSS_SELECTOR, ".video-category-chip-title").text.strip(),
            "count": chip.find_element(By.CSS_SELECTOR, ".video-category-chip-badge").text.strip(),
            "title_attr": chip.get_attribute("title") or "",
            "element": chip,
        })
    return out


def chip(driver, name):
    for c in chips(driver):
        if c["name"] == name:
            return c
    return None


def count_pill(driver):
    found = driver.find_elements(By.CSS_SELECTOR, ".video-category-count-pill")
    return found[0].text.strip() if found else None


def add_category(driver, title, description, expect_close=True):
    m = open_add_category(driver)
    fill(m.find_element(By.ID, "category-title"), title)
    fill(m.find_element(By.ID, "category-description"), description)
    submit(driver, m)
    if expect_close:
        wait_modal_closed(driver, "Add Category")
    return m


def hover_tooltip(driver, element, timeout=8):
    """Text of the antd tooltip shown while hovering `element`."""
    ActionChains(driver).move_to_element(element).perform()
    try:
        tip = wait(driver, timeout).until(lambda d: visible(d.find_elements(
            By.CSS_SELECTOR, ".ant-tooltip:not(.ant-tooltip-hidden) .ant-tooltip-inner")) or False)
        return tip[0].text.strip()
    except TimeoutException:
        return ""
    finally:
        ActionChains(driver).move_by_offset(0, 200).perform()


# --- drag and drop (keyboard, as @hello-pangea/dnd supports) --------------------

def keyboard_move_row(driver, index, steps_down):
    """Lift row `index` with Space, move it with ArrowDown, drop it with Space."""
    handle = rows(driver)[index]
    driver.execute_script("arguments[0].scrollIntoView({block:'center'}); arguments[0].focus();", handle)
    time.sleep(0.5)
    actions = ActionChains(driver)
    actions.send_keys(Keys.SPACE).pause(0.6)
    for _ in range(steps_down):
        actions.send_keys(Keys.ARROW_DOWN).pause(0.6)
    actions.send_keys(Keys.SPACE).pause(1)
    actions.perform()
    time.sleep(1)


# ==========================================================================
# Portal (attendee)
# ==========================================================================

PILL_CSS = "nav.video-category-filter button.category-pill"
CARD_XPATH = "//div[contains(@class,'video-card-module')]"
GROUP_CSS = "section.video-category-group"
SEARCH_CSS = ".video-library-filters .common-search-box-container input"
EMPTY_CSS = ".video-library-empty-state"


def portal_open(driver, url, settle=6):
    driver.get(url)
    time.sleep(settle)
    wait(driver, 60).until(lambda d: d.execute_script("return document.readyState") == "complete")


def wait_library(driver, timeout=60):
    """Until the library module is rendered (it only renders once videos load)."""
    return wait(driver, timeout).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, ".video-library-module")))


def nav_labels(driver):
    """Text of every top-bar link (Default/Material/Modern share nav-link)."""
    return [e.text.strip() for e in driver.find_elements(By.CSS_SELECTOR, "a.nav-link, .nav-link")
            if e.text.strip()]


def pills(driver):
    out = []
    for p in driver.find_elements(By.CSS_SELECTOR, PILL_CSS):
        out.append({
            "label": p.find_element(By.CSS_SELECTOR, ".category-pill-label").text.strip(),
            "count": int(p.find_element(By.CSS_SELECTOR, ".category-pill-count").text.strip() or 0),
            "selected": p.get_attribute("aria-pressed") == "true",
            "element": p,
        })
    return out


def click_pill(driver, label):
    for p in pills(driver):
        if p["label"] == label:
            ui.js_click(driver, p["element"])
            time.sleep(1.5)
            return
    raise AssertionError(f"No category pill {label!r}: {[p['label'] for p in pills(driver)]}")


def cards(driver):
    """Titles of every visible standard-video card, in DOM order."""
    titles = []
    for card in visible(driver.find_elements(By.XPATH, CARD_XPATH)):
        heading = card.find_elements(By.CSS_SELECTOR, ".video-card-text h6, .video-card-text h5, "
                                                      ".video-card-text .title, .video-card-text p")
        titles.append((heading[0].text if heading else card.text.split("\n")[0]).strip())
    return titles


def groups(driver):
    out = []
    for g in driver.find_elements(By.CSS_SELECTOR, GROUP_CSS):
        title = g.find_element(By.CSS_SELECTOR, ".video-category-group-title").text.strip()
        count = g.find_element(By.CSS_SELECTOR, ".video-category-group-count").text.strip()
        desc = g.find_elements(By.CSS_SELECTOR, ".video-category-group-description")
        group_cards = []
        for card in g.find_elements(By.XPATH, ".//div[contains(@class,'video-card-module')]"):
            h = card.find_elements(By.CSS_SELECTOR, ".video-card-text h6, .video-card-text h5")
            group_cards.append((h[0].text if h else card.text.split("\n")[0]).strip())
        out.append({"title": title, "count": int(count or 0),
                    "description": desc[0].text.strip() if desc else "", "cards": group_cards})
    return out


def portal_search(driver, term):
    box = driver.find_element(By.CSS_SELECTOR, SEARCH_CSS)
    box.send_keys(Keys.CONTROL, "a")
    box.send_keys(Keys.BACKSPACE)
    if term:
        box.send_keys(term)
    time.sleep(1.5)


def carousel_slides(driver):
    return driver.find_elements(By.CSS_SELECTOR, ".player-container .video-item")


def players_state(driver):
    """[{paused, currentTime, src}] for every <video> on the page."""
    return driver.execute_script(
        "return [...document.querySelectorAll('video')].map(v => ({paused: v.paused,"
        " t: v.currentTime, src: v.currentSrc || v.src || '', inCarousel: !!v.closest('.player-container'),"
        " inModal: !!v.closest('.modal')}));")


def horizontal_overflow(driver):
    return driver.execute_script(
        "return document.documentElement.scrollWidth - document.documentElement.clientWidth;")
