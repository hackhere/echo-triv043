"""Encrypt the rows that were stored before ECHO_ENCRYPTION_KEY was set (safe to run again).

    python scripts\\encrypt_existing.py          show what would change
    python scripts\\encrypt_existing.py --apply  encrypt it

Covers documents.source_text, query_runs.question / standalone_question / claims and gaps
(question encrypted, question_key replaced by its keyed hash). Values already encrypted are
skipped. Prints counts only, never content.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core import crypto, db  # noqa: E402
from core.config import get_settings  # noqa: E402
from core.memory import gap_key  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if not crypto.enabled():
        print("ECHO_ENCRYPTION_KEY is not set. Run: python scripts\\make_encryption_key.py")
        return 1
    db.init_pool(get_settings().database_url)
    try:
        docs = db.fetch_all("select id, source_text from documents where source_text not like 'enc:v1:%%'")
        runs = db.fetch_all("select id, question, standalone_question, claims from query_runs"
                            " where question not like 'enc:v1:%%'")
        gaps = db.fetch_all("select question_key, question, count from gaps where question not like 'enc:v1:%%'")
        print(f"plaintext rows: documents {len(docs)}, query_runs {len(runs)}, gaps {len(gaps)}")
        if not args.apply:
            print("Nothing changed. Run again with --apply to encrypt them.")
            return 0
        with db.transaction() as cur:
            for d in docs:
                cur.execute("update documents set source_text = %s where id = %s",
                            (crypto.encrypt(d["source_text"], "documents.source_text"), d["id"]))
            for r in runs:
                claims = r["claims"] if isinstance(r["claims"], list) else []
                cur.execute("update query_runs set question = %s, standalone_question = %s, claims = %s::jsonb where id = %s",
                            (crypto.encrypt(r["question"], "query_runs.question"),
                             crypto.encrypt(r["standalone_question"], "query_runs.standalone_question"),
                             json.dumps(crypto.encrypt(json.dumps(claims), "query_runs.claims")), r["id"]))
            for g in gaps:
                new_key = crypto.blind_index(gap_key(g["question"]), "gaps.question_key")
                cur.execute("""insert into gaps (question_key, question, count, last_asked_at)
                               select %s, %s, count, last_asked_at from gaps where question_key = %s
                               on conflict (question_key) do update set count = gaps.count + excluded.count""",
                            (new_key, crypto.encrypt(g["question"], "gaps.question"), g["question_key"]))
                cur.execute("delete from gaps where question_key = %s", (g["question_key"],))
        print("Encrypted. Plaintext left:",
              {t: db.fetch_one(f"select count(*)::int as n from {t} where {c} not like 'enc:v1:%%'")["n"]
               for t, c in (("documents", "source_text"), ("query_runs", "question"), ("gaps", "question"))})
    finally:
        db.close_pool()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
