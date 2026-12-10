"""Video Library end-to-end suite: admin step + attendee page (ConnectStudio 2.0).

Covers every TestRail case about the Video Library in project 2:

  * suite 7 (Admin Panel)  - 'Create Portal > Video Library' incl. Categories,
    UI and Known Defects (wtv.sharestudio2.0 `components/VideoLibrary/`).
  * suite 8 (Portal Panel) - 'Video Library' plus the navigation checks that
    depend on the page switch (wtv.sharestudio-portal `/[portalID]/video-library`).

Each test carries `@pytest.mark.testrail(<ids>, suite=<7|8>)`. Run with
`--testrail-out=vl_results.json`, then upload each suite separately:

    python testrail_upload.py vl_results.json --suite-id 7 --name "Video Library - admin - dev"
    python testrail_upload.py vl_results.json --suite-id 8 --name "Video Library - portal - dev"

Safety contract - this suite NEVER touches pre-existing data:
  * It builds its own portal ("Automated VL Portal <run>") on an existing client
    and does all its work inside it: every video and category it creates lives
    in that portal.
  * `_delete_portal_card` refuses any portal name this run did not create, and
    the last test deletes the run's portal and checks the baseline is intact.
  * Failure states are produced in the browser only (DevTools URL blocking and
    throttling), never by changing anything on the server.

Order matters: tests are numbered and share one admin browser (module-scoped
`driver`) plus one attendee browser, so run the file as a whole.

    venv\\Scripts\\pytest -v 05_video_library_test.py --env=dev --html=report_vl.html --self-contained-html

Optional .env:
    VL_CLIENT   client to build the portal under (default: first client whose name
                does not contain 'Embed'; embedded clients get a reduced wizard).
    PORTAL_ORG  / PORTAL_ORG_PROD  organization, as for 02_portal_test.py.
    PORTAL_LOGO_PATH  header logo under 200 KB (falls back to HEADSHOT_PATH).
"""

import json
import os
import tempfile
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

import org_flow
import ui
import video_library_flow as vl

# ----------------------- RUN STATE ------------------------

RUN_ID = uuid.uuid4().hex[:6]
PORTAL_NAME = f"Automated VL Portal {RUN_ID}"

# Videos the suite builds, and where they end up after the edit tests.
ALPHA = "VL Std Alpha"        # Keynotes, landscape thumbnail, long description
BRAVO = "VL Std Bravo"        # no category; edited to BRAVO_EDITED
BRAVO_EDITED = "VL Std Bravo v2"
HERO_1, HERO_2, HERO_3 = "VL Hero One", "VL Hero Two", "VL Hero Three"
CHARLIE = "VL Std Charlie"    # Workshops -> Panels
DELTA = "VL Std Delta"        # Keynotes -> Archive, then Archive is deleted
ECHO = "VL Std Echo"          # Panels -> category cleared
TEMP = "VL Temp Delete"       # Keynotes; becomes the stale hero record, then deleted

LONG_DESCRIPTION = (
    "Opening keynote of the automated video library run. This description is deliberately "
    "longer than ninety characters so the card has to truncate it."
)

KEYNOTES = ("Keynotes", "Main stage talks")
WORKSHOPS = ("Workshops", "Hands-on sessions")
PANELS = "Panels"
PANELS_DESCRIPTION = "Panel discussions"
ARCHIVE = ("Archive", "Old recordings")

CREATED_PORTALS = set()
PORTAL_BASELINE = []
CONTEXT = {"org": None, "client": None, "portal_list_url": None}
STATE = {
    "portal_id": None,
    "attendee_url": None,      # e.g. https://<portal-host>/en/<portalId>
    "ondemand_api": None,      # base of the video library endpoints
    "branding_api": None,      # GET <this>/<portalId> returns the branding
    "categories": {},          # name -> id
}


# ----------------------- FIXTURES ------------------------

def _chrome(window="1920,1080"):
    options = Options()
    if os.getenv("HEADLESS", "").lower() in ("1", "true", "yes"):
        options.add_argument("--headless=new")
    options.add_argument(f"--window-size={window}")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-extensions")
    options.add_argument("--remote-allow-origins=*")
    options.add_argument("--autoplay-policy=no-user-gesture-required")
    options.add_argument("--mute-audio")
    options.set_capability("goog:loggingPrefs", {"performance": "ALL", "browser": "ALL"})
    driver_path = os.getenv("DRIVER")
    if driver_path and os.path.exists(driver_path):
        drv = webdriver.Chrome(service=Service(driver_path), options=options)
    else:
        drv = webdriver.Chrome(options=options)
    drv.implicitly_wait(2)
    return drv


@pytest.fixture(scope="module")
def driver():
    """The admin browser, shared by the whole ordered suite."""
    drv = _chrome()
    STATE["admin_driver"] = drv
    yield drv
    drv.quit()


@pytest.fixture(scope="module")
def attendee():
    """A separate browser for the attendee portal (its own cookies)."""
    drv = _chrome()
    yield drv
    drv.quit()


@pytest.fixture(scope="module")
def base_url(request, config):
    return (request.config.getoption("--base-url") or config["url_org"]).rstrip("/")


@pytest.fixture(scope="module")
def assets(config):
    folder = os.path.join(tempfile.gettempdir(), f"vl_assets_{RUN_ID}")
    built = vl.build_assets(folder, config)
    yield built
    for path in set(built.values()):
        if path.startswith(folder):
            try:
                os.remove(path)
            except OSError:
                pass


def _need_portal():
    if not STATE["portal_id"]:
        pytest.skip("The run's portal was not created (test_03 failed).")


def _open(driver, base_url, page="videolibrary"):
    _need_portal()
    vl.open_step(driver, base_url, STATE["portal_id"], page)


def _record_endpoints(driver):
    """Read the API bases from what the admin already requested."""
    pid = STATE["portal_id"]
    for req in vl.requests(driver, f"/portal/{pid}?pageNo"):
        STATE["ondemand_api"] = req["url"].split(f"/portal/{pid}")[0]
    for req in vl.requests(driver, f"/branding/{pid}", "GET"):
        if "/api/v1/branding/" in req["url"] and "/org/" not in req["url"]:
            STATE["branding_api"] = req["url"].split(f"/{pid}")[0]


def _branding(driver):
    assert STATE["branding_api"], "Branding endpoint not seen yet."
    res = vl.api(driver, "GET", f"{STATE['branding_api']}/{STATE['portal_id']}")
    assert res["status"] == 200, f"Branding GET failed: {res}"
    return res["body"]


def _api_videos(driver):
    """Every active video of the portal, straight from the API."""
    assert STATE["ondemand_api"], "Video library endpoint not seen yet."
    res = vl.api(driver, "GET", f"{STATE['ondemand_api']}/portal/{STATE['portal_id']}"
                                "?pageNo=0&pageSize=100&status=active")
    assert res["status"] == 200, f"Video list GET failed: {res}"
    return res["body"]["content"]


def _api_video(driver, title):
    for video in _api_videos(driver):
        if video.get("title") == title:
            return video
    raise AssertionError(f"Video {title!r} is not in the API list.")


def _show_all_rows(driver):
    vl.set_page_size(driver, 50)


def _attendee_library(attendee, settle=8):
    _need_portal()
    if not STATE.get("home_open") and STATE.get("admin_driver"):
        _open_home_page(STATE["admin_driver"])
    assert STATE["attendee_url"], "Attendee URL not captured (test_04)."
    vl.portal_open(attendee, f"{STATE['attendee_url']}/video-library", settle)


# ----------------------- SETUP ----------------------------

def test_01_login(driver, base_url, config):
    """Log in to the admin."""
    driver.get(base_url)
    vl.wait(driver).until(EC.presence_of_element_located((By.ID, "email"))).send_keys(config["email_org"])
    driver.find_element(By.ID, "password").send_keys(config["password_org"])
    driver.find_element(By.CLASS_NAME, "login-button").click()
    try:
        title = vl.wait(driver, 60).until(
            EC.presence_of_element_located((By.CLASS_NAME, "header-title"))).text
    except TimeoutException:
        pytest.fail(f"Login failed. {vl.dump(driver, 'login')}")
    assert "Welcome" in title, f"Unexpected header after login: {title!r}"


def test_02_open_client_and_snapshot_portals(driver, config):
    """Organization -> client -> portal list; record the portals that already exist."""
    w = vl.wait(driver)
    time.sleep(6)
    for _ in range(3):
        ui.js_click(driver, w.until(EC.presence_of_element_located(
            (By.XPATH, "//div[normalize-space()='Organization']"))))
        try:
            vl.wait(driver, 15).until(EC.url_contains("/organization"))
            break
        except TimeoutException:
            time.sleep(4)
    try:
        CONTEXT["org"] = org_flow.open_organization(driver, config["portal_org"])
    except (AssertionError, TimeoutException) as exc:
        pytest.fail(f"Could not open the client list: {exc} {vl.dump(driver, 'client_list')}")

    buttons = w.until(lambda d: d.find_elements(By.CSS_SELECTOR, "td.portal-view-button") or False)
    wanted = os.getenv("VL_CLIENT")
    chosen = None
    for button in buttons:
        name_cell = button.find_elements(By.XPATH, "./preceding-sibling::td[2]")
        name = name_cell[0].text.strip() if name_cell else ""
        if (wanted and name == wanted) or (not wanted and "embed" not in name.lower()):
            chosen = (button, name)
            break
    assert chosen, f"No usable client (VL_CLIENT={wanted!r}) on the client list."
    CONTEXT["client"] = chosen[1]
    print(f"   Organization '{CONTEXT['org']}', client '{CONTEXT['client']}'")
    ui.js_click(driver, chosen[0])
    w.until(EC.presence_of_element_located((By.XPATH, "//div[@class='con-title'][normalize-space()='Portals']")))
    time.sleep(3)
    CONTEXT["portal_list_url"] = driver.current_url
    PORTAL_BASELINE.extend(e.text.strip() for e in driver.find_elements(By.CSS_SELECTOR, ".portal-name-text"))
    print(f"   Baseline: {len(PORTAL_BASELINE)} portal(s) on the list, all protected")


def test_03_create_portal(driver, config):
    """Build the run's own portal: branding (client + logo) and the home page name."""
    w = vl.wait(driver)
    logo = os.getenv("PORTAL_LOGO_PATH") or config.get("headshot_path")
    if not logo or not os.path.exists(logo) or os.path.getsize(logo) > 200 * 1024:
        pytest.fail(f"Set PORTAL_LOGO_PATH (or HEADSHOT_PATH) to an image under 200 KB. Got {logo!r}")

    ui.js_click(driver, w.until(EC.presence_of_element_located(
        (By.XPATH, "//div[normalize-space()='Create Portal']"))))
    w.until(EC.url_contains("/new/branding"))
    time.sleep(3)
    try:
        if org_flow.has_branding_org_select(driver):
            org_flow.pick_branding_option(driver, "Organization", config["portal_org"] or CONTEXT["org"])
            time.sleep(3)
        org_flow.pick_branding_option(driver, "Client", CONTEXT["client"])
        org_flow.upload_branding_logos(driver, logo)
    except (AssertionError, TimeoutException) as exc:
        pytest.fail(f"Branding step failed: {exc} {vl.dump(driver, 'branding')}")

    ui.js_click(driver, w.until(EC.element_to_be_clickable(
        (By.CSS_SELECTOR, "button[data-testid='branding-next-button']"))))
    try:
        vl.wait(driver, 120).until(EC.url_matches(r".*/[0-9a-f]{6,}/home"))
    except TimeoutException:
        pytest.fail(f"Branding save did not create a portal. {vl.dump(driver, 'branding_save')}")
    STATE["portal_id"] = driver.current_url.rstrip("/").split("/")[-2]

    name_input = w.until(EC.presence_of_element_located((By.ID, "eventName")))
    name_input.clear()
    name_input.send_keys(PORTAL_NAME)
    time.sleep(1)
    ui.js_click(driver, w.until(EC.element_to_be_clickable(
        (By.XPATH, "//button[@type='submit'][contains(normalize-space(),'Save')]"))))
    time.sleep(8)
    CREATED_PORTALS.add(PORTAL_NAME)
    print(f"   Portal '{PORTAL_NAME}' created (id {STATE['portal_id']})")


def test_04_capture_attendee_url(driver, base_url):
    """Publish lists the attendee URLs; the first one is the default language."""
    _open(driver, base_url, "publish")
    links = vl.wait(driver, 30).until(
        lambda d: [e.text.strip() for e in d.find_elements(By.CSS_SELECTOR, ".publish-portal-url-link")
                   if e.text.strip()] or False)
    STATE["attendee_url"] = links[0].rstrip("/")
    print(f"   Attendee URL: {STATE['attendee_url']}")
    _open_home_page(driver)


def _open_home_page(driver):
    """A new portal shows the attendee 'not open yet' (/portal-status) until its home page has an
    opening and closing date. Set them through the homepage API (multipart PUT, YYYY-MM-DD) so the
    portal tests (70-83) can reach /video-library. Added 11 Dec 2026 after every portal test of the
    full run landed on /portal-status."""
    import datetime
    import re
    if STATE.get("home_open"):
        return
    pid = STATE["portal_id"]
    _record_endpoints(driver)
    org = client = None
    b = _branding(driver) if STATE["branding_api"] else {}
    org, client = b.get("organizationId") or b.get("orgId"), b.get("clientId")
    if not (org and client):
        for req in vl.requests(driver, "/client/"):
            m = re.search(r"/org/([0-9a-f]{24})/client/([0-9a-f]{24})", req["url"])
            if m:
                org, client = m.groups()
                break
    if not (org and client) or not STATE["branding_api"]:
        print(f"   WARNING: org/client ids not found (org={org}, client={client}); home page dates not set")
        return
    url = f"{STATE['branding_api'].split('/branding/')[0]}/homepage/api/v1/org/{org}/client/{client}/portal/{pid}"
    hp = vl.api(driver, "GET", url)
    body = hp["body"] if hp["status"] == 200 and isinstance(hp["body"], dict) else {}
    today = datetime.date.today()
    data = {k: body.get(k) for k in ("organizationId", "clientId", "eventName", "homepageButton",
                                     "homepageButtonLink")}
    data.update(organizationId=data["organizationId"] or org, clientId=data["clientId"] or client,
                date=str(today - datetime.timedelta(days=1)), closingDate=str(today + datetime.timedelta(days=30)),
                homepageActive=bool(body.get("homepageActive")), subTitle=body.get("subTitle") or "",
                eventIntroduction=body.get("eventIntroduction") or "")
    res = vl.api(driver, "PUT", url, form={"data": json.dumps(data)})
    STATE["home_open"] = res["status"] in (200, 201)
    print(f"   Home page dates set: {data['date']} .. {data['closingDate']} (status {res['status']})")


# ----------------------- ADMIN: EMPTY PORTAL --------------

@pytest.mark.testrail(542)
def test_10_sidebar_marks_video_library_active(driver, base_url):
    """C542 - Video Library is the active wizard step in the sidebar."""
    vl.reset_network_log(driver)
    _open(driver, base_url)
    _record_endpoints(driver)
    items = driver.find_elements(By.XPATH, "//li[.//div[normalize-space()='Video Library']]")
    assert items, "No 'Video Library' item in the sidebar."
    marked = [li for li in driver.find_elements(By.XPATH, "//li[span[contains(@class,'triangle')]]")]
    assert len(marked) == 1 and marked[0] == items[0], (
        "The Video Library sidebar item is not the (only) active step: "
        f"active items = {[li.text.strip() for li in marked]}")


@pytest.mark.testrail(541)
def test_11_save_and_next_goes_to_publish(driver, base_url):
    """C541 - 'Save & Next' saves the step and moves on to Publish.

    Also makes sure the page is switched on, which the attendee tests need.
    """
    _open(driver, base_url)
    switch = driver.find_element(By.XPATH, vl.PAGE_SWITCH)
    if not switch.is_selected():
        ui.js_click(driver, switch)
        time.sleep(1)
    vl.dismiss_toast(driver)
    ui.js_click(driver, driver.find_element(By.XPATH, vl.SAVE_NEXT_BTN))
    toast = vl.wait_toast(driver, 8)
    try:
        vl.wait(driver, 30).until(EC.url_contains(f"/{STATE['portal_id']}/publish"))
    except TimeoutException:
        pytest.fail(f"Save & Next stayed on {driver.current_url}")
    _record_endpoints(driver)
    assert _branding(driver).get("ondemandActive") is True, "ondemandActive was not saved as true."
    assert toast, "Save & Next routed to Publish but showed no success toast (C541 expects one)."


@pytest.mark.testrail(547, 558)
def test_12_empty_library(driver, base_url):
    """C547 / C558 - empty state message, no error toast, no category card."""
    vl.dismiss_toast(driver)
    _open(driver, base_url)
    assert not vl.rows(driver), "Rows rendered for a portal with no videos."
    assert vl.empty_message(driver) == "No video found", f"Empty state reads {vl.empty_message(driver)!r}"
    assert not vl.toast_text(driver), f"Unexpected toast on an empty library: {vl.toast_text(driver)!r}"
    assert vl.count_pill(driver) is None and not driver.find_elements(By.CSS_SELECTOR, ".video-category-card"), (
        "The category card is shown although the portal has no categories.")
    assert vl.total_count(driver) == 0


@pytest.mark.testrail(1249, suite=8)
def test_13_portal_empty_library_shows_empty_state(attendee):
    """C1249 - an active Video Library with no videos shows an empty state, not a blank page."""
    _attendee_library(attendee)
    text = attendee.find_element(By.TAG_NAME, "body").text
    empty = attendee.find_elements(By.CSS_SELECTOR, vl.EMPTY_CSS)
    assert empty or "no videos" in text.lower(), (
        "The attendee Video Library with no videos renders no empty-state message "
        f"(module rendered: {bool(attendee.find_elements(By.CSS_SELECTOR, '.video-library-module'))}).")


@pytest.mark.testrail(557, 765)
def test_14_empty_category_selector(driver, base_url):
    """C557 / C765 - the Category selector explains there are no categories yet."""
    _open(driver, base_url)
    m = vl.open_add_video(driver)
    dropdown = vl.open_select(driver, vl.category_select(m))
    text = dropdown.text.strip()
    vl.close_dropdown(driver)
    vl.close_modal(driver, "Add Video")
    assert "No categories found. Create a category first!" in text, f"Empty selector shows {text!r}"


@pytest.mark.testrail(526, 567)
def test_15_add_video_required_fields(driver, base_url):
    """C526 / C567 - empty Title, Description and Video type each show 'Required'.

    C567 recorded a ReferenceError from validate(); the console must stay clean.
    """
    _open(driver, base_url)
    vl.console_errors(driver)  # drain
    m = vl.open_add_video(driver)
    vl.reset_network_log(driver)
    vl.submit(driver, m)
    time.sleep(2)
    errors = vl.field_errors(m)
    console = [e for e in vl.console_errors(driver) if "ReferenceError" in e]
    posted = vl.requests(driver, f"/{STATE['portal_id']}", "POST")
    vl.close_modal(driver, "Add Video")
    assert errors == {"title": "Required", "description": "Required", "videoType": "Required"}, (
        f"Field errors after an empty submit: {errors}")
    assert not console, f"Validation raised in the console: {console}"
    assert not posted, f"An empty form sent a request: {[r['url'] for r in posted]}"


@pytest.mark.testrail(543)
def test_16_dropzone_format_guidance(driver, base_url):
    """C543 - the dropzone lists 'Formats: mp4, mkv' and has a Browse button."""
    _open(driver, base_url)
    m = vl.open_add_video(driver)
    text = vl.dropzone_text(m)
    browse = m.find_elements(By.XPATH, ".//button[normalize-space()='Browse']")
    vl.close_modal(driver, "Add Video")
    assert "Formats: mp4, mkv" in text, f"Dropzone text: {text!r}"
    assert browse, "No 'Browse' button in the video dropzone."


@pytest.mark.testrail(528)
def test_17_unsupported_format_rejected(driver, base_url, assets):
    """C528 - .mov and .avi are refused with the supported-format warning."""
    _open(driver, base_url)
    m = vl.open_add_video(driver)
    results = {}
    for key in ("mov", "avi"):
        vl.dismiss_toast(driver)
        vl.attach_video(driver, m, assets[key])
        results[key] = (vl.wait_toast(driver, 8), vl.attached_video(m))
    vl.close_modal(driver, "Add Video")
    for key, (toast, attached) in results.items():
        assert toast == "Your video format is not supported. Supported video formats are: mp4, mkv", (
            f".{key}: toast was {toast!r}")
        assert attached is None, f".{key} was attached anyway: {attached}"


@pytest.mark.testrail(529)
def test_18_oversize_video_rejected(driver, base_url, assets):
    """C529 - a video over the limit is refused with a size warning."""
    _open(driver, base_url)
    m = vl.open_add_video(driver)
    vl.dismiss_toast(driver)
    vl.attach_video(driver, m, assets["oversize_mp4"])
    toast = vl.wait_toast(driver, 10)
    attached = vl.attached_video(m)
    vl.close_modal(driver, "Add Video")
    STATE["oversize_toast"] = toast
    assert toast.startswith("Max upload file size is"), f"Toast for a 601 MB file: {toast!r}"
    assert attached is None, f"The oversize file was attached: {attached}"


@pytest.mark.testrail(569)
def test_19_size_limit_message_states_enforced_limit(driver):
    """C569 (known defect) - the toast must state the enforced 600 MB limit."""
    toast = STATE.get("oversize_toast")
    if not toast:
        pytest.skip("No size-limit toast was captured (test_18 failed).")
    assert "600 MB" in toast, f"The size-limit toast does not state the enforced 600 MB: {toast!r}"


@pytest.mark.testrail(527)
def test_20_mp4_and_mkv_accepted(driver, base_url, assets):
    """C527 - both supported containers are accepted and queued."""
    _open(driver, base_url)
    attached = {}
    for key in ("mp4", "mkv"):
        m = vl.open_add_video(driver)
        vl.dismiss_toast(driver)
        vl.attach_video(driver, m, assets[key])
        attached[key] = (vl.attached_video(m), vl.toast_text(driver))
        vl.close_modal(driver, "Add Video")
    for key, (preview, toast) in attached.items():
        assert preview and preview[0].endswith(f".{key}"), f".{key} not queued: preview={preview}, toast={toast!r}"


@pytest.mark.testrail(532)
def test_21_single_video_per_entry(driver, base_url, assets):
    """C532 - one video per entry; a new file replaces the previous one."""
    _open(driver, base_url)
    m = vl.open_add_video(driver)
    vl.attach_video(driver, m, assets["mp4"])
    first = vl.attached_video(m)
    zones_while_attached = m.find_elements(
        By.XPATH, ".//div[contains(@class,'resource-drop-zone')]"
                  "[not(ancestor::div[contains(@class,'video-library-thumbnail-upload')])]")
    vl.clear_attached_video(driver, m)
    vl.attach_video(driver, m, assets["mkv"])
    second = vl.attached_video(m)
    previews = m.find_elements(By.CSS_SELECTOR, ".uploaded-files")
    vl.close_modal(driver, "Add Video")
    assert first and first[0].endswith(".mp4"), f"First file not attached: {first}"
    assert not zones_while_attached, "The dropzone still accepts a second file while one is attached."
    assert second and second[0].endswith(".mkv"), f"Replacement not attached: {second}"
    assert len(previews) == 1, f"{len(previews)} files held by one entry."


@pytest.mark.testrail(1243)
def test_22_thumbnail_over_1mb_rejected(driver, base_url, assets):
    """C1243 - a thumbnail over 1 MB is refused before the crop modal."""
    _open(driver, base_url)
    m = vl.open_add_video(driver)
    vl.dismiss_toast(driver)
    vl.attach_thumbnail(driver, m, assets["big_thumb"], crop=False)
    toast = vl.wait_toast(driver, 8)
    crop_open = bool(vl.visible(driver.find_elements(By.CSS_SELECTOR, ".crop-image-modal")))
    preview = m.find_elements(By.CSS_SELECTOR, ".video-library-thumbnail-upload img[src^='blob:']")
    vl.close_modal(driver, "Add Video")
    assert toast == "The file you have upload exceeds the maximum size limit", f"Toast: {toast!r}"
    assert not crop_open, "The crop modal opened for an oversize thumbnail."
    assert not preview, "The oversize thumbnail was attached."


@pytest.mark.testrail(545)
def test_23_thumbnail_preview_layout(driver, base_url, assets):
    """C545 - the thumbnail preview truncates the file name and has a clear control."""
    _open(driver, base_url)
    m = vl.open_add_video(driver)
    vl.attach_thumbnail(driver, m, assets["thumb_landscape"])
    area = m.find_element(By.CSS_SELECTOR, ".video-library-thumbnail-upload")
    clear = area.find_elements(By.CSS_SELECTOR, ".upload-file-clear-icon")
    overflow = driver.execute_script(
        "const a = arguments[0]; return [...a.querySelectorAll('*')].some("
        "e => e.getBoundingClientRect().right > a.getBoundingClientRect().right + 1);", area)
    vl.close_modal(driver, "Add Video")
    assert clear, "No clear (x) control on the thumbnail preview."
    assert not overflow, "The thumbnail preview overflows its container."


@pytest.mark.testrail(1242)
def test_24_closing_add_video_discards_entry(driver, base_url, assets):
    """C1242 - closing the modal with X creates nothing and resets the form."""
    _open(driver, base_url)
    before = vl.total_count(driver)
    m = vl.open_add_video(driver)
    vl.fill(m.find_element(By.ID, "title"), "VL Discarded")
    vl.fill(m.find_element(By.ID, "description"), "Should never be saved")
    vl.choose_type(driver, m, "standard")
    vl.attach_video(driver, m, assets["mp4"])
    vl.close_modal(driver, "Add Video")
    time.sleep(2)
    m = vl.open_add_video(driver)
    values = (m.find_element(By.ID, "title").get_attribute("value"),
              m.find_element(By.ID, "description").get_attribute("value"),
              vl.checked_type(m), vl.attached_video(m))
    vl.close_modal(driver, "Add Video")
    assert vl.total_count(driver) == before and not vl.row_for(driver, "VL Discarded"), "A video was created."
    assert values == ("", "", "", None), f"The reopened form kept the discarded input: {values}"


# ----------------------- ADMIN: CATEGORIES -----------------

@pytest.mark.testrail(548)
def test_30_category_required_fields(driver, base_url):
    """C548 - empty Title and Description are both 'Required'."""
    _open(driver, base_url)
    vl.reset_network_log(driver)
    m = vl.open_add_category(driver)
    vl.submit(driver, m)
    time.sleep(1.5)
    errors = [e.text.strip() for e in m.find_elements(By.CSS_SELECTOR, ".text-red")]
    vl.close_modal(driver, "Add Category")
    assert errors == ["Required", "Required"], f"Errors: {errors}"
    assert not vl.requests(driver, "videoCategory", "POST"), "An empty category form was submitted."


@pytest.mark.testrail(549)
def test_31_category_whitespace_rejected(driver, base_url):
    """C549 - spaces only are not a value."""
    _open(driver, base_url)
    vl.reset_network_log(driver)
    m = vl.add_category(driver, "   ", "   ", expect_close=False)
    time.sleep(1.5)
    errors = [e.text.strip() for e in m.find_elements(By.CSS_SELECTOR, ".text-red")]
    vl.close_modal(driver, "Add Category")
    assert errors == ["Required", "Required"], f"Errors: {errors}"
    assert not vl.requests(driver, "videoCategory", "POST"), "A whitespace-only category was submitted."


@pytest.mark.testrail(552, 754, 751, 559)
def test_32_create_first_category(driver, base_url):
    """C552 / C754 / C751 / C559 - create 'Keynotes' and see it listed as '1 category'."""
    _open(driver, base_url)
    vl.reset_network_log(driver)
    vl.dismiss_toast(driver)
    vl.add_category(driver, *KEYNOTES)
    toast = vl.wait_toast(driver, 10)
    time.sleep(2)
    pid = STATE["portal_id"]
    posts = vl.requests(driver, f"videoCategory/{pid}", "POST")
    lists = vl.requests(driver, f"videoCategory/portal/{pid}", "GET")
    created = vl.chip(driver, KEYNOTES[0])
    if created:
        for c in (vl.response_json(driver, r["id"]) for r in lists):
            items = c if isinstance(c, list) else (c or {}).get("content", [])
            for item in items or []:
                STATE["categories"][item["name"]] = item["id"]
    assert toast == "Category added successfully!!", f"Toast: {toast!r}"
    assert posts, "No POST videoCategory/<portalId> was sent."
    assert '"name":"Keynotes"' in (posts[-1]["body"] or "").replace(" ", "") and "Main stage talks" in posts[-1]["body"], (
        f"POST body: {posts[-1]['body']}")
    assert lists, "The category list was not refetched after the create."
    assert created, f"'Keynotes' chip missing: {[c['name'] for c in vl.chips(driver)]}"
    assert vl.count_pill(driver) == "1 category", f"Count pill: {vl.count_pill(driver)!r}"
    assert not vl.modal_open(driver, "Add Category"), "The modal stayed open."


@pytest.mark.testrail(755, 559)
def test_33_save_disabled_while_creating(driver, base_url):
    """C755 / C559 - Save is disabled with a spinner in flight; pill pluralises."""
    _open(driver, base_url)
    m = vl.open_add_category(driver)
    vl.fill(m.find_element(By.ID, "category-title"), WORKSHOPS[0])
    vl.fill(m.find_element(By.ID, "category-description"), WORKSHOPS[1])
    vl.throttle(driver, latency_ms=4000)
    try:
        vl.submit(driver, m)
        time.sleep(1)
        button = m.find_element(By.CSS_SELECTOR, "button[type='submit']")
        disabled = button.get_attribute("disabled") is not None
        spinner = bool(button.find_elements(By.CSS_SELECTOR, ".spinner-border"))
    finally:
        vl.unthrottle(driver)
    vl.wait_modal_closed(driver, "Add Category", 60)
    time.sleep(2)
    assert disabled and spinner, f"While creating: disabled={disabled}, spinner={spinner}"
    assert vl.count_pill(driver) == "2 categories", f"Count pill: {vl.count_pill(driver)!r}"


@pytest.mark.testrail(551)
def test_34_category_title_trimmed(driver, base_url):
    """C551 - surrounding spaces are trimmed before saving."""
    _open(driver, base_url)
    vl.reset_network_log(driver)
    vl.add_category(driver, f"  {PANELS}  ", PANELS_DESCRIPTION)
    time.sleep(2)
    posts = vl.requests(driver, f"videoCategory/{STATE['portal_id']}", "POST")
    names = [c["name"] for c in vl.chips(driver)]
    assert posts and '"name":"Panels"' in posts[-1]["body"].replace(" ", ""), f"POST body: {posts and posts[-1]['body']}"
    assert PANELS in names, f"Chips: {names}"


@pytest.mark.testrail(550, 757)
def test_35_duplicate_category_rejected(driver, base_url):
    """C550 / C757 - 'keynotes' (any case) is refused without a request."""
    _open(driver, base_url)
    for attempt in ("keynotes", "  KEYNOTES "):
        vl.reset_network_log(driver)
        vl.dismiss_toast(driver)
        m = vl.add_category(driver, attempt, "Duplicate", expect_close=False)
        toast = vl.wait_toast(driver, 8)
        still_open = vl.modal_open(driver, "Add Category")
        posts = vl.requests(driver, f"videoCategory/{STATE['portal_id']}", "POST")
        if still_open:
            vl.close_modal(driver, "Add Category")
        assert toast == "A category with this title already exists", f"{attempt!r}: toast {toast!r}"
        assert not posts, f"{attempt!r}: a create request was sent anyway"
        assert still_open, f"{attempt!r}: the modal closed"
    names = [c["name"] for c in vl.chips(driver)]
    assert names.count(KEYNOTES[0]) == 1 and len(names) == 3, f"Chips after duplicates: {names}"


@pytest.mark.testrail(756)
def test_36_category_create_failure(driver, base_url):
    """C756 - a failing create shows an error, keeps the modal and its values."""
    _open(driver, base_url)
    vl.dismiss_toast(driver)
    vl.block_urls(driver, [f"*videoCategory/{STATE['portal_id']}"])
    try:
        m = vl.add_category(driver, "Blocked Category", "Never saved", expect_close=False)
        toast = vl.wait_toast(driver, 10)
        time.sleep(1)
        still_open = vl.modal_open(driver, "Add Category")
        kept = (m.find_element(By.ID, "category-title").get_attribute("value"),
                m.find_element(By.ID, "category-description").get_attribute("value"))
    finally:
        vl.block_urls(driver, [])
    if vl.modal_open(driver, "Add Category"):
        vl.close_modal(driver, "Add Category")
    assert toast and "success" not in toast.lower(), f"No error toast for a failed create: {toast!r}"
    assert still_open, "The modal closed after a failed create."
    assert kept == ("Blocked Category", "Never saved"), f"Entered values lost: {kept}"
    assert not vl.chip(driver, "Blocked Category"), "A failed category was added to the list."


@pytest.mark.testrail(771, 773, 560, 772, 561)
def test_37_category_chip_content_and_tooltips(driver, base_url):
    """C771 / C773 / C560 / C772 / C561 - name, badge, description title, delete tooltip."""
    _open(driver, base_url)
    found = vl.chips(driver)
    by_name = {c["name"]: c for c in found}
    assert set(by_name) == {KEYNOTES[0], WORKSHOPS[0], PANELS}, f"Chips: {list(by_name)}"
    for c in found:
        assert c["name"] and c["name"] != "undefined", f"Blank/undefined chip: {c}"
        assert c["count"].isdigit(), f"Chip {c['name']} has no count badge: {c['count']!r}"
        assert c["element"].find_elements(By.CSS_SELECTOR, ".video-category-chip-delete"), f"No delete on {c['name']}"
    assert by_name[KEYNOTES[0]]["title_attr"] == KEYNOTES[1], f"Keynotes title attr: {by_name[KEYNOTES[0]]['title_attr']!r}"
    tip = vl.hover_tooltip(driver, by_name[KEYNOTES[0]]["element"].find_element(
        By.CSS_SELECTOR, ".video-category-chip-delete"))
    assert tip == "Delete Keynotes", f"Delete tooltip: {tip!r}"


@pytest.mark.testrail(562)
def test_38_category_chips_wrap(driver, base_url):
    """C562 - chips wrap inside the card instead of overflowing."""
    _open(driver, base_url)
    try:
        driver.set_window_size(820, 1000)
        time.sleep(2)
        card = driver.find_element(By.CSS_SELECTOR, ".video-category-chip-list")
        geometry = driver.execute_script(
            "const l = arguments[0]; const tops = [...l.children].map(c => Math.round(c.getBoundingClientRect().top));"
            "return {rows: new Set(tops).size, overflow: l.scrollWidth - l.clientWidth,"
            " wrap: getComputedStyle(l).flexWrap};", card)
    finally:
        driver.set_window_size(1920, 1080)
        time.sleep(1)
    assert geometry["overflow"] <= 1, f"Chip list overflows horizontally: {geometry}"
    assert geometry["rows"] > 1 or geometry["wrap"] == "wrap", f"Chips do not wrap: {geometry}"


@pytest.mark.testrail(752)
def test_39_categories_survive_reload(driver, base_url):
    """C752 - categories come back from the server after a reload."""
    _open(driver, base_url)
    driver.refresh()
    vl.wait(driver, 60).until(EC.presence_of_element_located((By.CSS_SELECTOR, ".video-category-chip")))
    names = {c["name"] for c in vl.chips(driver)}
    assert {KEYNOTES[0], WORKSHOPS[0], PANELS} <= names, f"After reload: {names}"


@pytest.mark.testrail(753)
def test_40_category_load_failure(driver, base_url):
    """C753 - a failing category list shows an error and an empty chip list."""
    vl.dismiss_toast(driver)
    vl.block_urls(driver, [f"*videoCategory/portal/{STATE['portal_id']}"])
    try:
        _open(driver, base_url)
        toast = vl.wait_toast(driver, 10)
        chip_names = [c["name"] for c in vl.chips(driver)]
        page_ok = bool(driver.find_elements(By.XPATH, vl.ADD_VIDEO_BTN))
    finally:
        vl.block_urls(driver, [])
    assert toast and "success" not in toast.lower(), f"No error toast when categories fail: {toast!r}"
    assert not chip_names, f"Chips rendered although the load failed: {chip_names}"
    assert page_ok, "The page broke when the category load failed."


# ----------------------- ADMIN: VIDEOS ---------------------

def _refresh_category_ids(driver):
    """name -> id, read from the category list the page itself fetched."""
    vl.reset_network_log(driver)
    driver.refresh()
    vl.wait(driver, 60).until(EC.presence_of_element_located((By.XPATH, vl.CONTAINER)))
    vl.wait_table_loaded(driver)
    for req in vl.requests(driver, f"videoCategory/portal/{STATE['portal_id']}", "GET"):
        body = vl.response_json(driver, req["id"])
        items = body if isinstance(body, list) else (body or {}).get("content", [])
        for item in items or []:
            STATE["categories"][item["name"]] = item["id"]
    _record_endpoints(driver)


@pytest.mark.testrail(530, 531, 533, 764)
def test_50_add_categorised_video_with_thumbnail(driver, base_url, assets):
    """C530 / C531 / C533 / C764 - upload with progress, thumbnail, category.

    The upload is throttled so the progress bar and the disabled form can be
    observed; the saved record is read back from the API for the categoryId.
    """
    _open(driver, base_url)
    _refresh_category_ids(driver)
    m = vl.open_add_video(driver)
    vl.fill(m.find_element(By.ID, "title"), ALPHA)
    vl.fill(m.find_element(By.ID, "description"), LONG_DESCRIPTION)
    dropdown = vl.open_select(driver, vl.category_select(m))
    offered = vl.dropdown_options(dropdown)
    vl.pick_option(driver, dropdown, KEYNOTES[0])
    vl.attach_thumbnail(driver, m, assets["thumb_landscape"])
    thumb_preview = m.find_element(By.CSS_SELECTOR, ".video-library-thumbnail-upload").text
    vl.choose_type(driver, m, "standard")
    vl.attach_video(driver, m, assets["progress_mp4"])

    samples, disabled_seen = [], False
    vl.throttle(driver, upload_kbps=1500)
    try:
        vl.submit(driver, m)
        deadline = time.time() + 150
        while time.time() < deadline and vl.modal_open(driver, "Add Video"):
            bars = driver.find_elements(By.CSS_SELECTOR, ".video-library-modal .progress-bar")
            if bars:
                samples.append(int(float(bars[0].get_attribute("aria-valuenow") or 0)))
            buttons = driver.find_elements(By.CSS_SELECTOR, ".video-library-modal button[type='submit']")
            if buttons and buttons[0].get_attribute("disabled") is not None:
                disabled_seen = True
            time.sleep(0.5)
    finally:
        vl.unthrottle(driver)
    vl.wait_modal_closed(driver, "Add Video", 120)
    vl.wait_table_loaded(driver)

    row = next((r for r in vl.table(driver) if r["title"] == ALPHA), None)
    record = _api_video(driver, ALPHA)
    assert set(offered) == {KEYNOTES[0], WORKSHOPS[0], PANELS}, f"C764 selector offered {offered}"
    assert "jpg" in thumb_preview.lower() or "jpeg" in thumb_preview.lower(), (
        f"C531 thumbnail preview not shown before save: {thumb_preview!r}")
    assert samples and any(0 < s < 100 for s in samples) and samples == sorted(samples), (
        f"C530 progress did not advance from 0: samples={samples}")
    assert disabled_seen, "C530 the Save button was not disabled during the upload."
    assert row and row["category"] == KEYNOTES[0], f"C533 row: {row}"
    assert record.get("categoryId") == STATE["categories"].get(KEYNOTES[0]), (
        f"C764 saved categoryId {record.get('categoryId')!r}, expected {STATE['categories'].get(KEYNOTES[0])!r}")
    assert record.get("thumbnailPath"), "C531 no thumbnail stored for the video."
    poster = vl.row_for(driver, ALPHA).find_element(By.TAG_NAME, "video").get_attribute("poster")
    assert poster, "C531 the table row shows no thumbnail."


@pytest.mark.testrail(766, 1241)
def test_51_add_video_without_category(driver, base_url, assets):
    """C766 / C1241 - no category sends an empty categoryId; Total goes up by one."""
    _open(driver, base_url)
    before = vl.total_count(driver)
    vl.add_video(driver, assets, BRAVO, "Uncategorised standard video", "standard")
    record = _api_video(driver, BRAVO)
    row = next((r for r in vl.table(driver) if r["title"] == BRAVO), None)
    assert record.get("categoryId") in ("", None), f"categoryId sent as {record.get('categoryId')!r}"
    assert row and row["category"] == "", f"Category cell: {row}"
    assert vl.total_count(driver) == before + 1, f"Total {vl.total_count(driver)}, expected {before + 1}"


@pytest.mark.testrail(534, 767, 1244)
def test_52_hero_and_category_are_exclusive(driver, base_url, assets):
    """C534 / C767 / C1244 - picking a category withdraws Hero; a hero saves as 'hero'."""
    _open(driver, base_url)
    m = vl.open_add_video(driver)
    vl.fill(m.find_element(By.ID, "title"), HERO_1)
    vl.fill(m.find_element(By.ID, "description"), "First hero video")
    vl.choose_type(driver, m, "hero")
    vl.choose_category(driver, m, KEYNOTES[0])
    after_category = (sorted(vl.video_type_radios(m)), vl.checked_type(m))
    vl.submit(driver, m)
    time.sleep(1.5)
    type_error = vl.field_errors(m)["videoType"]
    vl.clear_category(driver, m)
    hero_back = "hero" in vl.video_type_radios(m)
    vl.choose_type(driver, m, "hero")
    vl.attach_thumbnail(driver, m, assets["thumb_portrait"])
    vl.attach_video(driver, m, assets["mp4"])
    vl.submit(driver, m)
    vl.wait_modal_closed(driver, "Add Video", 180)
    vl.wait_table_loaded(driver)
    row = next((r for r in vl.table(driver) if r["title"] == HERO_1), None)
    assert after_category == (["standard"], ""), f"After picking a category: radios/checked = {after_category}"
    assert type_error == "Required", f"Saving with the hero cleared gave videoType error {type_error!r}"
    assert hero_back, "Clearing the category did not bring the Hero option back."
    assert row and row["type"] == "hero" and row["category"] == "", f"Hero row: {row}"


def test_53_add_remaining_videos(driver, base_url, assets):
    """Setup - the rest of the library the later cases need (9 videos in total)."""
    _open(driver, base_url)
    plan = [
        (HERO_2, "Second hero video", "hero", None, "thumb_landscape"),
        (HERO_3, "Third hero video", "hero", None, "thumb_portrait"),
        (CHARLIE, "Workshop recording", "standard", WORKSHOPS[0], None),
        (DELTA, "Second keynote", "standard", KEYNOTES[0], None),
        (ECHO, "Panel recording", "standard", PANELS, None),
        (TEMP, "Throwaway video for the delete cases", "standard", KEYNOTES[0], None),
    ]
    for title, description, kind, category, thumb in plan:
        vl.add_video(driver, assets, title, description, kind, category, thumb)
    _show_all_rows(driver)
    titles = {r["title"] for r in vl.table(driver)}
    missing = [p[0] for p in plan if p[0] not in titles]
    assert not missing, f"Videos not created: {missing}"
    assert vl.total_count(driver) == 9, f"Total is {vl.total_count(driver)}, expected 9"


@pytest.mark.testrail(544, 762, 774, 546)
def test_54_table_columns_and_thumbnails(driver, base_url):
    """C544 / C762 / C774 / C546 - column order, Category cells, alignment, thumbnail size."""
    _open(driver, base_url)
    _show_all_rows(driver)
    header = [c.text.strip() for c in driver.find_elements(
        By.CSS_SELECTOR, ".search-and-table > .custom-table-header > div")]
    assert header == ["Thumbnail", "File Name", "Category", "Created Date", "Type", "Action"], f"Header: {header}"
    rows = {r["title"]: r for r in vl.table(driver)}
    assert rows[ALPHA]["category"] == KEYNOTES[0] and rows[BRAVO]["category"] == "", (
        f"Category cells: {ALPHA}={rows[ALPHA]['category']!r}, {BRAVO}={rows[BRAVO]['category']!r}")

    geometry = driver.execute_script(
        "const head = document.querySelector('.search-and-table > .custom-table-header').children;"
        "const rows = [...document.querySelectorAll(arguments[0])];"
        "const box = e => {const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.width)];};"
        "return {head: box(head[2]), cells: rows.map(r => box(r.children[2])),"
        " title: Math.round(head[1].getBoundingClientRect().width), date: Math.round(head[3].getBoundingClientRect().width),"
        " videos: rows.map(r => {const v = r.querySelector('video').getBoundingClientRect();"
        "   return [Math.round(v.width), Math.round(v.height)];}),"
        " heights: rows.map(r => Math.round(r.getBoundingClientRect().height))};", vl.ROWS_CSS)
    misaligned = [c for c in geometry["cells"] if abs(c[0] - geometry["head"][0]) > 2 or abs(c[1] - geometry["head"][1]) > 2]
    assert not misaligned, f"Category cells not aligned with the header {geometry['head']}: {misaligned}"
    assert geometry["head"][1] >= 1.8 * geometry["date"], (
        f"Category column is not double width: category={geometry['head'][1]}, created={geometry['date']}")
    sizes = set(map(tuple, geometry["videos"]))
    assert sizes == {(98, 55)}, f"Thumbnails render at different sizes: {sizes}"
    assert max(geometry["heights"]) - min(geometry["heights"]) <= 2, f"Row heights jump: {geometry['heights']}"


@pytest.mark.testrail(538)
def test_55_pagination(driver, base_url):
    """C538 - 5 rows per page by default; a bigger page size refetches."""
    _open(driver, base_url)
    first_page = len(vl.rows(driver))
    pages_default = vl.page_numbers(driver)
    vl.go_to_page(driver, "2")
    second_page = len(vl.rows(driver))
    vl.reset_network_log(driver)
    vl.set_page_size(driver, 10)
    refetch = vl.requests(driver, "pageSize=10")
    assert first_page == 5 and second_page == 4, f"Rows per page: {first_page}, {second_page}"
    assert pages_default == ["1", "2"], f"Pages at size 5: {pages_default}"
    assert refetch, "Changing the page size did not refetch the list."
    assert len(vl.rows(driver)) == 9 and vl.page_numbers(driver) == ["1"], (
        f"At size 10: {len(vl.rows(driver))} rows, pages {vl.page_numbers(driver)}")


@pytest.mark.testrail(556, 568)
def test_56_category_badge_counts_all_pages(driver, base_url):
    """C556 / C568 (known defect) - the badge counts videos on every page."""
    _open(driver, base_url)
    truth = sum(1 for v in _api_videos(driver) if v.get("categoryId") == STATE["categories"].get(KEYNOTES[0]))
    on_page_1 = sum(1 for r in vl.table(driver) if r["category"] == KEYNOTES[0])
    badge = int(vl.chip(driver, KEYNOTES[0])["count"])
    if on_page_1 == truth:
        pytest.skip(f"All {truth} Keynotes videos are on page 1, so the paging case cannot be shown.")
    assert badge == truth, (
        f"Keynotes badge shows {badge} but {truth} videos are in the category "
        f"({on_page_1} of them on the loaded page).")


@pytest.mark.testrail(1239)
def test_57_admin_search_by_title(driver, base_url):
    """C1239 - search narrows rows case-insensitively; no match shows 'No video found'."""
    _open(driver, base_url)
    _show_all_rows(driver)
    vl.search(driver, "alpha")
    matched = [r["title"] for r in vl.table(driver)]
    vl.search(driver, "zz-no-such-video")
    empty = vl.empty_message(driver)
    vl.search(driver, "")
    restored = len(vl.rows(driver))
    assert matched == [ALPHA], f"'alpha' matched {matched}"
    assert empty == "No video found", f"No-match state: {empty!r}"
    assert restored == 9, f"Clearing the search shows {restored} rows"


@pytest.mark.testrail(536)
def test_58_edit_video(driver, base_url):
    """C536 - Edit is pre-populated, saves title + description, confirms with a toast."""
    _open(driver, base_url)
    _show_all_rows(driver)
    m = vl.open_edit(driver, BRAVO)
    prefilled = (m.find_element(By.ID, "title").get_attribute("value"),
                 m.find_element(By.ID, "description").get_attribute("value"), vl.checked_type(m))
    vl.fill(m.find_element(By.ID, "title"), BRAVO_EDITED)
    vl.fill(m.find_element(By.ID, "description"), "Edited description")
    vl.dismiss_toast(driver)
    vl.submit(driver, m)
    toast = vl.wait_toast(driver, 8)
    vl.wait_modal_closed(driver, "Edit Video", 60)
    vl.wait_table_loaded(driver)
    record = _api_video(driver, BRAVO_EDITED)
    assert prefilled == (BRAVO, "Uncategorised standard video", "standard"), f"Edit opened with {prefilled}"
    assert record.get("description") == "Edited description", f"Saved description {record.get('description')!r}"
    assert vl.row_for(driver, BRAVO_EDITED) is not None, "The table does not show the new title."
    assert toast, "The edit saved but no success toast was shown (C536 expects one)."


@pytest.mark.testrail(535, 769, 770)
def test_59_change_and_clear_category(driver, base_url):
    """C535 / C769 / C770 - move Charlie to Panels, clear Echo's category."""
    _open(driver, base_url)
    _show_all_rows(driver)
    m = vl.open_edit(driver, CHARLIE)
    prefilled = vl.selected_category(m)
    vl.choose_category(driver, m, PANELS)
    vl.submit(driver, m)
    vl.wait_modal_closed(driver, "Edit Video", 60)
    vl.wait_table_loaded(driver)
    _show_all_rows(driver)

    m = vl.open_edit(driver, ECHO)
    vl.clear_category(driver, m)
    hero_offered = "hero" in vl.video_type_radios(m)
    vl.submit(driver, m)
    vl.wait_modal_closed(driver, "Edit Video", 60)
    vl.wait_table_loaded(driver)
    _show_all_rows(driver)

    rows = {r["title"]: r for r in vl.table(driver)}
    charlie, echo = _api_video(driver, CHARLIE), _api_video(driver, ECHO)
    assert prefilled == WORKSHOPS[0], f"Edit opened with category {prefilled!r}, expected Workshops"
    assert charlie.get("categoryId") == STATE["categories"][PANELS] and rows[CHARLIE]["category"] == PANELS, (
        f"Charlie: categoryId={charlie.get('categoryId')!r}, cell={rows[CHARLIE]['category']!r}")
    assert echo.get("categoryId") in ("", None) and rows[ECHO]["category"] == "", (
        f"Echo: categoryId={echo.get('categoryId')!r}, cell={rows[ECHO]['category']!r}")
    assert hero_offered, "Clearing the category did not re-enable the Hero option."


@pytest.mark.testrail(768)
def test_60_stale_hero_dropped_on_edit(driver, base_url):
    """C768 - a record with both a category and 'hero' opens as category + no type.

    The admin UI cannot produce such a record, so it is written through the API
    on the run's throwaway video.
    """
    _open(driver, base_url)
    record = _api_video(driver, TEMP)
    data = {k: record.get(k) for k in ("organizationId", "clientId", "videoFilePath", "title",
                                         "description", "categoryId", "displayStatus", "status")}
    data["videoType"] = "hero"
    res = vl.api(driver, "PUT", f"{STATE['ondemand_api']}/{record['id']}",
                 form={"type": "onDemand", "data": json.dumps(data)})
    assert res["status"] in (200, 201), f"Could not prepare the stale record: {res}"
    _open(driver, base_url)
    _show_all_rows(driver)
    m = vl.open_edit(driver, TEMP)
    state = (vl.selected_category(m), vl.checked_type(m), sorted(vl.video_type_radios(m)))
    vl.close_modal(driver, "Edit Video")
    assert state == (KEYNOTES[0], "", ["standard"]), f"Edit opened with (category, type, options) = {state}"


@pytest.mark.testrail(1240, 537, 1241)
def test_61_cancel_then_delete_video(driver, base_url):
    """C1240 / C537 / C1241 - cancel keeps the row; confirm deletes it and Total drops."""
    _open(driver, base_url)
    _show_all_rows(driver)
    before = vl.total_count(driver)

    vl.reset_network_log(driver)
    dialog = vl.click_delete(driver, TEMP)
    body = dialog.text
    vl.cancel(driver, dialog, "Delete Video")
    cancelled = (vl.requests(driver, "", "DELETE"), vl.row_for(driver, TEMP) is not None, vl.total_count(driver))

    dialog = vl.click_delete(driver, TEMP)
    vl.dismiss_toast(driver)
    vl.confirm(driver, dialog)
    toast = vl.wait_toast(driver, 15)
    vl.wait_table_loaded(driver)
    time.sleep(2)
    _show_all_rows(driver)
    assert "Are you sure you want to delete this Video?" in body, f"Confirmation text: {body!r}"
    assert cancelled == ([], True, before), f"Cancel: (requests, row kept, total) = {cancelled}"
    assert toast == "Video deleted successfully!!", f"Delete toast: {toast!r}"
    assert vl.row_for(driver, TEMP) is None, "The deleted row is still listed."
    assert vl.total_count(driver) == before - 1, f"Total {vl.total_count(driver)}, expected {before - 1}"


@pytest.mark.testrail(1247)
def test_62_edit_accepts_same_size_as_add(driver, base_url, assets):
    """C1247 - a 300 MB replacement is accepted in Edit as it is in Add (600 MB).

    The save request is blocked, so nothing is uploaded either way.
    """
    _open(driver, base_url)
    _show_all_rows(driver)
    record = _api_video(driver, BRAVO_EDITED)
    m = vl.open_edit(driver, BRAVO_EDITED)
    clear = m.find_elements(By.CSS_SELECTOR, ".uploaded-files .upload-file-clear-icon")
    ui.js_click(driver, clear[0])
    time.sleep(1)
    vl.attach_video(driver, m, assets["edit_size_mp4"])
    vl.reset_network_log(driver)
    vl.block_urls(driver, [f"{STATE['ondemand_api']}/{record['id']}*"])
    try:
        vl.submit(driver, m)
        time.sleep(3)
        error = " ".join(e.text for e in m.find_elements(By.CSS_SELECTOR, ".text-red") if e.text.strip())
        attempted = vl.requests(driver, f"/{record['id']}", "PUT")
    finally:
        vl.block_urls(driver, [])
    if vl.modal_open(driver, "Edit Video"):
        vl.close_modal(driver, "Edit Video")
    assert "200 mb" not in error.lower(), f"Edit refused the 300 MB file: {error!r} (Add allows 600 MB)"
    assert attempted, f"The replacement was not submitted (error: {error!r})"


@pytest.mark.testrail(805)
def test_63_reorder_by_drag_and_drop(driver, base_url):
    """C805 - a dragged row keeps its new position after Save & Next and a reload."""
    _open(driver, base_url)
    _show_all_rows(driver)
    before = [r["title"] for r in vl.table(driver)]
    vl.keyboard_move_row(driver, 0, 2)
    moved = [r["title"] for r in vl.table(driver)]
    expected = before[1:3] + [before[0]] + before[3:]
    vl.reset_network_log(driver)
    ui.js_click(driver, driver.find_element(By.XPATH, vl.SAVE_NEXT_BTN))
    vl.wait(driver, 30).until(EC.url_contains("/publish"))
    order_calls = vl.requests(driver, "/order", "PUT")
    _open(driver, base_url)
    _show_all_rows(driver)
    after = [r["title"] for r in vl.table(driver)]
    assert moved == expected, f"Drag result {moved}, expected {expected}"
    assert order_calls, "Save & Next sent no order update."
    assert after == expected, f"Order after reload {after}, expected {expected}"


@pytest.mark.testrail(553, 758, 760, 761)
def test_64_category_delete_confirmation_cancel_and_failure(driver, base_url):
    """C553 / C758 / C760 / C761 - confirm text, cancel, and a failing delete."""
    _open(driver, base_url)
    vl.add_category(driver, *ARCHIVE)
    _refresh_category_ids(driver)
    _show_all_rows(driver)
    m = vl.open_edit(driver, DELTA)
    vl.choose_category(driver, m, ARCHIVE[0])
    vl.submit(driver, m)
    vl.wait_modal_closed(driver, "Edit Video", 60)
    vl.wait_table_loaded(driver)

    pid, cid = STATE["portal_id"], STATE["categories"][ARCHIVE[0]]
    vl.reset_network_log(driver)
    ui.js_click(driver, vl.chip(driver, ARCHIVE[0])["element"].find_element(
        By.CSS_SELECTOR, ".video-category-chip-delete"))
    dialog = vl.confirmation(driver, "Delete Category")
    text = dialog.text
    requested_before_confirm = vl.requests(driver, f"videoCategory/portal/{pid}/{cid}", "DELETE")
    vl.cancel(driver, dialog, "Delete Category")
    after_cancel = (vl.requests(driver, f"videoCategory/portal/{pid}/{cid}", "DELETE"),
                    vl.chip(driver, ARCHIVE[0]) is not None)

    vl.dismiss_toast(driver)
    vl.block_urls(driver, [f"*videoCategory/portal/{pid}/{cid}"])
    try:
        ui.js_click(driver, vl.chip(driver, ARCHIVE[0])["element"].find_element(
            By.CSS_SELECTOR, ".video-category-chip-delete"))
        vl.confirm(driver, vl.confirmation(driver, "Delete Category"))
        toast = vl.wait_toast(driver, 10)
        time.sleep(2)
        loader_gone = not vl.visible(driver.find_elements(By.CSS_SELECTOR, ".ant-spin-fullscreen, .loader-container"))
        still_listed = vl.chip(driver, ARCHIVE[0]) is not None
    finally:
        vl.block_urls(driver, [])
    assert "Are you sure you want to delete this Category?" in text, f"Confirmation text: {text!r}"
    assert not requested_before_confirm, "A delete was sent before confirming."
    assert after_cancel == ([], True), f"Cancel: (requests, chip kept) = {after_cancel}"
    assert toast and "success" not in toast.lower(), f"No error toast for a failed delete: {toast!r}"
    assert loader_gone and still_listed, f"After a failed delete: loader cleared={loader_gone}, still listed={still_listed}"


@pytest.mark.testrail(554, 759, 555, 763)
def test_65_delete_category_with_videos(driver, base_url):
    """C554 / C759 / C555 / C763 - delete 'Archive'; its video stays, uncategorised."""
    _open(driver, base_url)
    _show_all_rows(driver)
    pid, cid = STATE["portal_id"], STATE["categories"][ARCHIVE[0]]
    vl.reset_network_log(driver)
    ui.js_click(driver, vl.chip(driver, ARCHIVE[0])["element"].find_element(
        By.CSS_SELECTOR, ".video-category-chip-delete"))
    vl.dismiss_toast(driver)
    vl.confirm(driver, vl.confirmation(driver, "Delete Category"))
    toast = vl.wait_toast(driver, 15)
    vl.wait_table_loaded(driver)
    time.sleep(2)
    deletes = vl.requests(driver, f"videoCategory/portal/{pid}/{cid}", "DELETE")
    refetched = (vl.requests(driver, f"videoCategory/portal/{pid}", "GET"),
                 vl.requests(driver, f"/portal/{pid}?pageNo", "GET"))
    _show_all_rows(driver)
    delta = next((r for r in vl.table(driver) if r["title"] == DELTA), None)
    assert deletes, "No DELETE videoCategory/portal/<portalId>/<categoryId> was sent."
    assert toast == "Category deleted successfully!!", f"Toast: {toast!r}"
    assert all(refetched), f"Not both lists refetched: categories={bool(refetched[0])}, videos={bool(refetched[1])}"
    assert vl.chip(driver, ARCHIVE[0]) is None, "The Archive chip is still shown."
    assert delta is not None, "C555 the video in the deleted category disappeared from the library."
    assert delta["category"] == "", f"C763 Category cell after delete: {delta['category']!r}"


# ----------------------- ATTENDEE PORTAL -------------------

STANDARD = [ALPHA, BRAVO_EDITED, CHARLIE, DELTA, ECHO]
HEROES = [HERO_1, HERO_2, HERO_3]


@pytest.mark.testrail(380, 1165, 1250, suite=8)
def test_70_portal_lists_heroes_and_standard_videos(attendee):
    """C380 / C1165 / C1250 - heroes in the carousel only, standard videos in the grid."""
    _attendee_library(attendee)
    try:
        vl.wait_library(attendee)
    except TimeoutException:
        pytest.fail(f"The video library never rendered. {vl.dump(attendee, 'portal_library')}")
    time.sleep(3)
    slides = vl.carousel_slides(attendee)
    overlay_labels = [b.get_attribute("aria-label") for b in attendee.find_elements(
        By.CSS_SELECTOR, ".player-container .video-play-overlay-button")]
    thumbs = attendee.find_elements(By.CSS_SELECTOR, ".player-container img, .player-container .fp-poster, "
                                                     ".player-container [style*='background-image']")
    grid = vl.cards(attendee)
    pill_total = next((p["count"] for p in vl.pills(attendee) if p["label"] == "All"), None)
    assert len(slides) >= 3, f"C380 carousel holds {len(slides)} slide(s), expected the 3 heroes"
    assert sorted(grid) == sorted(STANDARD), f"C380 grid shows {grid}, expected {STANDARD}"
    assert not set(grid) & set(HEROES), f"C1250 hero videos repeated in the grid: {set(grid) & set(HEROES)}"
    assert pill_total == len(STANDARD), f"C1250 the All pill counts {pill_total}, expected {len(STANDARD)}"
    assert any(HERO_1 in (label or "") for label in overlay_labels), (
        f"C1165 play overlays are not labelled with the hero titles: {overlay_labels}")
    assert thumbs, "C1165 no thumbnail is shown on the idle carousel slides."


@pytest.mark.testrail(381, 386, suite=8)
def test_71_grouped_view_and_uncategorised(attendee):
    """C381 / C386 - one panel per non-empty category in order, then 'Other'."""
    _attendee_library(attendee)
    vl.wait_library(attendee)
    found = vl.groups(attendee)
    titles = [g["title"] for g in found]
    by_title = {g["title"]: g for g in found}
    assert titles == [KEYNOTES[0], PANELS, "Other"], f"Groups: {titles} (Workshops has no videos, so no panel)"
    assert by_title[KEYNOTES[0]]["cards"] == [ALPHA], f"Keynotes panel: {by_title[KEYNOTES[0]]['cards']}"
    assert by_title[PANELS]["cards"] == [CHARLIE], f"Panels panel: {by_title[PANELS]['cards']}"
    assert sorted(by_title["Other"]["cards"]) == sorted([BRAVO_EDITED, DELTA, ECHO]), (
        f"C386 'Other' holds {by_title['Other']['cards']} (DELTA's category was deleted, the rest have none)")


@pytest.mark.testrail(382, 395, 383, suite=8)
def test_72_filter_by_category(attendee):
    """C382 / C395 / C383 - a pill shows only its videos, its description and its count."""
    _attendee_library(attendee)
    vl.wait_library(attendee)
    counts = {p["label"]: p["count"] for p in vl.pills(attendee)}
    shown = {}
    for label in counts:
        vl.click_pill(attendee, label)
        shown[label] = vl.cards(attendee)
    vl.click_pill(attendee, KEYNOTES[0])
    grouped = attendee.find_elements(By.CSS_SELECTOR, vl.GROUP_CSS)
    description = attendee.find_elements(By.CSS_SELECTOR, ".video-category-description")
    selected = [p["label"] for p in vl.pills(attendee) if p["selected"]]
    layout = attendee.execute_script(
        "const pills = document.querySelector('nav.video-category-filter').getBoundingClientRect();"
        "const desc = document.querySelector('.video-category-description');"
        "const card = document.querySelector('.video-card-module, .mui-video-card-module');"
        "if (!desc || !card) return null;"
        "const d = desc.getBoundingClientRect(), c = card.getBoundingClientRect();"
        "return {afterPills: d.top >= pills.bottom - 1, beforeGrid: d.bottom <= c.top + 1,"
        " gridOnScreen: c.top < window.innerHeight};")
    assert shown[KEYNOTES[0]] == [ALPHA], f"C382 Keynotes shows {shown[KEYNOTES[0]]}"
    assert not grouped, "C382 the grouped panels are still rendered after picking a category"
    assert selected == [KEYNOTES[0]], f"Selected pills: {selected}"
    assert description and description[0].text.strip() == KEYNOTES[1], (
        f"C382/C395 description: {[d.text for d in description]}")
    assert layout and all(layout.values()), f"C395 description placement: {layout}"
    wrong = {label: (counts[label], len(cards)) for label, cards in shown.items() if counts[label] != len(cards)}
    assert not wrong, f"C383 pill count vs cards shown: {wrong}"


@pytest.mark.testrail(384, 385, 389, suite=8)
def test_73_search_and_combined_filters(attendee):
    """C384 / C385 / C389 - search is case-insensitive, combines with a pill, can be cleared."""
    _attendee_library(attendee)
    vl.wait_library(attendee)
    vl.portal_search(attendee, "ALPHA")
    search_only = vl.cards(attendee)
    counts = {p["label"]: p["count"] for p in vl.pills(attendee)}

    vl.portal_search(attendee, "")
    vl.click_pill(attendee, PANELS)
    vl.portal_search(attendee, "char")
    combined = vl.cards(attendee)
    still_selected = [p["label"] for p in vl.pills(attendee) if p["selected"]]
    vl.portal_search(attendee, "keynote")
    combined_none = vl.cards(attendee)

    vl.click_pill(attendee, "All")
    vl.portal_search(attendee, "zz-no-such-video")
    empty = attendee.find_elements(By.CSS_SELECTOR, vl.EMPTY_CSS)
    no_match_cards = vl.cards(attendee)
    vl.portal_search(attendee, "")
    restored = vl.cards(attendee)

    assert search_only == [ALPHA], f"C384 'ALPHA' matched {search_only}"
    assert counts.get("All") == 1 and counts.get(KEYNOTES[0]) == 1 and counts.get(PANELS) == 0, (
        f"C384 pill counts during the search: {counts}")
    assert combined == [CHARLIE] and still_selected == [PANELS], (
        f"C385 Panels + 'char' shows {combined}, selected {still_selected}")
    assert combined_none == [], f"C385 Panels + 'keynote' shows {combined_none}"
    assert empty and not no_match_cards, f"C389 no-match state: empty={bool(empty)}, cards={no_match_cards}"
    assert sorted(restored) == sorted(STANDARD), f"C389 clearing the search shows {restored}"


@pytest.mark.testrail(391, suite=8)
def test_74_deleted_video_not_listed(attendee):
    """C391 - a video removed in the admin is not listed or counted.

    The admin has no 'inactive' switch for a video; deleting it is how a video
    leaves the active list (the portal requests status=active).
    """
    _attendee_library(attendee)
    vl.wait_library(attendee)
    total = next((p["count"] for p in vl.pills(attendee) if p["label"] == "All"), None)
    keynotes = next((p["count"] for p in vl.pills(attendee) if p["label"] == KEYNOTES[0]), None)
    assert TEMP not in vl.cards(attendee), "The deleted video is listed."
    assert total == len(STANDARD) and keynotes == 1, f"Counts include the deleted video: All={total}, Keynotes={keynotes}"


@pytest.mark.testrail(387, 1251, 392, suite=8)
def test_75_play_standard_video(attendee):
    """C387 / C1251 / C392 - the modal plays with controls; closing stops it; watch time is queued."""
    _attendee_library(attendee)
    vl.wait_library(attendee)
    vl.click_pill(attendee, KEYNOTES[0])
    card = attendee.find_element(By.XPATH, vl.CARD_XPATH)
    ui.js_click(attendee, card.find_element(By.CSS_SELECTOR, ".video-full-height"))
    modal = vl.wait(attendee, 20).until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".modal.show")))
    time.sleep(3)
    attendee.execute_script("const v = document.querySelector('.modal.show video'); v && v.play();")
    time.sleep(5)
    playing = attendee.execute_script(
        "const v = document.querySelector('.modal.show video'); return v ? {paused: v.paused, t: v.currentTime} : null;")
    controls = attendee.execute_script(
        "const m = document.querySelector('.modal.show');"
        "return {seek: !!m.querySelector('.fp-timeline, .fp-progress'),"
        " volume: !!m.querySelector('.fp-volume, .fp-volumebtn, .fp-volumebar'),"
        " fullscreen: !!m.querySelector('.fp-fullscreen, .fp-fullscreen-exit')};")
    attendee.execute_script("const v = document.querySelector('.modal.show video'); v && v.pause();")
    time.sleep(1)
    queued = attendee.execute_script(
        "return Object.keys(localStorage).filter(k => k.startsWith(arguments[0]))"
        ".map(k => localStorage.getItem(k)).join(' ');", STATE["portal_id"])
    ui.js_click(attendee, attendee.find_element(By.CSS_SELECTOR, ".modal.show .modal-content"))
    attendee.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
    time.sleep(2)
    closed = not attendee.find_elements(By.CSS_SELECTOR, ".modal.show")
    still_playing = [p for p in vl.players_state(attendee) if not p["paused"] and not p["inCarousel"]]

    vl.reset_network_log(attendee)
    vl.portal_open(attendee, f"{STATE['attendee_url']}/home", 8)
    posted = [r for r in vl.requests(attendee, "", "POST") if "VIDEO_WATCH_DURATION" in (r["body"] or "")]

    assert playing and not playing["paused"] and playing["t"] > 1, f"C387 the video did not play: {playing}"
    assert all(controls.values()), f"C387 player controls: {controls}"
    assert "VIDEO_WATCH_DURATION" in queued, "C392 no watch duration was recorded on pause."
    assert posted, "C392 the watch duration was not posted on the next page view."
    assert closed and not still_playing, f"C1251 after closing: closed={closed}, playing={still_playing}"


@pytest.mark.testrail(388, 1163, 1164, suite=8)
def test_76_hero_carousel(attendee):
    """C388 / C1163 / C1164 - arrows cycle; a side click centres; one hero plays at a time."""
    _attendee_library(attendee)
    vl.wait_library(attendee)
    time.sleep(4)

    def centred():
        return attendee.execute_script(
            "const slides = [...document.querySelectorAll('.player-container .video-item')];"
            "const mid = window.innerWidth / 2;"
            "let best = null, bestD = 1e9;"
            "slides.forEach((s, i) => { const r = s.getBoundingClientRect(); const d = Math.abs(r.left + r.width/2 - mid);"
            "  if (d < bestD) { bestD = d; best = i; } });"
            "return best;")

    start = centred()
    ui.js_click(attendee, attendee.find_element(By.CSS_SELECTOR, ".slide-arrow.right"))
    time.sleep(3)
    after_right = centred()
    ui.js_click(attendee, attendee.find_element(By.CSS_SELECTOR, ".slide-arrow.left"))
    time.sleep(3)
    back = centred()

    # C1164 - start the centred hero, then move on: it must pause.
    attendee.execute_script(
        "const s = document.querySelectorAll('.player-container .video-item')[arguments[0]];"
        "const v = s && s.querySelector('video'); v && v.play();", back)
    time.sleep(3)
    ui.js_click(attendee, attendee.find_element(By.CSS_SELECTOR, ".slide-arrow.right"))
    time.sleep(3)
    playing = [p for p in vl.players_state(attendee) if p["inCarousel"] and not p["paused"]]

    # C1163 - a click on a side slide's play button centres it and does not play.
    attendee.execute_script("document.querySelectorAll('.player-container video').forEach(v => v.pause());")
    current = centred()
    slides = vl.carousel_slides(attendee)
    side = (current + 1) % len(slides)
    button = slides[side].find_elements(By.CSS_SELECTOR, ".video-play-overlay-button")
    ui.js_click(attendee, button[0] if button else slides[side])
    time.sleep(3)
    side_playing = attendee.execute_script(
        "const s = document.querySelectorAll('.player-container .video-item')[arguments[0]];"
        "const v = s && s.querySelector('video'); return v ? !v.paused : false;", side)
    now_centred = centred()

    assert after_right != start and back == start, f"C388 arrows: start={start}, right={after_right}, left={back}"
    assert len(playing) <= 1, f"C1164 {len(playing)} hero videos playing after moving the carousel"
    assert now_centred == side, f"C1163 the clicked side slide ({side}) was not centred (centred={now_centred})"
    assert not side_playing, "C1163 clicking the side slide started playback"


@pytest.mark.testrail(393, 1252, suite=8)
def test_77_card_layout_and_truncation(attendee):
    """C393 / C1252 - thumbnail + title per card, equal heights, 90-character description."""
    _attendee_library(attendee)
    vl.wait_library(attendee)
    vl.click_pill(attendee, "All")
    info = attendee.execute_script(
        "return [...document.querySelectorAll('.video-card-module, .mui-video-card-module')].map(c => ({"
        " h: Math.round(c.getBoundingClientRect().height), w: Math.round(c.getBoundingClientRect().width),"
        " title: (c.querySelector('h6, h5') || {}).textContent || '',"
        " hasVideo: !!c.querySelector('video'), overflow: c.scrollWidth - c.clientWidth,"
        " desc: (c.querySelector('.video-card-description, .description') || {}).textContent || ''}));")
    alpha = next((c for c in info if c["title"].strip() == ALPHA), None)
    heights = {c["h"] for c in info}
    assert info and all(c["hasVideo"] and c["title"].strip() for c in info), f"C393 cards without thumbnail/title: {info}"
    assert max(heights) - min(heights) <= 2, f"C393 card heights differ: {sorted(heights)}"
    assert all(c["overflow"] <= 1 for c in info), "C393 a card overflows horizontally"
    assert alpha and alpha["desc"].strip() == LONG_DESCRIPTION[:90].strip() + "..." or \
        alpha and alpha["desc"] == LONG_DESCRIPTION[:90] + "...", f"C1252 card description: {alpha and alpha['desc']!r}"


@pytest.mark.testrail(394, 397, suite=8)
def test_78_responsive_widths(attendee):
    """C394 / C397 - no horizontal scroll at 375/768/1440; one column on mobile."""
    results = {}
    try:
        for width in (375, 768, 1440):
            attendee.set_window_size(width, 900)
            _attendee_library(attendee, settle=6)
            vl.wait_library(attendee)
            time.sleep(2)
            columns = attendee.execute_script(
                "return new Set([...document.querySelectorAll('.video-card-module, .mui-video-card-module')]"
                ".map(c => Math.round(c.getBoundingClientRect().left))).size;")
            pills_overflow = attendee.execute_script(
                "const n = document.querySelector('nav.video-category-filter');"
                "return n ? Math.max(0, n.getBoundingClientRect().right - document.documentElement.clientWidth) : 0;")
            selected = attendee.execute_script(
                "const s = document.querySelector('.category-pill.is-selected'), o = document.querySelector('.category-pill:not(.is-selected)');"
                "return s && o ? getComputedStyle(s).backgroundColor !== getComputedStyle(o).backgroundColor"
                " || getComputedStyle(s).color !== getComputedStyle(o).color : null;")
            results[width] = {"overflow": vl.horizontal_overflow(attendee), "columns": columns,
                              "pills_overflow": pills_overflow, "selected_distinct": selected}
    finally:
        attendee.set_window_size(1920, 1080)
    bad = {w: r for w, r in results.items() if r["overflow"] > 1 or r["pills_overflow"] > 1}
    assert not bad, f"C397/C394 horizontal overflow: {bad}"
    assert results[375]["columns"] == 1, f"C397 mobile shows {results[375]['columns']} columns"
    assert results[375]["selected_distinct"], f"C394 the active pill is not visually distinct: {results[375]}"


@pytest.mark.testrail(396, suite=8)
def test_79_loader_until_videos_load(attendee):
    """C396 - the loader stays up until the videos are in, even if categories land first."""
    _need_portal()
    vl.throttle(attendee, latency_ms=2500)
    try:
        attendee.get(f"{STATE['attendee_url']}/video-library")
        samples = []
        deadline = time.time() + 60
        while time.time() < deadline:
            state = attendee.execute_script(
                "const l = [...document.querySelectorAll('.loader, .loader-container, .spinner-border, [class*=loader]')]"
                ".some(e => e.offsetParent !== null);"
                "return {loader: l, module: !!document.querySelector('.video-library-module')};")
            samples.append(state)
            if state["module"]:
                break
            time.sleep(0.3)
    finally:
        vl.unthrottle(attendee)
    gaps = [i for i, s in enumerate(samples[:-1]) if not s["loader"] and not s["module"] and i > 3]
    assert samples and samples[-1]["module"], "The library never rendered under throttling."
    assert any(s["loader"] for s in samples), "No loader was shown while the videos loaded."
    assert not gaps, f"The loader disappeared before the videos rendered (samples {gaps})."


# ----------------------- VISIBILITY ------------------------

@pytest.mark.testrail(540, 539)
def test_80_hide_page_keeps_dark_mode(driver, base_url):
    """C540 / C539 - hiding the page persists ondemandActive=false and keeps dark mode."""
    _open(driver, base_url, "branding")
    switch = vl.wait(driver).until(EC.presence_of_element_located((
        By.XPATH, "//div[contains(@class,'bf-field')][label[normalize-space()='Dark mode']]//button[@role='switch']")))
    if switch.get_attribute("aria-checked") != "true":
        ui.js_click(driver, switch)
        time.sleep(1)
    ui.js_click(driver, driver.find_element(By.CSS_SELECTOR, "button[data-testid='branding-next-button']"))
    time.sleep(8)
    assert _branding(driver).get("darkModeEnabled") is True, "Dark mode did not save on Branding."

    _open(driver, base_url)
    page_switch = driver.find_element(By.XPATH, vl.PAGE_SWITCH)
    if page_switch.is_selected():
        ui.js_click(driver, page_switch)
        time.sleep(1)
    vl.reset_network_log(driver)
    ui.js_click(driver, driver.find_element(By.XPATH, vl.SAVE_NEXT_BTN))
    vl.wait(driver, 30).until(EC.url_contains("/publish"))
    time.sleep(2)
    branding = _branding(driver)
    assert branding.get("ondemandActive") is False, f"C539 ondemandActive saved as {branding.get('ondemandActive')!r}"
    assert branding.get("darkModeEnabled") is True, "C540 saving the Video Library step reset dark mode."


@pytest.mark.testrail(390, 408, suite=8)
def test_81_portal_nav_hides_video_library(attendee):
    """C390 / C408 - with the page off, the top bar has no Video Library entry."""
    _need_portal()
    vl.portal_open(attendee, f"{STATE['attendee_url']}/home", 8)
    labels = vl.nav_labels(attendee)
    assert labels, f"No top-bar links found on {attendee.current_url}"
    assert "Video Library" not in labels, f"Video Library still in the top bar: {labels}"


@pytest.mark.testrail(1248, suite=8)
def test_82_direct_url_redirects_when_deactivated():
    """C1248 - a fresh browser opening /video-library directly is sent home."""
    _need_portal()
    fresh = _chrome()
    try:
        vl.portal_open(fresh, f"{STATE['attendee_url']}/video-library", 10)
        landed = fresh.current_url
        rendered = bool(fresh.find_elements(By.CSS_SELECTOR, ".video-library-module"))
    finally:
        fresh.quit()
    assert landed.rstrip("/").endswith("/home") and not rendered, (
        f"Direct URL with the page off landed on {landed} (library rendered: {rendered})")


@pytest.mark.testrail(1245, 1246)
def test_83_hidden_page_after_reload(driver, base_url):
    """C1245 / C1246 - after a reload the label matches the off switch, and re-saving keeps it off."""
    _open(driver, base_url)
    switch_on = driver.find_element(By.XPATH, vl.PAGE_SWITCH).is_selected()
    label = driver.find_element(By.XPATH, vl.PAGE_SWITCH_LABEL).text.strip()
    ui.js_click(driver, driver.find_element(By.XPATH, vl.SAVE_NEXT_BTN))
    vl.wait(driver, 30).until(EC.url_contains("/publish"))
    time.sleep(2)
    saved = _branding(driver).get("ondemandActive")
    assert not switch_on and label == "Page Not Visible", (
        f"C1245 after reload: switch on={switch_on}, label={label!r}")
    assert saved is False, f"C1246 re-saving without touching the switch saved ondemandActive={saved!r}"


# ----------------------- CLEANUP ---------------------------

def _delete_portal_card(driver, name):
    """HARD GUARD: refuses any portal this run did not create."""
    if name not in CREATED_PORTALS:
        pytest.fail(f"REFUSING to delete '{name}' - not created by this run.")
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
    """Delete the run's portal and check every pre-existing portal is still listed."""
    if not CREATED_PORTALS:
        pytest.skip("Nothing was created.")
    vl.block_urls(driver, [])
    driver.get(CONTEXT["portal_list_url"])
    vl.wait(driver).until(EC.presence_of_element_located(
        (By.XPATH, "//div[@class='con-title'][normalize-space()='Portals']")))
    time.sleep(3)
    box = driver.find_element(By.CSS_SELECTOR, "input.connect-studio-search-input-small")
    box.send_keys(PORTAL_NAME)
    time.sleep(4)
    _delete_portal_card(driver, PORTAL_NAME)
    box = driver.find_element(By.CSS_SELECTOR, "input.connect-studio-search-input-small")
    box.send_keys(Keys.CONTROL, "a")
    box.send_keys(Keys.BACKSPACE)
    time.sleep(4)
    names = [e.text.strip() for e in driver.find_elements(By.CSS_SELECTOR, ".portal-name-text")]
    assert PORTAL_NAME not in names, "The run's portal is still listed."
    missing = [n for n in PORTAL_BASELINE if n not in names]
    assert not missing, f"Pre-existing portals missing after cleanup: {missing}"
