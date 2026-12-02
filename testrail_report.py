"""Build a TestRail run report (HTML + Markdown) from the run's data in TestRail.

TestRail's own report templates are not exposed through the API on this instance
(`get_reports/2` is empty), so the report is assembled here from the run, its tests,
their latest results, the suite's sections and the case list:

    * header      run name + link, suite, environment, test files, created time
    * verdict     pass rate and counts, status bar
    * by section  totals per TestRail section
    * failures    every failed / blocked case: reason (from the result comment) and
                  the known defect it is filed under (from the *DEFECTS*.md files)
    * defects     the defects this run hit, with their cases
    * coverage    cases in the same sections that this run did NOT execute (manual)
    * passed      the passing cases (collapsed in HTML)

Written to testrail_reports/run<id>_<name>.html and .md. pytest calls `build` itself
after every run (conftest.py, see TESTRAIL_REPORTING.md); by hand:

    python testrail_report.py 20            # report for TestRail run 20
    python testrail_report.py 20 --out C:\\some\\folder
"""

import argparse
import base64
import datetime
import glob
import html
import json
import os
import re
import urllib.error
import urllib.request

from testrail_upload import load_credentials

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, "testrail_reports")
STATUS = {1: "Passed", 2: "Blocked", 3: "Untested", 4: "Retest", 5: "Failed",
          7: "Automation Passed", 8: "Automation Failed", 9: "Automation Error"}
PASSED, BLOCKED, UNTESTED, RETEST, FAILED = 1, 2, 3, 4, 5
# Statuses that need attention in the report (untested ones get their own list).
PROBLEM = {BLOCKED, RETEST, FAILED, 8, 9}


# ----------------------------------------------------------------- TestRail API

class _Api:
    def __init__(self):
        self.url, self.user, self.key = load_credentials()

    def get(self, endpoint):
        request = urllib.request.Request(f"{self.url}/index.php?/api/v2/{endpoint}")
        token = base64.b64encode(f"{self.user}:{self.key}".encode()).decode()
        request.add_header("Authorization", f"Basic {token}")
        request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request) as response:
                return json.loads(response.read().decode() or "null")
        except urllib.error.HTTPError as error:
            raise RuntimeError(f"TestRail {endpoint}: {error.code} {error.read().decode()[:300]}") from error

    def get_all(self, endpoint, key):
        """Follow `_links.next` (TestRail 6.7+ pages bulk endpoints); older answers are bare lists."""
        out, next_ep = [], endpoint
        while next_ep:
            page = self.get(next_ep)
            if isinstance(page, list):
                return out + page
            out.extend(page.get(key) or [])
            nxt = (page.get("_links") or {}).get("next")
            next_ep = nxt.split("/api/v2/", 1)[1] if nxt else None
        return out


# ----------------------------------------------------------------- defect files

def _expand(text):
    """Case ids in `text`: 'C1301, C1310–C1312' -> {1301, 1310, 1311, 1312}."""
    ids = set()
    for a, b in re.findall(r"C(\d+)\s*[–-]\s*C?(\d+)", text):
        if int(b) - int(a) < 200:
            ids.update(range(int(a), int(b) + 1))
    ids.update(int(c) for c in re.findall(r"C(\d+)", text))
    return ids


def defect_map(folder=HERE):
    """case_id -> [{id, title, file}] from every *DEFECTS*.md in `folder`.

    Two layouts are understood: a summary table whose first cell is the defect id
    and whose row names the cases (| A1 | title | ... | C1301, C1302 |), and a
    '## <id>. Title' heading followed by a '**TestRail cases:** C..' line.
    """
    found = {}

    def add(cases, did, title, name):
        for case in cases:
            entries = found.setdefault(case, [])
            if not any(e["id"] == did and e["file"] == name for e in entries):
                entries.append({"id": did, "title": title.strip(" *"), "file": name})

    for path in sorted(glob.glob(os.path.join(folder, "*DEFECTS*.md"))):
        name = os.path.basename(path)
        heading = None
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
                if len(cells) >= 3 and re.fullmatch(r"[A-Z]{0,3}\d{1,3}", cells[0]):
                    add(_expand(line), cells[0], cells[1], name)
                    continue
                m = re.match(r"#{2,3}\s+([A-Z]{0,3}\d{1,3})\.\s+(.*)", line)
                if m:
                    heading = (m.group(1), m.group(2))
                elif heading and "testrail case" in line.lower():
                    add(_expand(line), heading[0], heading[1], name)
    return found


# ----------------------------------------------------------------- data

JIRA_URL = os.getenv("JIRA_URL", "https://mediafrontier.atlassian.net").rstrip("/")
JIRA_KEY = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
# Lines testrail_upload adds that other report columns already show.
_NOISE = ("Known defect ", "Covered by:", "Filed in Jira:")


def _merge_defects(result_field, from_files):
    """Defects on the TestRail result (e.g. Jira keys) first, then the *DEFECTS*.md entries.

    A Jira key already named in a *DEFECTS*.md entry's title ('[CONST-2337] ...') is shown
    once, on that entry, instead of again on its own.
    """
    out = [{"id": ref.strip(), "title": "", "file": "TestRail result"}
           for ref in str(result_field or "").split(",") if ref.strip()]
    for d in from_files:
        file_ref = d["id"] if any(ch.isalpha() for ch in d["id"]) else f"{d['file'].rsplit('.', 1)[0]}#{d['id']}"
        named = set(JIRA_KEY.findall(d.get("title", "")))
        out = [o for o in out if o["id"] not in (file_ref, d["id"]) and o["id"] not in named]
        out.append(d)
    return out


def _reason(comment, header=None):
    """Why a case did not pass: the 'Failure:' block testrail_upload writes, otherwise the
    comment minus the run-wide header and the lines other columns already show."""
    if not comment:
        return ""
    m = re.search(r"Failure:\s*\n(.*?)(?:\n\s*\n|\Z)", comment, re.S)
    if m:
        text = m.group(1)
    else:
        paras = [p.strip() for p in re.split(r"\n\s*\n", comment) if p.strip()]
        if header and len(paras) > 1 and paras[0] == header:
            paras = paras[1:]
        text = "\n".join(paras)
    lines = [l.strip().lstrip("- ").strip() for l in text.splitlines()]
    return "; ".join(l for l in lines if l and not l.startswith(_NOISE))[:700]


def collect(run_id):
    api = _Api()
    run = api.get(f"get_run/{run_id}")
    project, suite_id = run["project_id"], run["suite_id"]
    suite = api.get(f"get_suite/{suite_id}")
    sections = {s["id"]: s for s in api.get_all(f"get_sections/{project}&suite_id={suite_id}", "sections")}

    def path(section_id):
        parts = []
        while section_id in sections:
            parts.append(sections[section_id]["name"])
            section_id = sections[section_id].get("parent_id")
        return " › ".join(reversed(parts))

    cases = {c["id"]: c for c in api.get_all(f"get_cases/{project}&suite_id={suite_id}", "cases")}
    tests = api.get_all(f"get_tests/{run_id}", "tests")
    # Every result, not just the latest: a later one may only add a Jira key ("Filed in
    # Jira: ...") and must not hide the reason posted before it.
    history = {}
    for res in api.get_all(f"get_results_for_run/{run_id}", "results"):
        history.setdefault(res["test_id"], []).append(res)
    for results in history.values():
        results.sort(key=lambda r: r["id"])
    # The shared first paragraph (testrail_upload's --comment) says nothing about one case.
    firsts = [re.split(r"\n\s*\n", (r.get("comment") or "").strip())[0]
              for results in history.values() for r in results if r.get("comment")]
    header = max(set(firsts), key=firsts.count) if len(firsts) > 1 and firsts.count(
        max(set(firsts), key=firsts.count)) > 1 else None
    defects = defect_map()

    rows = []
    for t in tests:
        case = cases.get(t["case_id"], {})
        results = history.get(t["id"], [])
        reasons = list(dict.fromkeys(filter(None, (_reason(r.get("comment"), header) for r in results))))
        refs = ", ".join(r["defects"] for r in results if r.get("defects"))
        rows.append({
            "case_id": t["case_id"], "title": t["title"], "status_id": t["status_id"],
            "status": STATUS.get(t["status_id"], str(t["status_id"])),
            "section": path(case.get("section_id")),
            "reason": "; ".join(reasons)[:900] if t["status_id"] != PASSED else "",
            "defects": _merge_defects(", ".join(dict.fromkeys(x.strip() for x in refs.split(",") if x.strip())),
                                      defects.get(t["case_id"], []))
            if t["status_id"] != PASSED else [],
            "tested_on": results[-1].get("created_on") if results else None,
        })
    # A sentence every problem case shares ("Automated: 09_... (run 5)") is said once, as
    # the table's note, rather than in every row.
    common = []
    bad = [r for r in rows if r["status_id"] in PROBLEM and r["reason"]]
    if len(bad) >= 3:
        parts = [r["reason"].split("; ") for r in bad]
        common = [p for p in parts[0] if all(p in other for other in parts[1:])]
        for r in bad:
            r["reason"] = "; ".join(p for p in r["reason"].split("; ") if p not in common)
    in_run = {r["case_id"] for r in rows}
    touched = {cases[c]["section_id"] for c in in_run if c in cases}
    not_run = [{"case_id": c["id"], "title": c["title"], "section": path(c["section_id"])}
               for c in cases.values() if c["section_id"] in touched and c["id"] not in in_run]
    return {"run": run, "suite": suite, "rows": rows, "not_run": sorted(not_run, key=lambda r: r["case_id"]),
            "base": api.url, "common_reason": "; ".join(common)}


def _title(d):
    """A defect title as plain text: no markdown, no leading '[KEY]' (the label shows it)."""
    t = re.sub(r"^\[[A-Z][A-Z0-9]+-\d+\]\s*", "", d.get("title", ""))
    return t.replace("**", "").replace("`", "")


def _defect_label(d):
    """'A15 / CONST-2337' when the defect's title names its Jira key, else the id."""
    keys = [k for k in JIRA_KEY.findall(d.get("title", "")) if k != d["id"]]
    return " / ".join([d["id"], *keys])


# ----------------------------------------------------------------- rendering

def _summary(rows):
    """(total, passed, failed, blocked, rate, counts) - rate is over the cases that HAVE a result."""
    count = {}
    for r in rows:
        count[r["status_id"]] = count.get(r["status_id"], 0) + 1
    total = len(rows)
    passed = count.get(PASSED, 0)
    executed = total - count.get(UNTESTED, 0)
    return (total, passed, count.get(FAILED, 0) + count.get(8, 0) + count.get(9, 0), count.get(BLOCKED, 0),
            (100.0 * passed / executed if executed else 0), count)


def _headline(rows):
    total, passed, failed, blocked, rate, count = _summary(rows)
    parts = [f"{failed} failed", f"{blocked} blocked"]
    if count.get(RETEST):
        parts.append(f"{count[RETEST]} {STATUS[RETEST].lower()}")
    if count.get(UNTESTED):
        parts.append(f"{count[UNTESTED]} untested (no result)")
    return f"{passed}/{total} passed ({rate:.0f}% of executed) - " + ", ".join(parts)


def _by_section(rows):
    out = {}
    for r in rows:
        s = out.setdefault(r["section"], {"total": 0, PASSED: 0, FAILED: 0, BLOCKED: 0, RETEST: 0, UNTESTED: 0})
        s["total"] += 1
        key = FAILED if r["status_id"] in (8, 9) else r["status_id"]
        if key in s:
            s[key] += 1
    return out


def _defect_index(rows):
    out = {}
    for r in rows:
        for d in r["defects"]:
            key = (d["file"], d["id"])
            out.setdefault(key, {"defect": d, "cases": []})["cases"].append(r["case_id"])
    return sorted(out.values(), key=lambda e: (e["defect"]["file"], _natural(e["defect"]["id"])))


def _attention_title(bad):
    """'Failed and blocked' only when that is what the list holds, e.g. 'Retest (8)'."""
    names = [STATUS.get(s, str(s)) for s in sorted({r["status_id"] for r in bad}, key=[FAILED, 8, 9, BLOCKED, RETEST].index)]
    return f"{' and '.join(names) if len(names) <= 2 else 'Needs attention'} ({len(bad)})"


def _jira_links(escaped):
    """Turn Jira keys in already-escaped HTML text into links."""
    return JIRA_KEY.sub(lambda m: f'<a href="{JIRA_URL}/browse/{m.group(0)}">{m.group(0)}</a>', escaped)


def _natural(text):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", text)]


def _when(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else ""


def _md(data, context):
    run, rows, base = data["run"], data["rows"], data["base"]
    total, passed, failed, blocked, rate, count = _summary(rows)
    case_url = f"{base}/index.php?/cases/view/"
    lines = [
        f"# TestRail report — {run['name']}",
        "",
        f"**Run:** [R{run['id']}]({run['url']})  ·  **Suite:** {data['suite']['name']} (S{run['suite_id']})"
        f"  ·  **Created:** {_when(run['created_on'])}",
    ]
    if context.get("env"):
        files = f"  ·  **Test files:** {', '.join(context['modules'])}" if context.get("modules") else ""
        lines.append(f"**Environment:** {context['env']}{files}")
    if run.get("description"):
        lines += ["", *[f"> {l}" if l.strip() else ">" for l in run["description"].splitlines()]]
    lines += ["", f"## Result: {_headline(rows)}", "",
              "| Section | Total | Passed | Failed | Blocked | Retest | Untested |", "|---|---:|---:|---:|---:|---:|---:|"]
    for name, s in sorted(_by_section(rows).items()):
        lines.append(f"| {name} | {s['total']} | {s[PASSED]} | {s[FAILED]} | {s[BLOCKED]} | {s[RETEST]} | {s[UNTESTED]} |")
    bad = [r for r in rows if r["status_id"] in PROBLEM]
    if bad:
        lines += ["", f"## {_attention_title(bad)}", ""]
        if data.get("common_reason"):
            lines += [f"All of these: *{data['common_reason']}*", ""]
        lines += ["| Case | Status | Title | Why | Defect |", "|---|---|---|---|---|"]
        for r in sorted(bad, key=lambda r: r["case_id"]):
            d = "; ".join(f"{_defect_label(x)} ({x['file']})" if x["title"] else x["id"] for x in r["defects"]) or "—"
            why = r["reason"].replace("|", "\\|") or "—"
            lines.append(f"| [C{r['case_id']}]({case_url}{r['case_id']}) | {r['status']} | {r['title']} | {why} | {d} |")
    index = _defect_index(rows)
    if index:
        lines += ["", "## Defects hit by this run", ""]
        for e in index:
            d = e["defect"]
            label = f"{_title(d)} — {d['file']}" if d["title"] else d["file"]
            lines.append(f"- **{_defect_label(d)}** {label} — " + ", ".join(f"C{c}" for c in sorted(e["cases"])))
    untested = sorted((r for r in rows if r["status_id"] == UNTESTED), key=lambda r: r["case_id"])
    if untested:
        lines += ["", f"## In the run without a result ({len(untested)})", ""]
        for r in untested:
            lines.append(f"- [C{r['case_id']}]({case_url}{r['case_id']}) {r['title']} — *{r['section']}*")
    if data["not_run"]:
        lines += ["", f"## Not executed by this run ({len(data['not_run'])} cases in the same sections — manual)", ""]
        for r in data["not_run"]:
            lines.append(f"- [C{r['case_id']}]({case_url}{r['case_id']}) {r['title']} — *{r['section']}*")
    lines += ["", f"## Passed ({passed})", ""]
    for r in sorted((r for r in rows if r["status_id"] == PASSED), key=lambda r: r["case_id"]):
        lines.append(f"- [C{r['case_id']}]({case_url}{r['case_id']}) {r['title']}")
    lines += ["", f"_Generated {datetime.datetime.now():%Y-%m-%d %H:%M} by testrail_report.py._", ""]
    return "\n".join(lines)


_CSS = """
:root{--bg:#f7f7f8;--card:#fff;--text:#1c1d21;--muted:#5f6370;--line:#e3e4e8;--pass:#1f8a4c;--fail:#c8372d;
--block:#6b7280;--accent:#2f5fd0;--chip:#eef0f4}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#141518;--card:#1d1f24;--text:#e9eaee;
--muted:#a1a5b0;--line:#30333b;--pass:#3fb872;--fail:#ef6b60;--block:#9aa0ab;--accent:#7da2ff;--chip:#272a31;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#141518;--card:#1d1f24;--text:#e9eaee;--muted:#a1a5b0;--line:#30333b;
--pass:#3fb872;--fail:#ef6b60;--block:#9aa0ab;--accent:#7da2ff;--chip:#272a31;color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);
font:14px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1180px;margin:0 auto;padding-block:24px 48px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:28px 0 10px}
.meta{color:var(--muted);font-size:13px}.meta a{color:var(--accent)}
.desc{margin:10px 0 0;padding:10px 12px;border-left:3px solid var(--accent);background:var(--card);font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin-top:16px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px}
.kpi b{display:block;font-size:26px;line-height:1.2}.kpi span{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.bar{display:flex;height:10px;border-radius:5px;overflow:hidden;margin-top:14px;background:var(--chip)}
.bar i{display:block}.p{background:var(--pass)}.f{background:var(--fail)}.b{background:var(--block)}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.tag{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;white-space:nowrap}
.tag.Passed{color:var(--pass);background:color-mix(in srgb,var(--pass) 14%,transparent)}
.tag.Failed{color:var(--fail);background:color-mix(in srgb,var(--fail) 14%,transparent)}
.tag.Blocked,.tag.Retest,.tag.Untested{color:var(--block);background:var(--chip)}
.why{color:var(--muted);max-width:460px;word-break:break-word}.sec{color:var(--muted);font-size:12px}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
details summary{cursor:pointer;font-weight:600}.scroll{overflow-x:auto}
"""


def _html(data, context, fragment=False, title=None):
    run, rows, base = data["run"], data["rows"], data["base"]
    total, passed, failed, blocked, rate, count = _summary(rows)
    retest, untested_n = count.get(RETEST, 0), count.get(UNTESTED, 0)
    e = html.escape
    case = lambda c: f'<a href="{base}/index.php?/cases/view/{c}">C{c}</a>'  # noqa: E731
    width = lambda n: f"{100.0 * n / total:.2f}%" if total else "0"  # noqa: E731
    meta = [f'<a href="{e(run["url"])}">TestRail run R{run["id"]}</a>',
            f"{e(data['suite']['name'])} (S{run['suite_id']})", f"created {_when(run['created_on'])}"]
    if context.get("env"):
        meta.append(f"env <b>{e(context['env'])}</b>")
    if context.get("modules"):
        meta.append(e(", ".join(context["modules"])))
    page_title = e(title or f"TestRail report R{run['id']}")
    # fragment=True: no document wrapper, for publishing as a claude.ai Artifact page.
    head = (f"<title>{page_title}</title><meta name=\"claude:viewport-fit-sides\" content=\"cover\">"
            f"<style>{_CSS}</style><main>" if fragment else
            f"<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{page_title}</title><style>{_CSS}</style></head><body><main>")
    out = [head,
           f"<h1>{e(run['name'])}</h1><div class=meta>{' · '.join(meta)}</div>",
           (f"<p class=desc>{_jira_links(e(run['description'])).replace(chr(10), '<br>')}</p>"
            if run.get("description") else ""),
           "<section class=card><div class=kpis>",
           f"<div class=kpi><b>{rate:.0f}%</b><span>pass rate (executed)</span></div>",
           f"<div class=kpi><b>{total}</b><span>cases run</span></div>",
           f"<div class=kpi><b style='color:var(--pass)'>{passed}</b><span>passed</span></div>",
           f"<div class=kpi><b style='color:var(--fail)'>{failed}</b><span>failed</span></div>",
           f"<div class=kpi><b>{blocked}</b><span>blocked</span></div>",
           (f"<div class=kpi><b>{retest}</b><span>retest</span></div>" if retest else ""),
           (f"<div class=kpi><b>{untested_n}</b><span>untested (no result)</span></div>" if untested_n else ""),
           f"<div class=kpi><b>{len(data['not_run'])}</b><span>not run (manual)</span></div></div>",
           f"<div class=bar title='{e(_headline(rows))}'>"
           f"<i class=p style='width:{width(passed)}'></i><i class=f style='width:{width(failed)}'></i>"
           f"<i class=b style='width:{width(blocked + retest)}'></i></div>"
           f"<p class=meta style='margin:8px 0 0'>{e(_headline(rows))}</p></section>"]

    out.append("<h2>By section</h2><section class='card scroll'><table><tr><th>Section</th><th class=n>Total</th>"
               "<th class=n>Passed</th><th class=n>Failed</th><th class=n>Blocked</th><th class=n>Retest</th>"
               "<th class=n>Untested</th><th class=n>Pass rate</th></tr>")
    for name, s in sorted(_by_section(rows).items()):
        out.append(f"<tr><td>{e(name)}</td><td class=n>{s['total']}</td><td class=n>{s[PASSED]}</td>"
                   f"<td class=n>{s[FAILED]}</td><td class=n>{s[BLOCKED]}</td><td class=n>{s[RETEST]}</td>"
                   f"<td class=n>{s[UNTESTED]}</td><td class=n>"
                   f"{(100.0 * s[PASSED] / (s['total'] - s[UNTESTED])) if s['total'] > s[UNTESTED] else 0:.0f}%</td></tr>")
    out.append("</table></section>")

    bad = sorted((r for r in rows if r["status_id"] in PROBLEM), key=lambda r: r["case_id"])
    if bad:
        note = (f"<p class=meta style='margin:0 0 8px'>All of these: {_jira_links(e(data['common_reason']))}</p>"
                if data.get("common_reason") else "")
        out.append(f"<h2>{e(_attention_title(bad))}</h2><section class='card scroll'>{note}<table>"
                   "<tr><th>Case</th><th>Status</th><th>Title / section</th><th>Why</th><th>Defect</th></tr>")
        for r in bad:
            d = "<br>".join(_jira_links(f"<b>{e(_defect_label(x))}</b> {e(_title(x))} <span class=sec>({e(x['file'])})</span>"
                                        if x["title"] else f"<b>{e(x['id'])}</b>") for x in r["defects"]) or "—"
            out.append(f"<tr><td>{case(r['case_id'])}</td><td><span class='tag {r['status']}'>{r['status']}</span></td>"
                       f"<td>{e(r['title'])}<div class=sec>{e(r['section'])}</div></td>"
                       f"<td class=why>{_jira_links(e(r['reason'])) or '—'}</td><td>{d}</td></tr>")
        out.append("</table></section>")

    index = _defect_index(rows)
    if index:
        out.append("<h2>Defects hit by this run</h2><section class='card scroll'><table>"
                   "<tr><th>Defect</th><th>Title</th><th>File</th><th>Cases</th></tr>")
        for item in index:
            d = item["defect"]
            out.append(f"<tr><td><b>{_jira_links(e(_defect_label(d)))}</b></td><td>{e(_title(d))}</td>"
                       f"<td class=sec>{e(d['file'])}</td>"
                       f"<td>{', '.join(case(c) for c in sorted(item['cases']))}</td></tr>")
        out.append("</table></section>")

    untested = sorted((r for r in rows if r["status_id"] == UNTESTED), key=lambda r: r["case_id"])
    if untested:
        out.append(f"<h2>In the run without a result</h2><section class=card><details><summary>{len(untested)} "
                   "cases were added to the run but have no result yet</summary><table>"
                   "<tr><th>Case</th><th>Title</th><th>Section</th></tr>")
        for r in untested:
            out.append(f"<tr><td>{case(r['case_id'])}</td><td>{e(r['title'])}</td><td class=sec>{e(r['section'])}</td></tr>")
        out.append("</table></details></section>")
    if data["not_run"]:
        out.append(f"<h2>Not executed by this run</h2><section class=card><details><summary>{len(data['not_run'])} "
                   "cases in the same sections were not run (manual or not automated)</summary><table>"
                   "<tr><th>Case</th><th>Title</th><th>Section</th></tr>")
        for r in data["not_run"]:
            out.append(f"<tr><td>{case(r['case_id'])}</td><td>{e(r['title'])}</td><td class=sec>{e(r['section'])}</td></tr>")
        out.append("</table></details></section>")

    good = sorted((r for r in rows if r["status_id"] == PASSED), key=lambda r: r["case_id"])
    out.append(f"<h2>Passed</h2><section class=card><details><summary>{len(good)} passed cases</summary><table>"
               "<tr><th>Case</th><th>Title</th><th>Section</th></tr>")
    for r in good:
        out.append(f"<tr><td>{case(r['case_id'])}</td><td>{e(r['title'])}</td><td class=sec>{e(r['section'])}</td></tr>")
    out.append("</table></details></section>")
    extra = []
    if context.get("results_file"):
        extra.append(f"results file {e(context['results_file'])}")
    if context.get("html_report"):
        extra.append(f"pytest report {e(context['html_report'])}")
    out.append(f"<p class=meta>Generated {datetime.datetime.now():%Y-%m-%d %H:%M} by testrail_report.py"
               f"{' · ' + ' · '.join(extra) if extra else ''}</p></main>" + ("" if fragment else "</body></html>"))
    return "".join(out)


def build(run_id, out_dir=None, context=None, artifact_title=None):
    """Write the report for TestRail run `run_id`; returns [html_path, md_path].

    With `artifact_title`, also writes `<stem>_artifact.html`: the same page without the
    document wrapper, ready to publish as a shareable claude.ai Artifact under that title.
    """
    context = context or {}
    data = collect(run_id)
    out_dir = out_dir or DEFAULT_OUT
    os.makedirs(out_dir, exist_ok=True)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", data["run"]["name"]).strip("_")[:60]
    stem = os.path.join(out_dir, f"run{run_id}_{slug}")
    with open(stem + ".html", "w", encoding="utf-8") as fh:
        fh.write(_html(data, context))
    with open(stem + ".md", "w", encoding="utf-8") as fh:
        fh.write(_md(data, context))
    paths = [stem + ".html", stem + ".md"]
    if artifact_title:
        with open(stem + "_artifact.html", "w", encoding="utf-8") as fh:
            fh.write(_html(data, context, fragment=True, title=artifact_title))
        paths.append(stem + "_artifact.html")
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_id", type=int)
    parser.add_argument("--out", default=None, help=f"Output folder (default {DEFAULT_OUT})")
    parser.add_argument("--env", default=None, help="Environment label for the header (dev/prod)")
    parser.add_argument("--artifact", metavar="TITLE", default=None,
                        help="Also write <stem>_artifact.html (no document wrapper) to publish as a shareable page")
    args = parser.parse_args()
    context = {"env": args.env} if args.env else {}
    for path in build(args.run_id, args.out, context, artifact_title=args.artifact):
        print(path)


if __name__ == "__main__":
    main()
