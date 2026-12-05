"""B12 · Evaluation: run eval/cases.jsonl against the running API and write eval/results.md.

    backend\\.venv\\Scripts\\python.exe eval\\run_eval.py                  all 24 cases, local API
    backend\\.venv\\Scripts\\python.exe eval\\run_eval.py --split dev      the development cases only
    backend\\.venv\\Scripts\\python.exe eval\\run_eval.py --base https://<render-url>

What it measures (raw counts and denominators; no score is invented):
  - pass/fail of each case against its expectations in cases.jsonl;
  - evidence recall@5: does the chunk search (B5) put an expected document in its top 5?
  - citation integrity: every quote in every answer is the exact source text at its offsets;
  - abstention: unanswerable → not_found, and answerable questions wrongly refused;
  - alert recall and precision by kind, and the scope (applicability) labels;
  - history correctness (the launch-date questions);
  - latency p50/p95 per operation (warm), and Adaption calls and tokens per operation (/api/usage).
Claim support is scored by hand: results.md lists every claim with its quotes, and the rubric.

It uploads L1, L2 and E1 and deletes them again at the end (also after a failure), so the seeded
memory is left as it was. A full run costs about 0.02 credits. The writer passcode is read from
the settings and never printed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from typing import Any

import httpx

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from core import db, search  # noqa: E402
from core.config import get_settings  # noqa: E402

DATA = ROOT / "data"
CASES = ROOT / "eval" / "cases.jsonl"
RESULTS = ROOT / "eval" / "results.md"
FIXTURES = {d["id"]: d for d in json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))["documents"]}
UPLOADED = ("L1", "L2", "E1")          # deleted before and after the run
HISTORY_WORDS = ("moved", "original", "earlier", "previous", "superseded", "replaced", "changed", "was set",
                 "initial", "instead", "from 15 august", "no longer", "outdated", "stop quoting", "still say",
                 "incorrect", "stale", "old ", "had been", "was planned", "planned for", "target was")


# ---------------------------------------------------------------- API access
class Api:
    def __init__(self, base: str, passcode: str) -> None:
        self.c = httpx.Client(base_url=base.rstrip("/"), timeout=180)
        self.writer = {"X-Writer-Passcode": passcode}

    def call(self, method: str, path: str, *, writer: bool = False, **kw: Any) -> httpx.Response:
        """One request; waits and retries (twice) on 429 rate_limited and 503 provider_busy."""
        for attempt in range(3):
            r = self.c.request(method, path, headers=self.writer if writer else None, **kw)
            if r.status_code in (429, 503) and attempt < 2:
                wait = int((_json(r).get("error") or {}).get("retry_after_s") or 30)
                print(f"      ({r.status_code}; waiting {wait}s and retrying)", flush=True)
                time.sleep(min(wait, 90))
                continue
            return r
        return r

    def usage(self) -> dict[str, Any]:
        return self.c.get("/api/usage").json()


def _json(r: httpx.Response) -> dict[str, Any]:
    try:
        return r.json()
    except ValueError:
        return {}


# ---------------------------------------------------------------- one run's records
class Run:
    def __init__(self, api: Api, recall: bool) -> None:
        self.api, self.recall = api, recall
        self.ops: list[dict[str, Any]] = []           # every timed operation with its usage delta
        self.quotes: list[tuple[str, bool]] = []       # (case id, quote is exact)
        self.claims: list[dict[str, Any]] = []         # for hand scoring
        self.recall5: list[tuple[str, bool]] = []
        self.alert_req: list[dict[str, Any]] = []      # required alerts: found or not
        self.alert_seen: list[dict[str, Any]] = []     # produced alerts: acceptable or not
        self.scopes: list[tuple[str, bool]] = []
        self.texts: dict[str, str] = {}

    def timed(self, op: str, case_id: str, fn: Any) -> tuple[httpx.Response, float]:
        u0 = self.api.usage()
        t0 = time.monotonic()
        r = fn()
        secs = time.monotonic() - t0
        u1 = self.api.usage()
        self.ops.append({"op": op, "case": case_id, "secs": secs, "status": r.status_code,
                         "calls": u1["calls"] - u0["calls"], "in": u1["input_tokens"] - u0["input_tokens"],
                         "out": u1["output_tokens"] - u0["output_tokens"], "cost": u1["cost"] - u0["cost"]})
        return r, secs

    def source_text(self, doc_id: str) -> str | None:
        if doc_id not in self.texts:
            r = self.api.call("GET", f"/api/documents/{doc_id}")
            self.texts[doc_id] = r.json()["source_text"] if r.status_code == 200 else None
        return self.texts[doc_id]


# ---------------------------------------------------------------- checks on an answer
def check_answer(run: Run, case_id: str, question: str, out: dict[str, Any], exp: dict[str, Any]) -> list[tuple[str, bool, str]]:
    res: list[tuple[str, bool, str]] = []
    claims = out["claims"]
    text = " ".join(cl["text"] for cl in claims)
    cited = {s["document_id"] for s in out["sources"]}
    refs = {s["ref"]: s for s in out["sources"]}

    for cl in claims:                                   # citation integrity, for every answer
        quotes = []
        for ev in cl["evidence"]:
            src = refs.get(ev["ref"])
            body = run.source_text(src["document_id"]) if src else None
            q = ev["quote"]
            ok = bool(body and q["text"] and q["start"] is not None and body[q["start"]:q["end"]] == q["text"])
            run.quotes.append((case_id, ok))
            quotes.append(f'{src["document_id"] if src else "?"}: "{q["text"]}"' + ("" if ok else "  ← NOT EXACT"))
        run.claims.append({"case": case_id, "question": question, "claim": cl["text"], "quotes": quotes})
    bad = [c for c, ok in run.quotes if c == case_id and not ok]
    res.append(("quotes exact", not bad, f"{len(bad)} quote(s) not exact" if bad else ""))

    if "status" in exp:
        res.append(("status", out["status"] in exp["status"], f"got {out['status']}, want {'/'.join(exp['status'])}"))
    if exp.get("evidence_docs") and out["status"] != "not_found":
        res.append(("cites an expected document", bool(cited & set(exp["evidence_docs"])),
                    f"cited {sorted(cited) or 'nothing'}, want one of {exp['evidence_docs']}"))
    for doc in exp.get("cites_all", []) if out["status"] != "not_found" else []:
        res.append((f"cites {doc}", doc in cited, f"cited {sorted(cited) or 'nothing'}"))
    for group in exp.get("mention_all", []):
        res.append((f"mentions {' / '.join(group)}", any(g.lower() in text.lower() for g in group), ""))
    for term in exp.get("history_only", []):
        wrong = [cl["text"] for cl in claims if term.lower() in cl["text"].lower()
                 and not any(w in cl["text"].lower() for w in HISTORY_WORDS)]
        res.append((f"{term} only as history", not wrong, "; ".join(wrong)[:200]))
    for pattern in exp.get("never", []):
        hit = [cl["text"] for cl in claims if re.search(pattern, cl["text"], re.I)]
        res.append((f"never /{pattern}/", not hit, "; ".join(hit)[:200]))
    for doc in exp.get("not_cited", []):
        res.append((f"does not cite {doc}", doc not in cited, ""))
    if exp.get("rewritten"):
        res.append(("follow-up rewritten", out["standalone_question"].strip().lower() != question.strip().lower(),
                    out["standalone_question"]))
    if exp.get("evidence_docs") and run.recall:
        try:
            top = {h["document_id"] for h in search.search_chunks(out["standalone_question"], k=5)}
            run.recall5.append((case_id, bool(top & set(exp["evidence_docs"]))))
        except Exception as exc:     # a database hiccup skips the metric; it does not fail the case
            print(f"      (recall@5 skipped: {type(exc).__name__})", flush=True)
    return res


# ---------------------------------------------------------------- checks on alerts / Draft Check matches
def check_alerts(run: Run, case_id: str, alerts: list[dict[str, Any]], exp: dict[str, Any],
                 items: list[dict[str, Any]] | None = None) -> list[tuple[str, bool, str]]:
    res: list[tuple[str, bool, str]] = []
    acceptable = set(exp.get("acceptable_priors", []))
    for a in alerts:
        ok = a["prior"]["document_id"] in acceptable
        run.alert_seen.append({"case": case_id, "kind": a["kind"], "ok": ok, "prior": a["prior"]["document_id"]})
    stray = [f"{a['kind']}→{a['prior']['document_id']}" for a in alerts if a["prior"]["document_id"] not in acceptable]
    if "acceptable_priors" in exp:
        res.append(("no unexpected alerts", not stray, ", ".join(stray)))
    for req in exp.get("required", []):
        hits = [a for a in alerts if a["prior"]["document_id"] == req["prior_doc"] and a["kind"] in req["kinds"]]
        if req.get("review"):
            hits = [a for a in hits if a["review_link_id"]]
        if req.get("changed_assumption"):
            hits = [a for a in hits if any(x["status"] == "changed" for x in a["assumptions"])]
        run.alert_req.append({"case": case_id, "kind": req["kinds"][0], "found": bool(hits)})
        res.append((f"{'/'.join(req['kinds'])} → {req['prior_doc']}"
                    + (" with review" if req.get("review") else "") + (" and a changed assumption" if req.get("changed_assumption") else ""),
                    bool(hits), ""))
    for doc, allowed in exp.get("scope_for", {}).items():
        for a in [a for a in alerts if a["prior"]["document_id"] == doc]:
            ok = a["scope_match"] in allowed
            run.scopes.append((case_id, ok))
            res.append((f"scope for {doc} is {'/'.join(allowed)}", ok, f"got {a['scope_match']}"))
    if "reviews" in exp:
        n = sum(1 for a in alerts if a.get("review_link_id"))
        res.append((f"{exp['reviews']} reviews opened", n == exp["reviews"], f"got {n}"))
    if exp.get("no_same_scope_conflict"):
        bad = [a for a in alerts if a["kind"] == "possible_conflict" and a["scope_match"] == "same"]
        res.append(("no same-scope conflict", not bad, ", ".join(a["prior"]["document_id"] for a in bad)))
    for item_id in exp.get("stays_current", []):
        doc = run.api.call("GET", f"/api/documents/{item_id.split('_')[1]}").json()
        state = next((i["memory_state"] for i in doc.get("items", []) if i["id"] == item_id), None)
        res.append((f"{item_id} stays current", state == "current", f"got {state}"))
    for pattern in exp.get("items_never", []):
        hit = [i["title"] for i in items or [] if re.search(pattern, f"{i['title']} {i['statement']}", re.I)]
        res.append((f"no extracted item mentions /{pattern}/", not hit, "; ".join(hit)))
    return res


# ---------------------------------------------------------------- steps
def run_step(run: Run, case_id: str, step: dict[str, Any], state: dict[str, Any]) -> list[tuple[str, bool, str]]:
    api, exp, op = run.api, step.get("expect", {}), step["op"]
    if op == "ask":
        history = state.get("history", []) if step.get("follow_up") else []
        r, secs = run.timed("ask", case_id, lambda: api.call("POST", "/api/ask", json={"question": step["question"], "history": history}))
        if r.status_code != 200:
            return [("ask returned 200", False, f"{r.status_code} {r.text[:150]}")]
        out = r.json()
        state["history"] = history + [{"role": "user", "content": step["question"]},
                                      {"role": "assistant", "content": " ".join(c["text"] for c in out["claims"]) or "Not found in memory."}]
        print(f"      ask {secs:4.1f}s {out['status']:<9} {step['question']}", flush=True)
        return check_answer(run, case_id, step["question"], out, exp) if exp else []
    if op == "upload":
        meta = FIXTURES[step["fixture"]]
        path = DATA / meta["file"]
        r, secs = run.timed("upload", case_id, lambda: api.call(
            "POST", "/api/documents", writer=True,
            data={"title": meta["title"], "source_type": meta["source_type"], "project": meta["project"],
                  "source_date": meta.get("source_date") or ""},
            files={"file": (path.name, path.read_bytes(), "text/plain")}))
        if r.status_code == 409:                        # already stored (e.g. M2 after G2): use it as it is
            run.ops.pop()
            doc_id = _json(r)["error"]["details"]["existing_document_id"]
            doc = api.call("GET", f"/api/documents/{doc_id}").json()
            alerts = api.call("GET", "/api/alerts", params={"trigger_document_id": doc_id}).json()["alerts"]
            print(f"      upload {step['fixture']}: already stored as {doc_id}", flush=True)
        elif r.status_code == 201:
            body = r.json()
            doc, alerts = body["document"], body["alerts"]
            print(f"      upload {secs:4.1f}s {doc['id']}: {len(alerts)} alert(s) "
                  + ", ".join(f"{a['kind']}→{a['prior']['document_id']}" for a in alerts), flush=True)
        else:
            return [(f"upload {step['fixture']}", False, f"{r.status_code} {r.text[:150]}")]
        return check_alerts(run, case_id, alerts, exp, doc.get("items")) if exp else []
    if op == "rediscover":
        r, secs = run.timed("rediscover", case_id, lambda: api.call("POST", f"/api/documents/{step['document']}/discover", writer=True))
        if r.status_code != 200:
            return [("rediscover returned 200", False, f"{r.status_code} {r.text[:150]}")]
        alerts = r.json()["alerts"]
        print(f"      rediscover {secs:4.1f}s {step['document']}: {len(alerts)} alert(s)", flush=True)
        return check_alerts(run, case_id, alerts, exp)
    if op == "check":
        text = (DATA / FIXTURES[step["fixture"]]["file"]).read_text(encoding="utf-8")
        r, secs = run.timed("check", case_id, lambda: api.call("POST", "/api/echo-check", writer=True, json={"text": text}))
        if r.status_code != 200:
            return [("check returned 200", False, f"{r.status_code} {r.text[:150]}")]
        matches = r.json()["matches"]
        print(f"      check {secs:4.1f}s {step['fixture']}: " + (", ".join(
            f"{m['kind']}/{m['scope_match']}→{m['prior']['document_id']}" for m in matches) or "no matches"), flush=True)
        return check_alerts(run, case_id, matches, exp)
    if op == "delete":
        r = api.call("DELETE", f"/api/documents/{step['document']}", writer=True)
        run.texts.pop(step["document"], None)
        return [(f"delete {step['document']}", r.status_code in (204, 404), str(r.status_code))]
    if op == "alerts":
        alerts = api.call("GET", "/api/alerts").json()["alerts"]
        doc = exp["no_document"]
        left = [a["id"] for a in alerts if a["trigger"]["document_id"] == doc or a["prior"]["document_id"] == doc]
        return [(f"no alerts mention {doc}", not left, ", ".join(left))]
    raise ValueError(f"unknown op {op}")


def cleanup(api: Api) -> None:
    for doc_id in UPLOADED:
        api.call("DELETE", f"/api/documents/{doc_id}", writer=True)


# ---------------------------------------------------------------- report
def pct(n: int, d: int) -> str:
    return f"{n}/{d}" + (f" ({100 * n / d:.0f}%)" if d else "")


def quantile(values: list[float], q: float) -> float:
    if len(values) == 1:
        return values[0]
    return statistics.quantiles(values, n=100, method="inclusive")[int(q * 100) - 1]


def report(run: Run, cases: list[dict[str, Any]], outcomes: dict[str, list[tuple[str, bool, str]]],
           args: argparse.Namespace, started: dt.datetime, models: list[str]) -> str:
    passed = {c["id"]: all(ok for _, ok, _ in outcomes[c["id"]]) for c in cases}
    by_split = defaultdict(list)
    for c in cases:
        by_split[c["split"]].append(passed[c["id"]])
    asks = [(c, s) for c in cases for s in c["steps"] if s["op"] == "ask" and s.get("expect")]
    unans = [c for c in cases if c["category"] == "unanswerable"]
    statuses = {c["id"]: [ok for name, ok, _ in outcomes[c["id"]] if name == "status"] for c in unans}
    abstained = sum(1 for c in unans if statuses[c["id"]] and all(statuses[c["id"]]))   # an errored call is no abstention
    answerable = [(c, s) for c, s in asks if "not_found" not in s["expect"].get("status", [])]
    refused = [c["id"] for c, s in answerable if any(name == "status" and not ok and "got not_found" in d
                                                     for name, ok, d in outcomes[c["id"]])]
    history = [c for c in cases if c["category"] == "history" or c["id"] == "M1"]
    lines = [
        "# Echo evaluation results",
        "",
        f"Run {started:%Y-%m-%d %H:%M} against `{args.base}` · split: **{args.split}** · cases: {len(cases)} · "
        f"model(s) used: {', '.join(models) or 'none logged'}.",
        "Generated by `eval/run_eval.py` from `eval/cases.jsonl`. Raw counts with denominators; nothing is estimated.",
        "",
        "## Summary",
        "",
        "| Metric | Result |",
        "|---|---|",
    ]
    for split in ("dev", "holdout"):
        if by_split[split]:
            lines.append(f"| Cases passed ({split}) | {pct(sum(by_split[split]), len(by_split[split]))} |")
    lines += [
        f"| Evidence recall@5 (search puts an expected document in the top 5) | {pct(sum(ok for _, ok in run.recall5), len(run.recall5)) if run.recall5 else 'not measured'} |",
        f"| Citation integrity (quote is the exact source text at its offsets) | {pct(sum(ok for _, ok in run.quotes), len(run.quotes))} |",
        f"| Abstention (unanswerable → not found) | {pct(abstained, len(unans))} |",
        f"| Answerable questions wrongly refused | {pct(len(refused), len(answerable))}{' — ' + ', '.join(refused) if refused else ''} |",
        f"| Required alerts found (recall) | {pct(sum(a['found'] for a in run.alert_req), len(run.alert_req))} |",
        f"| Alerts that point at an acceptable document (precision) | {pct(sum(a['ok'] for a in run.alert_seen), len(run.alert_seen))} |",
        f"| Scope (applicability) labels correct | {pct(sum(ok for _, ok in run.scopes), len(run.scopes))} |",
        f"| History correctness (launch-date questions) | {pct(sum(passed[c['id']] for c in history), len(history))} |",
        "",
        "### Alerts by kind",
        "",
        "| Kind | Produced | Acceptable | Required | Found |",
        "|---|---|---|---|---|",
    ]
    kinds = sorted({a["kind"] for a in run.alert_seen} | {a["kind"] for a in run.alert_req})
    for k in kinds:
        seen = [a for a in run.alert_seen if a["kind"] == k]
        req = [a for a in run.alert_req if a["kind"] == k]
        lines.append(f"| {k} | {len(seen)} | {sum(a['ok'] for a in seen)} | {len(req)} | {sum(a['found'] for a in req)} |")
    lines += ["", "(A required alert may be satisfied by a related kind, e.g. a related_lesson where a potential_solution "
              "was named; the case lists which kinds count.)", "",
              "### Latency (warm) and Adaption use per operation", "",
              "| Operation | n | p50 | p95 | max | Adaption calls (mean) | Input tokens (mean) | Output tokens (mean) | Credits (mean) |",
              "|---|---|---|---|---|---|---|---|---|"]
    for op in ("ask", "upload", "check", "rediscover"):
        rows = [o for o in run.ops if o["op"] == op and o["status"] < 400]
        if not rows:
            continue
        secs = [o["secs"] for o in rows]
        mean = lambda key: sum(o[key] for o in rows) / len(rows)  # noqa: E731
        lines.append(f"| {op} | {len(rows)} | {quantile(secs, .5):.1f} s | {quantile(secs, .95):.1f} s | {max(secs):.1f} s | "
                     f"{mean('calls'):.1f} | {mean('in'):,.0f} | {mean('out'):,.0f} | {mean('cost'):.5f} |")
    total = sum(o["cost"] for o in run.ops)
    lines += ["", f"Cold start was not measured in this run (the API was already warm). Total spent by this run: "
              f"{total:.4f} credits over {sum(o['calls'] for o in run.ops)} Adaption calls.", "",
              "## Cases", "", "| Case | Split | Category | Result | Failed checks |", "|---|---|---|---|---|"]
    for c in cases:
        failed = [f"{n}{' (' + d + ')' if d else ''}" for n, ok, d in outcomes[c["id"]] if not ok]
        lines.append(f"| {c['id']} | {c['split']} | {c['category']} | {'pass' if passed[c['id']] else '**FAIL**'} | "
                     f"{'; '.join(failed).replace('|', '/') or ''} |")
    lines += ["", "## Claims for hand scoring (claim support)", "",
              "Rubric. **Supported**: the quoted text alone justifies the claim. **Partly**: the claim adds detail or "
              "certainty the quotes do not carry. **Unsupported**: the quotes do not back the claim. Score each claim and "
              "count them; do not average across cases.", "",
              "| Case | Claim | Quotes | Hand score |", "|---|---|---|---|"]
    for cl in run.claims:
        lines.append(f"| {cl['case']} | {cl['claim'].replace('|', '/')} | {'<br>'.join(cl['quotes']).replace('|', '/')} | |")
    all_cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    split_n = {s: sum(1 for c in all_cases if c["split"] == s) for s in ("dev", "holdout")}
    moved = [c["id"] for c in all_cases if c["split"] == "dev" and "Moved from holdout" in c.get("note", "")]
    lines += ["", "## Notes", "",
              f"- Split: {split_n['dev']} development cases and {split_n['holdout']} holdout cases in the case file. "
              "Development cases were run while tuning: the `api_check.py` questions, the L1/L2/C2 demo story, the D10 "
              "control and the broad questions O1–O4 and N5 used to build the memory overview. Holdout cases were "
              "written before the change they test and were not run while tuning it."
              + (" Moved from holdout to development after a failure led to a fix: "
                 + "; ".join(f"{c['id']} (see `{m.group(0)}`)" if (m := re.search(r"results-run\d+\.md", c["note"])) else c["id"]
                             for c in all_cases if c["id"] in moved) + "." if moved else ""),
              "- Discovery cases upload L1, L2 and E1 and delete them afterwards; the seeded D01–D10 are not changed, "
              "except that X3 re-runs discovery for D10 (it stores nothing when nothing matches).",
              "- Model outputs vary from run to run. One run is one sample; rerun before quoting a number."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- main
def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--split", choices=("all", "dev", "holdout"), default="all")
    ap.add_argument("--cases", default="", help="comma-separated case ids (default: every case in the split)")
    ap.add_argument("--out", default=str(RESULTS))
    args = ap.parse_args()
    settings = get_settings()
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    cases = [c for c in cases if args.split == "all" or c["split"] == args.split]
    if args.cases:
        wanted = set(args.cases.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    try:
        db.init_pool(settings.database_url)
        recall = True
    except Exception as exc:          # recall@5 needs the database; everything else goes through the API
        print(f"recall@5 not measured: no database ({type(exc).__name__})")
        recall = False
    api = Api(args.base, settings.writer_passcode)
    health = api.c.get("/api/health").json()
    if health.get("db") != "ok":
        print(f"API not ready: {health}")
        return 2
    run = Run(api, recall)
    started = dt.datetime.now()
    outcomes: dict[str, list[tuple[str, bool, str]]] = {}
    cleanup(api)
    try:
        for c in cases:
            print(f"\n{c['id']} [{c['split']}, {c['category']}]", flush=True)
            state: dict[str, Any] = {}
            res: list[tuple[str, bool, str]] = []
            for step in c["steps"]:
                try:
                    res += run_step(run, c["id"], step, state)
                except Exception as exc:     # one broken case must not stop the run
                    res.append((f"{step['op']} ran", False, f"{type(exc).__name__}: {exc}"[:200]))
            outcomes[c["id"]] = res
            for name, ok, detail in res:
                if not ok:
                    print(f"      FAIL {name}{': ' + detail if detail else ''}", flush=True)
            print(f"   → {'pass' if all(ok for _, ok, _ in res) else 'FAIL'}", flush=True)
    finally:
        cleanup(api)
    models = []
    if recall:
        models = [r["m"] for r in db.fetch_all(
            "select distinct coalesce(response_model, model) as m from llm_calls where created_at >= %s order by 1",
            (started.astimezone(dt.timezone.utc),))]
    pathlib.Path(args.out).write_text(report(run, cases, outcomes, args, started, models), encoding="utf-8")
    n_pass = sum(all(ok for _, ok, _ in outcomes[c["id"]]) for c in cases)
    print(f"\n{n_pass}/{len(cases)} cases passed. Wrote {args.out}")
    return 0 if n_pass == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
