"""Put the Supabase database password into backend/.env and test it right away.

    cd backend
    .venv\\Scripts\\activate
    python scripts\\set_db_password.py

You paste the password at a hidden prompt (nothing shows while you paste; press Enter).
Only the password part of the DATABASE_URL line changes. Brackets are removed and symbols are
URL-encoded automatically. The password is never printed.
"""
from __future__ import annotations

import getpass
import pathlib
import re
import sys
from urllib.parse import quote

ENV = pathlib.Path(__file__).resolve().parents[1] / ".env"
LINE = re.compile(rb"^DATABASE_URL=(\w+://[^:@/\s]+:)([^\r\n]*)(@[^@/\s:]+:\d+/[^\s]+)[ \t]*(?=\r?$)", re.M)


def main() -> int:
    if not ENV.exists():
        print("backend/.env not found. Run: copy .env.example .env")
        return 1
    data = ENV.read_bytes()
    m = LINE.search(data)
    if not m:
        print("No DATABASE_URL line in the form postgresql://user:password@host:port/database.")
        print("Paste the Session pooler URI after DATABASE_URL= first, then run this again.")
        return 1

    pw = getpass.getpass("Paste the Supabase DATABASE password (it stays hidden), then press Enter: ").strip()
    if pw.startswith("[") and pw.endswith("]"):
        pw = pw[1:-1]
    if not pw or pw.upper() in {"YOUR-PASSWORD", "YOUR-DATABASE-PASSWORD", "NEWPASSWORD"}:
        print("No password entered; .env not changed.")
        return 1

    new = b"DATABASE_URL=" + m.group(1) + quote(pw, safe="").encode() + m.group(3)
    ENV.write_bytes(data[:m.start()] + new + data[m.end():])
    url = new[len(b"DATABASE_URL="):].decode()
    print("Saved to backend/.env. Testing the connection...")

    import psycopg
    try:
        with psycopg.connect(url, connect_timeout=10) as conn:
            conn.execute("select 1")
    except psycopg.OperationalError as exc:
        msg = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        if "password authentication failed" in msg:
            print("Supabase rejected this password.")
            print("- If you reset it in the last minute or two, wait 2 minutes and run:"
                  "  python scripts\\check_setup.py --no-call")
            print("- Otherwise reset it again (Project Settings -> Database -> Reset database password),"
                  " click the confirm button, and run this script with the new one.")
        else:
            print(f"Connection problem: {msg[:200]}")
        return 1
    print("Connected. The database password works.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
