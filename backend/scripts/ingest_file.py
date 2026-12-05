"""B4 · Run the real upload pipeline on demo documents from data/manifest.json (spends credits).

    python scripts\\ingest_file.py D04            ingest one document
    python scripts\\ingest_file.py D04 L1 --replace   delete it first if it is already stored

Prints the extracted items with their verified quotes, warnings, timings and what the
Adaption calls cost. Each document is one extraction call (about 0.0003 credits on GLM flash).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from core import db, documents, ingest  # noqa: E402
from core.config import get_settings  # noqa: E402
from core.errors import EchoError  # noqa: E402

DATA = pathlib.Path(__file__).resolve().parents[2] / "data"


def manifest_entry(doc_id: str) -> dict:
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    for d in manifest["documents"]:
        if d["id"] == doc_id and d.get("title"):
            return d
    raise SystemExit(f"{doc_id} is not an uploadable document in data/manifest.json")


def run(doc_id: str, replace: bool) -> None:
    d = manifest_entry(doc_id)
    path = DATA / d["file"]
    if replace and db.fetch_one("select 1 as x from documents where id = %s", (doc_id,)):
        documents.delete_document(doc_id)
        print(f"{doc_id}: deleted the stored copy first")
    try:
        out = ingest.ingest_document(title=d["title"], source_type=d["source_type"], project=d["project"],
                                     source_date=d.get("source_date"), filename=path.name, data=path.read_bytes())
    except EchoError as exc:
        print(f"{doc_id}: {exc.code}: {exc.message} {exc.details or ''}")
        return
    doc = out["document"]
    text = doc["source_text"]
    print(f"\n{doc['id']} - {doc['title']}  [{doc['status']}, discovery {doc['discovery_status']}]")
    print(f"  summary: {doc['summary']}")
    for it in doc["items"]:
        q = it["quote"]
        exact = text[q["start"]:q["end"]] == q["text"]
        print(f"  - {it['id']} {it['type']}/{it['approval_state']}/{it['memory_state']}"
              f"  topic={it['topic_key']}  date={it['effective_date']}")
        print(f"    {it['title']}")
        print(f"    quote @{q['start']}-{q['end']} [{q['locator']}] {'exact' if exact else 'MISMATCH'}: {q['text'][:110]}")
    for w in out["warnings"]:
        print(f"  warning: {w}")
    for r in doc["related"]:
        print(f"  related: {r['link']['relation']}/{r['link']['review_state']} -> {r['other']['id']} {r['other']['title']}")
    cost = db.fetch_one("select count(*)::int as n, coalesce(sum(cost),0)::float as c, coalesce(sum(input_tokens),0)::int as i,"
                        " coalesce(sum(output_tokens),0)::int as o from llm_calls where document_id = %s", (doc_id,))
    print(f"  timings {out['timings_ms']} | Adaption calls logged for this id (all runs): {cost['n']} call(s), {cost['i']}+{cost['o']} tokens, "
          f"{cost['c']:.6f} credits")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--replace", action="store_true", help="delete the stored copy first")
    args = ap.parse_args()
    db.init_pool(get_settings().database_url)
    try:
        for doc_id in args.ids:
            run(doc_id, args.replace)
    finally:
        db.close_pool()
    return 0


if __name__ == "__main__":
    sys.exit(main())
