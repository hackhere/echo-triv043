"""B10 · Seed or reset the demo memory from data/sample (local command, never an endpoint).

Runs every Kestrel Labs seed document (D01-D10) through the real upload pipeline in
source-date order, so extraction and Echo discovery happen exactly as they would for a user.
Then it records the review the story needs: D06 (30 September) supersedes D05 (15 August),
reviewer "seed script". The live-demo files L1 and L2 are left for the presenter to upload.

    python scripts\\seed.py            add any seed documents that are missing
    python scripts\\seed.py --reset    delete ALL stored documents first (asks you to type RESET)

Running it twice gives the same state: documents already stored are skipped (409 duplicate).
The spending log (llm_calls) is never deleted. Cost: one extraction call per document plus
discovery, about 0.01 credits for the whole seed on the echo-fast stack.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from core import db, ingest, memory  # noqa: E402
from core.config import get_settings  # noqa: E402
from core.errors import EchoError  # noqa: E402

DATA = pathlib.Path(__file__).resolve().parents[2] / "data"


def seed_documents(manifest: dict) -> None:
    seeds = [d for d in manifest["documents"] if d.get("role") == "seed"]
    seeds.sort(key=lambda d: d["source_date"])
    for d in seeds:
        path = DATA / d["file"]
        t0 = time.monotonic()
        try:
            out = ingest.ingest_document(title=d["title"], source_type=d["source_type"], project=d["project"],
                                         source_date=d["source_date"], filename=path.name, data=path.read_bytes())
        except EchoError as exc:
            if exc.code == "duplicate":
                print(f"  {d['id']}: already stored as {exc.details['existing_document_id']}, skipped")
                continue
            raise
        doc = out["document"]
        states = ", ".join(f"{i['type']}/{i['memory_state']}" for i in doc["items"])
        print(f"  {doc['id']}: {len(doc['items'])} items ({states}); {len(out['alerts'])} alerts;"
              f" discovery {doc['discovery_status']}; {time.monotonic() - t0:.0f}s")
        for w in out["warnings"]:
            print(f"      warning: {w}")
        for a in out["alerts"]:
            print(f"      alert {a['id']}: {a['kind']} ({a['strength']}) -> {a['prior']['document_id']} "
                  f"\"{a['prior']['title']}\"{' [review opened]' if a['review_link_id'] else ''}")
        # Reviews happen when their document arrives (D06 confirms the new date in July),
        # so later documents are compared with the right current decision.
        seed_reviews(manifest, new_document_id=d["id"])


def seed_reviews(manifest: dict, new_document_id: str | None = None) -> None:
    for r in manifest.get("seed_reviews", []):
        if new_document_id and r["new"] != new_document_id:
            continue
        link = db.fetch_one(
            """select l.id, l.review_state from links l
                 join items n on n.id = l.src_item_id join items o on o.id = l.dst_item_id
                where n.document_id = %s and o.document_id = %s and l.review_state in ('pending', 'confirmed')
                order by (l.review_state = 'pending') desc, l.created_at limit 1""",
            (r["new"], r["old"]),
        )
        if link is None:
            print(f"  review {r['new']} -> {r['old']}: no link between them yet (check discovery output)")
            continue
        done = db.fetch_one(
            """select l.id from links l join items n on n.id = l.src_item_id join items o on o.id = l.dst_item_id
                where n.document_id = %s and o.document_id = %s and l.relation = 'supersedes'
                  and l.review_state = 'confirmed' limit 1""", (r["new"], r["old"]))
        if done or link["review_state"] == "confirmed":
            print(f"  review {r['new']} -> {r['old']}: already confirmed")
            continue
        try:
            memory.apply_review(link["id"], r["action"], r["reason"], r["reviewer"], None)
            print(f"      review {r['new']} -> {r['old']}: {r['action']} recorded ({link['id']})")
        except EchoError as exc:
            print(f"      review {r['new']} -> {r['old']}: {exc.message}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="delete all stored documents first")
    ap.add_argument("--yes", action="store_true", help="skip the RESET confirmation")
    args = ap.parse_args()
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    db.init_pool(get_settings().database_url)
    try:
        if args.reset:
            n = db.fetch_one("select count(*)::int as n from documents")["n"]
            if n and not args.yes and input(f"Delete all {n} stored documents? Type RESET: ").strip() != "RESET":
                print("Nothing deleted.")
                return 1
            with db.transaction() as cur:
                cur.execute("delete from documents")          # cascades to chunks, items, links, alerts
                cur.execute("delete from query_runs")
                cur.execute("delete from gaps")
            print(f"Deleted {n} documents (the llm_calls spending log is kept).")
        print("Seeding documents in source-date order:")
        seed_documents(manifest)
        print("Seed reviews (any not applied above):")
        seed_reviews(manifest)
        spent = db.fetch_one("select coalesce(sum(cost),0)::float as c, count(*)::int as n from llm_calls")
        print(f"Adaption so far: {spent['n']} calls, {spent['c']:.4f} credits in total.")
    finally:
        db.close_pool()
    return 0


if __name__ == "__main__":
    sys.exit(main())
