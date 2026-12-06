"""Create the encryption key for Echo's data at rest and put it in backend/.env.

    cd backend
    .venv\\Scripts\\activate
    python scripts\\make_encryption_key.py

It writes ECHO_ENCRYPTION_KEY=<32 random bytes, base64url> into backend/.env and never prints it.
If the file already has a key it stops: replacing a key would make everything encrypted with the
old one unreadable.

Afterwards:
  1. Back the key up somewhere safe (a password manager). Without it the encrypted document text
     and questions cannot be read, by anyone, ever.
  2. Copy the same value into Render -> Environment -> ECHO_ENCRYPTION_KEY.
  3. Restart the server, then run: python scripts\\encrypt_existing.py
"""
from __future__ import annotations

import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.crypto import new_key  # noqa: E402

ENV = pathlib.Path(__file__).resolve().parents[1] / ".env"
LINE = re.compile(r"^ECHO_ENCRYPTION_KEY=(.*)$", re.M)


def main() -> int:
    if not ENV.exists():
        print("backend/.env not found. Run: copy .env.example .env")
        return 1
    text = ENV.read_text(encoding="utf-8")
    m = LINE.search(text)
    if m and m.group(1).strip():
        print("backend/.env already has ECHO_ENCRYPTION_KEY (length", len(m.group(1).strip()), "). Nothing changed.")
        return 0
    line = f"ECHO_ENCRYPTION_KEY={new_key()}"
    if m:
        text = LINE.sub(line, text, count=1)
    else:
        text = text.rstrip("\n") + "\n\n# Encryption at rest (scripts/make_encryption_key.py). Back it up; never change it.\n" + line + "\n"
    ENV.write_text(text, encoding="utf-8")
    print("ECHO_ENCRYPTION_KEY written to backend/.env (43 characters, not shown).")
    print("Next: back it up in a password manager, add it to Render, restart the server,")
    print("then run: python scripts\\encrypt_existing.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
