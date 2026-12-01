"""Push a pytest run's results into TestRail.

Reads the JSON that `pytest --testrail-out=...` writes — a list of
`{"case_id": .., "status_id": ..}` — creates a run scoped to exactly those
cases, and posts every result in one call.

    python testrail_upload.py embedded_results.json --name "Embedded sessions — dev"

Credentials come from ~/.ccr/.env (TESTRAIL_URL, TESTRAIL_USER, TESTRAIL_API_KEY).
Project and suite default to Connect Studio / Admin Panel; pass --project-id or
--suite-id to target something else.

`--dry-run` prints what would be sent and touches nothing, which is the right
default habit before writing to a shared tracker.

pytest now does this by itself at the end of every run (conftest.py, see
TESTRAIL_REPORTING.md); use this script to publish a results file by hand. It also
writes the run's report into testrail_reports/ (skip with --no-report).

Optional per-result keys (written by conftest, or by hand for a manual/review run):
    "comment"  - this case's own result text (e.g. the failure message); it is
                 appended to --comment, so the shared context is kept
    "defects"  - Jira keys, e.g. "CONST-2329" or "CONST-1889, CONST-2329"
    "elapsed"  - e.g. "1m 5s"
A result with status_id 3 (untested) puts the case in the run with no result,
since TestRail does not accept "untested" as a posted result.

--description sets the run description (environment, build/commit, how it was run).
"""

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request

DEFAULT_PROJECT_ID = 2  # Connect Studio
DEFAULT_SUITE_ID = 7    # Admin Panel

STATUS_NAMES = {1: "passed", 2: "blocked", 3: "untested", 4: "retest", 5: "failed"}


def load_credentials(env_path=None):
    """Read the TestRail credentials out of ~/.ccr/.env (or the environment)."""
    path = env_path or os.path.join(os.path.expanduser("~"), ".ccr", ".env")
    values = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")

    url = os.getenv("TESTRAIL_URL") or values.get("TESTRAIL_URL")
    user = os.getenv("TESTRAIL_USER") or values.get("TESTRAIL_USER")
    key = os.getenv("TESTRAIL_API_KEY") or values.get("TESTRAIL_API_KEY")
    if not (url and user and key):
        sys.exit(f"TESTRAIL_URL / TESTRAIL_USER / TESTRAIL_API_KEY not found in {path}")
    return url.rstrip("/"), user, key


def call(url, user, key, endpoint, payload=None):
    """One TestRail API v2 call. POSTs when `payload` is given, GETs otherwise."""
    request = urllib.request.Request(f"{url}/index.php?/api/v2/{endpoint}")
    token = base64.b64encode(f"{user}:{key}".encode()).decode()
    request.add_header("Authorization", f"Basic {token}")
    request.add_header("Content-Type", "application/json")
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        request.add_header("Content-Length", str(len(data)))
    try:
        with urllib.request.urlopen(request, data) as response:
            body = response.read().decode()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as error:
        sys.exit(f"TestRail {endpoint} failed: {error.code} {error.read().decode()[:400]}")



def _comment(result, header, defects):
    """The TestRail result comment: what ran, why it failed, the defect it is filed under."""
    parts = [header]
    if result.get("comment"):
        parts.append(result["comment"])
    if result.get("messages"):
        parts.append("Failure:\n" + "\n".join(f"- {m}" for m in result["messages"]))
    if result.get("tests"):
        parts.append("Covered by: " + ", ".join(result["tests"]))
    for d in defects:
        parts.append(f"Known defect {d['id']}: {d['title']} ({d['file']})")
    return "\n\n".join(p for p in parts if p)


def upload(results, name, suite_id=DEFAULT_SUITE_ID, project_id=DEFAULT_PROJECT_ID,
           comment="Automated", context=None, description=None):
    """Create a run holding exactly `results`' cases and post them. Returns the run.

    Per-result keys besides case_id/status_id (all optional):
      messages  - why it failed / was blocked (written by conftest)
      tests     - the pytest node ids that covered it (written by conftest)
      comment   - this case's own result text
      defects   - Jira keys; merged with the *DEFECTS*.md entries for the case
      elapsed   - e.g. "1m 5s"
    status_id 3 (untested) puts the case in the run without posting a result.
    """
    import testrail_report

    url, user, key = load_credentials()
    known = testrail_report.defect_map()
    context = context or {}
    if description is None:
        description = "\n".join(filter(None, [
            f"Automated run of {', '.join(context.get('modules', [])) or 'pytest'}",
            f"Environment: {context['env']}" if context.get("env") else "",
            f"Admin URL override: {context['base_url']}" if context.get("base_url") else "",
            f"Results file: {context['results_file']}" if context.get("results_file") else "",
        ]))
    run = call(url, user, key, f"add_run/{project_id}", {
        "suite_id": suite_id,
        "name": name,
        "description": description,
        "include_all": False,
        "case_ids": [r["case_id"] for r in results],
    })
    payload = []
    for r in results:
        if r["status_id"] == 3:
            continue  # TestRail rejects 'untested' as a result; the case just sits in the run
        linked = known.get(r["case_id"], []) if r["status_id"] != 1 else []
        entry = {"case_id": r["case_id"], "status_id": r["status_id"],
                 "comment": _comment(r, comment, linked)}
        refs = [x.strip() for x in str(r.get("defects") or "").split(",") if x.strip()]
        # A bare number ('1') means nothing in TestRail's Defects field; name its file.
        refs += [d["id"] if any(ch.isalpha() for ch in d["id"])
                 else f"{os.path.splitext(d['file'])[0]}#{d['id']}" for d in linked]
        refs = list(dict.fromkeys(refs))
        if refs:
            entry["defects"] = ", ".join(refs)[:250]
        if r.get("elapsed"):
            entry["elapsed"] = r["elapsed"]
        payload.append(entry)
    if payload:
        call(url, user, key, f"add_results_for_cases/{run['id']}", {"results": payload})
    return run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", help="JSON written by pytest --testrail-out")
    parser.add_argument("--name", required=True, help="Name for the TestRail run")
    parser.add_argument("--project-id", type=int, default=DEFAULT_PROJECT_ID)
    parser.add_argument("--suite-id", type=int, default=DEFAULT_SUITE_ID)
    parser.add_argument("--comment", default="Automated")
    parser.add_argument("--description", default=None,
                        help="Run description (environment, build/commit, how it was run).")
    parser.add_argument("--no-report", action="store_true",
                        help="Skip the HTML/Markdown report in testrail_reports/.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the run that would be created and exit without writing.",
    )
    args = parser.parse_args()

    with open(args.results, encoding="utf-8") as f:
        results = json.load(f)
    if not results:
        sys.exit(f"{args.results} holds no results.")

    # Results from a module that spans suites carry a suite_id; a TestRail run
    # belongs to one suite, so keep only this run's. Older files have none.
    other = [r for r in results if r.get("suite_id", args.suite_id) != args.suite_id]
    results = [r for r in results if r.get("suite_id", args.suite_id) == args.suite_id]
    if other:
        print(f"Skipping {len(other)} result(s) for other suites "
              f"({sorted({r['suite_id'] for r in other})}); upload those with --suite-id.")
    if not results:
        sys.exit(f"{args.results} holds no results for suite {args.suite_id}.")

    tally = {}
    for r in results:
        label = STATUS_NAMES.get(r["status_id"], r["status_id"])
        tally[label] = tally.get(label, 0) + 1
    print(f"Run name : {args.name}")
    print(f"Project  : {args.project_id}   Suite: {args.suite_id}")
    print(f"Cases    : {len(results)} -> {', '.join(str(r['case_id']) for r in results)}")
    print(f"Results  : {tally}")
    if args.dry_run:
        print("\n--dry-run: nothing was sent to TestRail.")
        return

    context = {"results_file": args.results}
    run = upload(results, args.name, args.suite_id, args.project_id, args.comment,
                 context, description=args.description)
    print(f"\nCreated run {run['id']}: {run['url']}")
    print(f"Posted {sum(1 for r in results if r['status_id'] != 3)} results.")
    if not args.no_report:
        import testrail_report
        print("Report: " + ", ".join(testrail_report.build(run["id"], context=context)))


if __name__ == "__main__":
    main()
