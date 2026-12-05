"""Check that backend/.env is filled in and that Supabase and Adaption both answer.

    cd backend
    .venv\\Scripts\\activate
    python scripts\\check_setup.py            # includes one tiny Adaption call (a fraction of a credit)
    python scripts\\check_setup.py --no-call  # only lists your stacks, no model call

Prints which settings are set (never their values), the database version, your Adaption
inference stacks with the exact name to put in ADAPTION_MODEL, and, unless --no-call is given,
one short test reply with its token count and cost.
"""
from __future__ import annotations

import argparse
import os
import pathlib
import sys

ENV_FILE = pathlib.Path(__file__).resolve().parents[1] / ".env"
REQUIRED = ["ADAPTION_API_KEY", "ADAPTION_MODEL", "DATABASE_URL", "WRITER_PASSCODE", "CORS_ORIGINS"]


def line(ok: bool | None, label: str, detail: str = "") -> None:
    tag = {True: "  OK  ", False: " FAIL ", None: " WARN "}[ok]
    print(f"[{tag}] {label}" + (f": {detail}" if detail else ""))


def check_env() -> bool:
    print("\n1. Settings in backend/.env")
    if not ENV_FILE.exists():
        line(False, ".env file", "not found. Run: copy .env.example .env   (inside the backend folder)")
        return False
    from dotenv import load_dotenv
    load_dotenv(ENV_FILE)
    ok = True
    for name in REQUIRED:
        value = os.environ.get(name, "").strip()
        line(bool(value), name, f"set ({len(value)} characters)" if value else "empty")
        ok = ok and bool(value)
    return ok


def check_db() -> bool:
    print("\n2. Supabase database")
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        line(False, "DATABASE_URL", "empty, skipped")
        return False
    if "[YOUR-PASSWORD]" in url:
        line(False, "DATABASE_URL", "still contains [YOUR-PASSWORD]; put your database password there")
        return False
    import psycopg
    try:
        with psycopg.connect(url, connect_timeout=10) as conn:
            version = conn.execute("select split_part(version(), ' ', 2)").fetchone()[0]
            trgm = conn.execute("select 1 from pg_available_extensions where name = 'pg_trgm'").fetchone()
        line(True, "connected", f"Postgres {version}")
        line(bool(trgm), "pg_trgm extension", "available" if trgm else "not available")
        return True
    except Exception as exc:  # message names the problem (host, password, timeout), not the URL
        line(False, "connect", f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}")
        print("        Tips: use the Session pooler URI; if your password has symbols like @ # / : "
              "either change it to letters and numbers or URL-encode them.")
        return False


def check_adaption(make_call: bool) -> bool:
    print("\n3. Adaption")
    if not os.environ.get("ADAPTION_API_KEY", "").strip():
        line(False, "ADAPTION_API_KEY", "empty, skipped")
        return False
    from adaption import Adaption
    client = Adaption()  # reads ADAPTION_API_KEY from the environment
    wanted = os.environ.get("ADAPTION_MODEL", "").strip()
    try:
        stacks = list(client.stacks.list())
    except Exception as exc:
        line(False, "list stacks", f"{type(exc).__name__}: {str(exc)[:200]}")
        print("        Check that the key was copied completely and belongs to the organization with your stack.")
        return False
    line(True, "API key accepted", f"{len(stacks)} inference stack(s) in this organization")
    ids = set()
    for s in stacks:
        ids.update({s.api_model_id, s.name})
        print(f"        - {s.name}: call it as \"{s.api_model_id}\"  | status {s.status} | model {s.model} | "
              f"memory {'on' if s.agentic_memory else 'off'} | self-improvement {'on' if s.self_improvement else 'off'} | "
              f"tools {len(s.tools)}")
    if wanted.startswith("stack") and wanted not in ids:
        line(False, "ADAPTION_MODEL", f"\"{wanted}\" is not one of the names above; copy the right one into .env")
        return False
    if not make_call:
        line(None, "test call", "skipped (--no-call)")
        return True
    try:
        r = client.responses.create(
            model=wanted,
            input="Reply with exactly one word: ready",
            max_output_tokens=64,
            agentic_memory=False,
            self_improvement=False,
            store=False,
            timeout=60,
        )
    except Exception as exc:
        line(False, "test call", f"{type(exc).__name__}: {str(exc)[:200]}")
        return False
    u = r.usage
    cost = f"{u.cost:.6f}" if u and u.cost is not None else "not reported"
    line(True, "test call", f"model {r.model} replied {r.output_text.strip()[:40]!r}")
    print(f"        tokens in/out: {u.input_tokens if u else '?'}/{u.output_tokens if u else '?'} | cost: {cost}")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="Check Echo backend setup.")
    ap.add_argument("--no-call", action="store_true", help="do not make the test model call")
    args = ap.parse_args()
    try:
        import dotenv, psycopg, adaption  # noqa: F401
    except ImportError as exc:
        print(f"Missing package ({exc.name}). Activate the venv and run: python -m pip install -r requirements.txt")
        return 1
    results = [check_env(), check_db(), check_adaption(not args.no_call)]
    print("\nAll good. Tell Claude: setup done." if all(results) else "\nFix the FAIL lines above, then run this again.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
