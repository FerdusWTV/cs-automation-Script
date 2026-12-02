# TestRail reporting — every run gets a TestRail run and a report

**Rule (set 1 Dec 2026):** whenever a test in this repo is run, its results go to TestRail
and a report is generated for that run. This is automatic. Don't skip it, and don't hand
over test results without the TestRail run link and the report.

## What happens at the end of every `pytest` run

`conftest.py › pytest_sessionfinish` runs once any executed test carries a
`@pytest.mark.testrail(<case ids>, suite=7|8)` marker:

1. **Results file.** The JSON is written to `--testrail-out=<path>`, or by default to
   `testrail_results/<test files>_<env>_<yyyymmdd_hhmmss>.json`. Each entry has `case_id`,
   `status_id` (1 passed, 2 blocked = skipped, 5 failed), `suite_id`, `messages` (why it
   failed or was blocked: the `tr.check` messages or the assertion/skip text) and `tests`
   (pytest node ids).
2. **TestRail run.** One run per suite in project 2 is created through
   `testrail_upload.upload()`, holding exactly the executed cases.
   - Default name: `<test files> - <env> - automated <yyyy-mm-dd hh:mm>`; override it with
     `--testrail-name "..."`.
   - The run description lists the test files, environment and results file.
   - Each result comment says what ran, why it failed, which pytest test covered it, and
     the known defect it is filed under. Failed and blocked results get the defect IDs in
     TestRail's **Defects** field.
3. **Report.** `testrail_report.build(run_id)` writes
   `testrail_reports/run<id>_<name>.html` (self-contained, light and dark) and a `.md` twin
   containing:
   - the pass rate over executed cases, with counts for failed, blocked, retest and untested;
   - a per-section table;
   - failed and blocked cases with the reason and the linked defect (Jira keys on the
     result plus `*DEFECTS*.md` entries);
   - the defects this run hit;
   - cases in the same sections that this run didn't execute (manual coverage);
   - cases in the run without a result, and the passed cases.

The console ends with `TestRail run N: <url>` and `TestRail report: <paths>`. If TestRail
can't be reached, the test run itself does **not** fail: the results file is kept and the
console prints the command to publish it later.

## Options

| Option | Effect |
|---|---|
| `--testrail-name "..."` | Name of the TestRail run |
| `--testrail-out=path.json` | Where the results JSON goes (default `testrail_results/…`) |
| `--no-testrail` | Write the JSON only; no TestRail run, no report (local debugging) |

## By hand

```powershell
# Publish a results file later (also writes the report; --no-report skips it)
python testrail_upload.py testrail_results\<file>.json --name "<run name>" --suite-id 7

# (Re)build the report of any TestRail run, e.g. one created in the TestRail UI
python testrail_report.py 20 --env dev
```

`testrail_upload.py` also accepts hand-written results, e.g. for a manual or review run.
Optional per-result keys: `comment`, `defects` (Jira keys), `elapsed`. `status_id` 3
puts the case in the run without posting a result.

## Linking defects

`testrail_report.defect_map()` reads every `*DEFECTS*.md` next to this file. A defect is
linked to a case when either:

- a summary table row starts with the defect ID and names the case, e.g.
  `| A1 | title | … | C1301, C1302 |` (ranges like `C1310–C1312` work); or
- a `## <id>. Title` heading is followed by a `**TestRail cases:** C…` line.

Bare numeric IDs are written to TestRail as `<FILE>#<n>`, e.g. `REGISTRATION_DEFECTS#1`.

## Reports so far

| Run | What | Report |
|---|---|---|
| R20 | Admin Registration Access, dev (09_admin_registration_test.py) | `testrail_reports/run20_*.html` |
| R21 | Portal registration code review, suite 8 (manual) | `testrail_reports/run21_*.html` |
| R26 | Admin registration multi-language code review, suite 7 (no browser; 8 cases Retest, A7/A8/A12/A15–A20, Jira CONST-2337–2342) | `testrail_reports/run26_*.html`; shareable page https://claude.ai/artifact/HxYB8oei6kPjp67A7wXq8D |

A shareable copy of any report: `python testrail_report.py <run id> --artifact "<page name>"` also writes
`<stem>_artifact.html` (the same page without the document wrapper), which Claude publishes as a
private claude.ai page that can then be shared from its Share menu.

`testrail_reports/` and `testrail_results/` are git-ignored and a cleanup can delete them;
rebuild any report with `python testrail_report.py <run id>`.
