"""B9/B11 · End-to-end check of the running API through the demo story (spends a little credit).

    python scripts\\api_check.py                      against http://127.0.0.1:8000
    python scripts\\api_check.py --base https://<render-url>
    python scripts\\api_check.py --keep               leave L1 and L2 in memory afterwards

1. Ask: a rationale question, a follow-up, two launch-date questions (the answer must give
   30 September; 15 August only as the replaced date), and an unanswerable one.
2. Upload L1 (expects a potential solution from D02) and L2 (expects ADR-007 with changed
   assumptions and an opened review).
3. Draft Check C1 (same scope as ADR-007) and C2 (different scope: no conflict).
4. Delete L1 and L2 again so the live demo starts fresh (unless --keep).
The writer passcode is read from the settings and never printed.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time

import httpx

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from core.config import get_settings  # noqa: E402

DATA = pathlib.Path(__file__).resolve().parents[2] / "data"
RESULTS: list[tuple[str, bool, str]] = []
CARDS: list[dict] = []                       # every alert and Draft Check match seen, for the label check
LABEL = re.compile(r"\b[NC]\d{1,2}\b")


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"  [{'ok' if ok else 'FAIL'}] {name}{': ' + detail if detail else ''}")


def manifest() -> dict:
    return {d["id"]: d for d in json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))["documents"]}


def ask(c: httpx.Client, question: str, history: list | None = None) -> dict:
    t0 = time.monotonic()
    r = c.post("/api/ask", json={"question": question, "history": history or []})
    r.raise_for_status()
    out = r.json()
    print(f"\n  Q: {question}  [{out['status']}, {time.monotonic() - t0:.1f}s, searched as: {out['standalone_question']}]")
    for cl in out["claims"]:
        refs = ", ".join(e["ref"] for e in cl["evidence"])
        print(f"     - {cl['text']} ({refs})")
    for s in out["sources"]:
        print(f"     {s['ref']}: {s['document_id']} {s['document_title']} [{s['label']}]")
    for g in out["gaps"]:
        print(f"     gap: {g}")
    return out


def cited_docs(out: dict) -> set[str]:
    return {s["document_id"] for s in out["sources"]}


def _as_history(claim: str) -> bool:
    """A claim that mentions the old 15 August date must say it was replaced, not that it holds."""
    return any(w in claim.lower() for w in ("moved", "original", "earlier", "previous", "superseded", "replaced",
                                            "changed", "was set", "initial", "instead", "from 15 august"))


def upload(c: httpx.Client, doc_id: str, writer: dict) -> dict | None:
    d = manifest()[doc_id]
    path = DATA / d["file"]
    t0 = time.monotonic()
    r = c.post("/api/documents", headers=writer, timeout=180,
               data={"title": d["title"], "source_type": d["source_type"], "project": d["project"],
                     "source_date": d.get("source_date") or ""},
               files={"file": (path.name, path.read_bytes(), "text/plain")})
    if r.status_code == 409:
        print(f"\n  {doc_id} is already stored; deleting it and uploading again")
        c.delete(f"/api/documents/{r.json()['error']['details']['existing_document_id']}", headers=writer)
        return upload(c, doc_id, writer)
    if r.status_code != 201:
        check(f"upload {doc_id}", False, f"{r.status_code} {r.text[:200]}")
        return None
    out = r.json()
    print(f"\n  Uploaded {out['document']['id']} in {time.monotonic() - t0:.1f}s  timings {out['timings_ms']}")
    for a in out["alerts"]:
        changed = [x["assumption"] for x in a["assumptions"] if x["status"] == "changed"]
        print(f"     alert {a['id']}: {a['kind']} ({a['strength']}, scope {a['scope_match']}) -> "
              f"{a['prior']['document_id']} \"{a['prior']['title']}\""
              f"{' [review ' + a['review_link_id'] + ']' if a['review_link_id'] else ''}"
              f"{' changed: ' + '; '.join(changed) if changed else ''}")
        print(f"        why: {a['why_relevant']}")
    for w in out["warnings"]:
        print(f"     warning: {w}")
    return out


def draft(c: httpx.Client, doc_id: str, writer: dict) -> list:
    text = (DATA / manifest()[doc_id]["file"]).read_text(encoding="utf-8")
    r = c.post("/api/echo-check", headers=writer, json={"text": text}, timeout=120)
    r.raise_for_status()
    ms = r.json()["matches"]
    print(f"\n  Draft Check {doc_id}: {len(ms)} match(es)")
    for m in ms:
        print(f"     {m['kind']} ({m['strength']}, scope {m['scope_match']}) -> {m['prior']['document_id']} \"{m['prior']['title']}\"")
        print(f"        why: {m['why_relevant']}")
    return ms


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--keep", action="store_true", help="keep L1 and L2 in memory afterwards")
    args = ap.parse_args()
    writer = {"X-Writer-Passcode": get_settings().writer_passcode}
    with httpx.Client(base_url=args.base.rstrip("/"), timeout=120) as c:
        h = c.get("/api/health").json()
        check("health", h.get("db") == "ok", json.dumps(h))
        stats = c.get("/api/stats").json()
        check("stats", stats["documents"] >= 10, f"{stats['documents']} documents, {stats['items']} items, "
              f"{stats['pending_reviews']} pending reviews")

        print("\nAsk")
        a1 = ask(c, "Why did we choose PostgreSQL for tracking events?")
        check("rationale answered from D04/D03", a1["status"] in ("answered", "partial") and bool(cited_docs(a1) & {"D03", "D04"}))
        a2 = ask(c, "Who was involved in that decision?",
                 [{"role": "user", "content": "Why did we choose PostgreSQL for tracking events?"},
                  {"role": "assistant", "content": " ".join(cl["text"] for cl in a1["claims"])}])
        check("follow-up rewritten and answered", a2["status"] != "not_found" and a2["standalone_question"] != "Who was involved in that decision?")
        a3 = ask(c, "When did Atlas launch?")
        check("launch answered from D07", a3["status"] != "not_found" and "D07" in cited_docs(a3))
        a4 = ask(c, "What is the current Atlas launch date?")
        check("current launch date is 30 September (D06/D07), 15 August only as history",
              bool(cited_docs(a4) & {"D06", "D07"}) and any("30 September" in cl["text"] for cl in a4["claims"])
              and all(_as_history(cl["text"]) for cl in a4["claims"] if "15 August" in cl["text"]))
        a5 = ask(c, "What is Kestrel Labs' parental leave policy?")
        check("unanswerable → not_found", a5["status"] == "not_found" and not a5["claims"])

        print("\nUploads")
        l1 = upload(c, "L1", writer)
        if l1:
            check("L1 surfaces the D02 fix", any(a["prior"]["document_id"] == "D02" and
                                                 a["kind"] in ("potential_solution", "related_lesson") for a in l1["alerts"]))
            check("L1 opens no review", not any(a["review_link_id"] for a in l1["alerts"]))
            CARDS.extend(l1["alerts"])
        l2 = upload(c, "L2", writer)
        if l2:
            CARDS.extend(l2["alerts"])
            d04 = [a for a in l2["alerts"] if a["prior"]["document_id"] == "D04"]
            check("L2 surfaces ADR-007", bool(d04))
            check("L2 opens a review of ADR-007", any(a["review_link_id"] for a in d04))
            check("ADR-007 assumptions marked changed", any(x["status"] == "changed" for a in d04 for x in a["assumptions"]))
            doc = c.get("/api/documents/D04").json()
            check("ADR-007 stays current", doc["items"][0]["memory_state"] == "current")

        print("\nDraft Check")
        c1 = draft(c, "C1", writer)
        check("C1 surfaces ADR-007", any(m["prior"]["document_id"] == "D04" for m in c1))
        c2 = draft(c, "C2", writer)
        check("C2 is not a conflict", not any(m["kind"] == "possible_conflict" and m["scope_match"] == "same" for m in c2))
        CARDS.extend(c1 + c2)
        leaks = [card["why_relevant"] for card in CARDS if LABEL.search(card["why_relevant"] + " " + card["next_check"])]
        check("no prompt labels (N1, C2) in explanations", not leaks, "; ".join(leaks)[:300])

        if not args.keep:
            for doc_id in ("L2", "L1"):
                r = c.delete(f"/api/documents/{doc_id}", headers=writer)
                check(f"delete {doc_id}", r.status_code in (204, 404))
            doc = c.get("/api/documents/D04").json()
            check("ADR-007 current after deletes", doc["items"][0]["memory_state"] == "current")

        usage = c.get("/api/usage").json()
        print(f"\nAdaption so far: {usage['calls']} calls, {usage['cost']:.4f} credits (budget {usage['budget_credits']:g})")
    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
