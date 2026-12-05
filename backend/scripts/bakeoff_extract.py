"""B12 · Compare Adaption models on Echo's extraction task (spends credits; stores no documents).

    python scripts\\bakeoff_extract.py D01 D02 --models glm-5.3-flash qwen3.8-27b gemma-4-31b-it

Runs the real extraction prompt on each demo document with each model, in parallel, and prints
one row per run: time, tokens, cost, items kept, items dropped (quote not found) and whether the
expected subject keys appear. Every call is logged in echo.llm_calls as task "bakeoff-extract".
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from core import db, extract, llm  # noqa: E402
from core.chunk import chunk_text  # noqa: E402
from core.config import get_settings  # noqa: E402
from core.parse import parse_upload  # noqa: E402

DATA = pathlib.Path(__file__).resolve().parents[2] / "data"
DEFAULT_MODELS = ["glm-5.3-flash", "glm-5.2", "qwen3.8-27b", "gemma-4-31b-it", "gemma-4-26b-a4b-it", "deepseek-v4-flash"]


def load(doc_id: str) -> tuple[dict, str, list]:
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    d = next(x for x in manifest["documents"] if x["id"] == doc_id)
    path = DATA / d["file"]
    parsed = parse_upload(path.name, path.read_bytes())
    return d, parsed.text, parsed.page_starts


def run_one(model: str, doc_id: str, timeout_s: float) -> dict:
    d, text, pages = load(doc_id)
    chunks = chunk_text(text, pages or None)
    prompt = extract.build_prompt(text, title=d["title"], source_type=d["source_type"], project=d["project"],
                                  source_date=d.get("source_date"), existing_topics=[])
    before = db.fetch_one("select coalesce(max(id),0) as m from llm_calls")["m"]
    t0 = time.monotonic()
    row = {"model": model, "doc": doc_id}
    try:
        out = llm.generate_json("bakeoff-extract", extract.INSTRUCTIONS, prompt, extract.ExtractionOut,
                                max_output_tokens=extract.MAX_OUTPUT_TOKENS, model=model, timeout_s=timeout_s,
                                document_id=f"bakeoff:{doc_id}")
        items, warnings = extract.clean_items(out.items, text, chunks, pages or None)
        row.update(ok=True, kept=len(items), raw=len(out.items),
                   types=",".join(i["type"] for i in items), topics=",".join(sorted({i["topic_key"] or "-" for i in items})))
    except Exception as exc:
        row.update(ok=False, error=type(exc).__name__ + ": " + str(exc)[:80])
    row["secs"] = round(time.monotonic() - t0, 1)
    usage = db.fetch_one("select count(*)::int as calls, coalesce(sum(output_tokens),0)::int as out_tok,"
                         " coalesce(sum(cost),0)::float as cost from llm_calls where id > %s and model = %s"
                         " and document_id = %s", (before, model, f"bakeoff:{doc_id}"))
    row.update(usage)
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    ap.add_argument("--timeout", type=float, default=120)
    args = ap.parse_args()
    db.init_pool(get_settings().database_url, max_size=8)
    try:
        jobs = [(m, d) for m in args.models for d in args.ids]
        with cf.ThreadPoolExecutor(max_workers=8) as pool:
            rows = list(pool.map(lambda j: run_one(j[0], j[1], args.timeout), jobs))
    finally:
        db.close_pool()
    print(f"{'model':<22}{'doc':<5}{'ok':<4}{'secs':>6}{'calls':>6}{'out_tok':>8}{'cost':>10}  kept/raw  types | topics")
    for r in rows:
        tail = (f"{r['kept']}/{r['raw']}  {r['types']} | {r['topics']}" if r["ok"] else r["error"])
        print(f"{r['model']:<22}{r['doc']:<5}{'yes' if r['ok'] else 'NO':<4}{r['secs']:>6}{r['calls']:>6}"
              f"{r['out_tok']:>8}{r['cost']:>10.5f}  {tail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
