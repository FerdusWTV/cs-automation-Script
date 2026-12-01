import os
import sys

import pytest
import selenium
from dotenv import load_dotenv

import org_flow

# The flows print ✅ / ⚠️. On Windows, a redirected or piped stdout defaults to
# cp1252, which can't encode them and raises UnicodeEncodeError mid-test.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower() != "utf-8":
        _stream.reconfigure(encoding="utf-8", errors="replace")

# The five types session_test.py builds one webcast of each. These belong to the
# NON-EMBEDDED suite only: an embedded session is always 'Video only' (the app
# filters the type list down to a single option), so 03_embedded_test.py builds
# exactly one session and never sets a type.
WEBCAST_TYPES = ["VxS", "AxS", "V", "A", "AxE"]

# Each type is built twice: once with the Kollective eCDN, once without.
ECDN_MODES = ["both", "kollective", "none"]


# -----------------------------
# Command-line options
# -----------------------------
def pytest_addoption(parser):
    parser.addoption(
        "--env",
        action="store",
        default="dev",
        help="Environment to run tests against: dev or prod",
    )
    parser.addoption(
        "--base-url",
        action="store",
        default=None,
        help=(
            "Override the admin URL the tests hit (e.g. http://localhost:3000 for a "
            "locally-running app). Omit to use the URL for --env."
        ),
    )
    parser.addoption(
        "--webcast-type",
        action="store",
        default=None,
        choices=WEBCAST_TYPES,
        help=(
            "session_test.py only. Create a single webcast of this type instead "
            f"of all five. One of: {', '.join(WEBCAST_TYPES)}. Omit to create the "
            "full set. Has no effect on 03_embedded_test.py, where a session is "
            "always 'Video only'."
        ),
    )
    parser.addoption(
        "--ecdn",
        action="store",
        default="both",
        choices=ECDN_MODES,
        help=(
            "session_test.py only. Which eCDN variant of each webcast to build: "
            "'kollective', 'none', or 'both' (default — one of each)."
        ),
    )
    parser.addoption(
        "--embed-org",
        action="store",
        default=None,
        help=(
            "Organization the embedded-session suite works in. Omit to use "
            "whichever organization the Organizations list shows first."
        ),
    )
    parser.addoption(
        "--embed-client",
        action="store",
        default=None,
        help=(
            "Name of the embedded client to use. Reused when it already exists, "
            "created otherwise. Default: 'Automation Embedded Client'."
        ),
    )
    parser.addoption(
        "--embed-portal-id",
        action="store",
        default=None,
        help=(
            "Portal whose sessions the embedded-session suite embeds. Omit to "
            "discover it by opening TARGET_PORTAL the normal way."
        ),
    )
    parser.addoption(
        "--testrail-out",
        action="store",
        default=None,
        help=(
            "Write a {case_id: status} JSON of this run's results to this path, "
            "for uploading to TestRail. Only tests carrying a @pytest.mark.testrail "
            "marker are included. Default: testrail_results/<modules>_<env>_<time>.json"
        ),
    )
    # Every run that covers TestRail cases is published (see TESTRAIL_REPORTING.md):
    # a TestRail run per suite + an HTML/Markdown report in testrail_reports/.
    parser.addoption(
        "--no-testrail",
        action="store_true",
        default=False,
        help="Do not create a TestRail run or report for this run (the results JSON is still written).",
    )
    parser.addoption(
        "--testrail-name",
        action="store",
        default=None,
        help="Name for the TestRail run. Default: '<suite files> - <env> - automated <date time>'.",
    )


# ----------------------- ENV ------------------------

# Default webcast titles: 1..5 are the eCDN 'None' set, 6..10 the Kollective
# set, one per type in the same order. NEW_WEBCAST_TITLE_1..10 override them.
DEFAULT_TITLES = [
    "Automated Webcast VxS - 001",
    "Automated Webcast AxS - 002",
    "Automated Webcast V - 003",
    "Automated Webcast A - 004",
    "Automated Webcast AxE - 005",
    "Automated Webcast VxS Kollective - 006",
    "Automated Webcast AxS Kollective - 007",
    "Automated Webcast V Kollective - 008",
    "Automated Webcast A Kollective - 009",
    "Automated Webcast AxE Kollective - 010",
]

# The exact labels shown in the 'Webcast details' type dropdown. There is no
# separate AxE option in the app — the AxE webcast uses 'Audio only' too.
DEFAULT_TYPE_LABELS = {
    "webcast_type_1": ("WEBCAST_TYPE_VxS", "Video & slides (default)"),
    "webcast_type_2": ("WEBCAST_TYPE_AxS", "Audio & slides"),
    "webcast_type_3": ("WEBCAST_TYPE_V", "Video only"),
    "webcast_type_4": ("WEBCAST_TYPE_A", "Audio only"),
    "webcast_type_5": ("WEBCAST_TYPE_AxE", "Audio only"),
}


@pytest.fixture(scope="session")
def config(request):
    """Test configuration for the selected --env.

    dev and prod read the same settings from differently-suffixed env vars:
    prod uses the `_PROD` suffix (URL_PROD, EMAIL_PROD, ...), dev uses the bare
    names. The org-level credentials fall back to the plain ones when unset.
    """
    load_dotenv()
    suffix = "_PROD" if request.config.getoption("--env") == "prod" else ""

    def env(name):
        """Read NAME for the selected environment (NAME_PROD on prod, NAME on dev).

        Deliberately does NOT fall back to the other environment's variable — a
        missing URL_PROD must fail loudly, not quietly point a prod run at dev.
        """
        return os.getenv(f"{name}{suffix}")

    # Audio / Audio & slides webcasts take several headshots. HEADSHOT_PATHS is
    # a comma-separated list; it falls back to the single HEADSHOT_PATH.
    headshot_paths = [
        p.strip()
        for p in (os.getenv("HEADSHOT_PATHS") or os.getenv("HEADSHOT_PATH") or "").split(",")
        if p.strip()
    ]

    config = {
        # Credentials / target
        "url": env("URL"),
        "email": env("EMAIL"),
        "password": env("PASSWORD"),
        "url_org": env("URL_ORG") or env("URL"),
        "email_org": env("EMAIL_ORG") or env("EMAIL"),
        "password_org": env("PASSWORD_ORG") or env("PASSWORD"),
        # The one setting that DOES fall back across environments: prod reuses
        # the dev portal name when TARGET_PORTAL_PROD isn't set.
        "target_portal": env("TARGET_PORTAL") or os.getenv("TARGET_PORTAL"),
        "web": os.getenv("WEB", ""),
        # Organization the portal suite (02) works in: PORTAL_ORG on dev,
        # PORTAL_ORG_PROD on prod. Unset = the account's own / first org.
        "portal_org": env("PORTAL_ORG"),
        # Organizations the client (01) and language (04) suites open: CLIENT_ORG /
        # LANG_ORG on dev, CLIENT_ORG_PROD / LANG_ORG_PROD on prod.
        "client_org": env("CLIENT_ORG"),
        "lang_org": env("LANG_ORG"),

        # Local media used by the content uploads
        "slide_path": os.getenv("SLIDE_PATH"),
        "video_path": os.getenv("VIDEO_PATH"),
        "headshot_path": os.getenv("HEADSHOT_PATH"),
        "headshot_paths": headshot_paths,
        "audio_path": os.getenv("AUDIO_PATH"),
        # Webcast Layout: the 'Enable Downloads' document (pdf/ppt, max 20 MB;
        # defaults to the slide PDF) and the 'Enable Slido' URL.
        "download_doc_path": os.getenv("DOWNLOAD_DOC_PATH") or os.getenv("SLIDE_PATH"),
        "slido_url": os.getenv("SLIDO_URL", "https://app.sli.do/event/automation-test"),

        # Webcasts to build
        "new_webcast_title": os.getenv("NEW_WEBCAST_TITLE"),
        "webcast_title": os.getenv("WEBCAST_TITLE"),
        "webcast_titles": [
            os.getenv(f"NEW_WEBCAST_TITLE_{i}", default)
            for i, default in enumerate(DEFAULT_TITLES, start=1)
        ],
        "single_webcast_type": request.config.getoption("--webcast-type"),
        "ecdn_mode": request.config.getoption("--ecdn"),
        # The eCDN option label the Kollective webcasts pick.
        "kollective_label": os.getenv("ECDN_KOLLECTIVE_LABEL", "Kollective"),
        # Portal for the Kollective webcasts: it must sit in an org with
        # Kollective enabled (KOLLECTIVE_ORG). Unset = TARGET_PORTAL. Reached
        # with the admin account, since the org account is confined to its org.
        "kollective_org": env("KOLLECTIVE_ORG"),
        # Org that owns TARGET_PORTAL (TARGET_ORG / TARGET_ORG_PROD). Only its
        # name is used: a client list opened by id shows no org name, and the
        # 'View Portals' links copy organizationName from the URL.
        "target_org": env("TARGET_ORG"),
        "kollective_client": env("KOLLECTIVE_CLIENT"),
        "kollective_portal": env("KOLLECTIVE_PORTAL"),
        "kollective_account": {
            "url_org": env("URL"),
            "email_org": env("KOLLECTIVE_EMAIL") or env("EMAIL"),
            "password_org": env("KOLLECTIVE_PASSWORD") or env("PASSWORD"),
        },

        # Embedded sessions (03_embedded_test.py). `embed_org` is optional —
        # left unset, the suite opens whichever organization comes first.
        # Note there is no type setting here: embedded is always 'Video only'.
        "embed_org": request.config.getoption("--embed-org") or os.getenv("EMBED_ORG"),
        "embed_client": (
            request.config.getoption("--embed-client")
            or os.getenv("EMBED_CLIENT")
            or "Automated Embedded"
        ),
        "plain_client": os.getenv("EMBED_PLAIN_CLIENT") or "Automated Plain",
        "embed_portal_id": (
            request.config.getoption("--embed-portal-id") or os.getenv("EMBED_PORTAL_ID")
        ),
    }

    for key, (env_name, default) in DEFAULT_TYPE_LABELS.items():
        config[key] = os.getenv(env_name, default)

    return config


# -----------------------------
# TestRail result capture
# -----------------------------
# A test states which TestRail case it covers with `@pytest.mark.testrail(588)`.
# With --testrail-out, the run's outcomes are collected into a JSON file that
# the upload script turns into add_results_for_cases calls. Tests without the
# marker are ignored entirely, so the file never invents coverage.

# TestRail status ids.
TESTRAIL_PASSED = 1
TESTRAIL_BLOCKED = 2
TESTRAIL_FAILED = 5

_testrail_results = {}
# case_id -> TestRail suite, from the marker's `suite=` keyword (default 7, Admin
# Panel). Lets one module cover cases in both the Admin (7) and Portal (8) suites.
_testrail_suites = {}
# case_id -> why it failed / was blocked, and which pytest test(s) covered it.
# They become the TestRail result comment and the report's failure table.
_testrail_messages = {}
_testrail_tests = {}
# Test files that ran, for the default run name.
_testrail_modules = []


def _short_reason(report):
    """One readable line for a plain (non-`tr`) failure or skip."""
    if report.skipped and isinstance(report.longrepr, tuple):
        return str(report.longrepr[2]).replace("Skipped: ", "")
    text = (getattr(report, "longreprtext", "") or "").strip()
    errors = [line.strip()[1:].strip() for line in text.splitlines() if line.strip().startswith("E ")]
    errors = [e for e in errors if e and "No symbol" not in e and "Stacktrace" not in e
              and not e.startswith("+")]
    if errors:
        return " ".join(errors[:2])[:600]
    return text.splitlines()[-1][:600] if text else ""


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Record each marked test's outcome against its TestRail case id.

    Only the `call` phase is recorded for passes, but a setup error still has to
    count as a failure — a test whose fixtures blew up did not verify anything.
    A skip becomes 'blocked': the case was not executed, which is what TestRail's
    blocked status means, and is honest about coverage in a way 'passed' is not.
    """
    outcome = yield
    report = outcome.get_result()

    marker = item.get_closest_marker("testrail")
    if marker is None or not marker.args:
        return

    if report.failed:
        status = TESTRAIL_FAILED
    elif report.skipped:
        status = TESTRAIL_BLOCKED
    elif report.when == "call" and report.passed:
        status = TESTRAIL_PASSED
    else:
        return  # a passing setup/teardown phase says nothing on its own

    suite_id = marker.kwargs.get("suite", 7)
    # A test that used the `tr` fixture and reached tr.done() reports each case
    # on its own: only the cases with a failed check are marked failed.
    per_case = getattr(item, "_tr_case_failures", None)
    checked = report.when == "call" and getattr(item, "_tr_checked", False)
    module = item.nodeid.split("::")[0]
    if module not in _testrail_modules:
        _testrail_modules.append(module)
    for case_id in marker.args:
        _testrail_suites[case_id] = suite_id
        tests = _testrail_tests.setdefault(case_id, [])
        if item.nodeid not in tests:
            tests.append(item.nodeid)
        if checked:
            case_status = TESTRAIL_FAILED if per_case.get(case_id) else TESTRAIL_PASSED
            if per_case.get(case_id):
                _testrail_messages.setdefault(case_id, []).extend(per_case[case_id])
            if _testrail_results.get(case_id) != TESTRAIL_FAILED:
                _testrail_results[case_id] = case_status
            continue
        if status != TESTRAIL_PASSED:
            reason = _short_reason(report)
            if reason and reason not in _testrail_messages.get(case_id, []):
                _testrail_messages.setdefault(case_id, []).append(reason)
        # Never let a later phase downgrade a recorded failure to a pass.
        if _testrail_results.get(case_id) in (TESTRAIL_FAILED,):
            continue
        _testrail_results[case_id] = status


class _CaseChecks:
    """Soft, per-case assertions for a test that covers several TestRail cases.

        tr.check(530, progress_ok, "progress never advanced")
        ...
        tr.done()   # fails the test if any check failed

    Every check runs, and the result file marks only the cases whose checks
    failed. An exception before done() still fails every case of the test.
    """

    def __init__(self, item):
        self.item = item
        item._tr_case_failures = {}

    def check(self, case_id, ok, message):
        if not ok:
            self.item._tr_case_failures.setdefault(case_id, []).append(message)
        return bool(ok)

    def done(self):
        self.item._tr_checked = True
        failures = self.item._tr_case_failures
        if failures:
            pytest.fail("\n".join(f"C{case}: {msg}" for case, msgs in sorted(failures.items()) for msg in msgs))


@pytest.fixture
def tr(request):
    """Per-case soft checks; see _CaseChecks."""
    return _CaseChecks(request.node)


def pytest_sessionfinish(session, exitstatus):
    """Write the run's case results, then publish them (TESTRAIL_REPORTING.md).

    Every run that covered at least one TestRail case:
      1. writes the results JSON (--testrail-out, or testrail_results/<...>.json);
      2. creates one TestRail run per suite, each result carrying why it failed and
         the defect it is filed under (from the *DEFECTS*.md files);
      3. writes an HTML + Markdown report for each run into testrail_reports/.
    --no-testrail stops after step 1. A TestRail outage never fails the test run.
    """
    import datetime
    import json

    if not _testrail_results:
        return
    config = session.config
    env = config.getoption("--env")
    stamp = datetime.datetime.now()
    modules = [os.path.splitext(os.path.basename(m))[0] for m in _testrail_modules]
    path = config.getoption("--testrail-out")
    if not path:
        os.makedirs("testrail_results", exist_ok=True)
        path = os.path.join("testrail_results",
                            f"{'+'.join(modules) or 'run'}_{env}_{stamp:%Y%m%d_%H%M%S}.json")
    results = [
        {
            "case_id": cid,
            "status_id": sid,
            "suite_id": _testrail_suites.get(cid, 7),
            "messages": _testrail_messages.get(cid, []),
            "tests": _testrail_tests.get(cid, []),
        }
        for cid, sid in sorted(_testrail_results.items())
    ]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nTestRail results for {len(results)} cases written to {path}")

    if config.getoption("--no-testrail"):
        print("--no-testrail: no TestRail run or report created.")
        return
    try:
        import testrail_report
        import testrail_upload

        name = config.getoption("--testrail-name") or (
            f"{', '.join(modules) or 'pytest'} - {env} - automated {stamp:%Y-%m-%d %H:%M}")
        context = {
            "env": env,
            "base_url": config.getoption("--base-url") or "",
            "modules": modules,
            "exit_status": int(exitstatus),
            "results_file": path,
            "html_report": getattr(config.option, "htmlpath", None) or "",
        }
        for suite_id in sorted({r["suite_id"] for r in results}):
            run = testrail_upload.upload(
                [r for r in results if r["suite_id"] == suite_id], name, suite_id=suite_id,
                comment=f"Automated: {', '.join(_testrail_modules)} ({env})", context=context)
            files = testrail_report.build(run["id"], context=context)
            print(f"TestRail run {run['id']}: {run['url']}")
            print(f"TestRail report: {', '.join(files)}")
    except BaseException as exc:  # noqa: BLE001 - also SystemExit from the API helper
        print(f"\n!! TestRail publishing failed ({exc!r}). Results are in {path}; publish later with:\n"
              f"   python testrail_upload.py {path} --name \"<run name>\" --suite-id <7|8>")


# -----------------------------
# Report decoration
# -----------------------------
def pytest_report_header(config):
    """Show the Selenium version in the console header."""
    return f"Selenium Version: {selenium.__version__}"


def pytest_configure(config):
    """Add the Selenium version to the HTML report's Environment table.

    Also force UTF-8 on the console streams. The flows print emoji status
    markers; under `-s` those go straight to a cp1252 Windows console and every
    test dies with UnicodeEncodeError before its assertions are ever reached.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass  # not a reconfigurable text stream (e.g. pytest's capture buffer)

    config.addinivalue_line(
        "markers",
        "testrail(*case_ids, suite=7): TestRail case(s) in project 2 this test covers "
        "(suite 7 Admin Panel by default, suite=8 for Portal Panel).",
    )

    if hasattr(config, "_metadata") and config._metadata is not None:
        config._metadata["Selenium Version"] = selenium.__version__

    # Prod holds real customer organizations: every suite may only touch the
    # ones listed in ALLOWED_ORGS_PROD, and a prod run without that list stops.
    if config.getoption("--env") == "prod":
        load_dotenv()
        allowed = (os.getenv("ALLOWED_ORGS_PROD") or "").split(",")
        org_flow.restrict_to(allowed)
        if not org_flow.ALLOWED_ORGS:
            raise pytest.UsageError("ALLOWED_ORGS_PROD must be set in .env for --env=prod.")


# `optionalhook=True` lets these register even when pytest-html isn't installed;
# without it pluggy raises PluginValidationError ("unknown hook") at collection.
@pytest.hookimpl(optionalhook=True)
def pytest_html_results_summary(prefix, summary, postfix):
    prefix.extend([f"Selenium Version: {selenium.__version__}"])


@pytest.hookimpl(optionalhook=True)
def pytest_html_report_title(report):
    report.title = "Automation Test Report"
