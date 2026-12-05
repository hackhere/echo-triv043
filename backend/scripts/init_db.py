"""B1 · Create (or update) the Echo tables in Supabase, and show what is in them.

    python scripts\\init_db.py            create missing tables; existing data is kept
    python scripts\\init_db.py --reset    DELETE all Echo data and recreate empty tables (asks first)

The app also creates missing tables at start-up, so this is mainly for checking and resetting.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from core import db  # noqa: E402
from core.config import get_settings  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reset", action="store_true", help="drop all Echo data first")
    ap.add_argument("--yes", action="store_true", help="do not ask before --reset")
    args = ap.parse_args()
    url = get_settings().database_url
    if args.reset:
        if not args.yes and input("This deletes ALL Echo documents, items, alerts and logs. Type RESET to continue: ") != "RESET":
            print("Cancelled.")
            return 1
        db.reset_schema(url)
        print("Echo tables dropped and recreated.")
    else:
        db.apply_schema(url)
        print("Echo tables are in place.")
    for table, n in db.table_counts(url).items():
        print(f"  echo.{table:<11} {n} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
