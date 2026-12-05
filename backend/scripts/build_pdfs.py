"""B10 · Turn data/pdf_sources/*.txt into text-based PDFs in data/sample/ (D03 and D09).

The plan asks for two demo documents as real PDFs, so the upload path for PDFs is exercised.
Standard library only: US Letter, Helvetica 10.5 pt, lines wrapped at about 95 characters,
a new page whenever one fills up. Sources must be Latin-1 (plain ASCII is safest).

    python scripts/build_pdfs.py
"""
from __future__ import annotations

import pathlib
import textwrap

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "pdf_sources"
OUT = ROOT / "data" / "sample"
WRAP = 95
LINES_PER_PAGE = 52


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_pdf(pages: list[list[str]]) -> bytes:
    """A valid PDF with one page per list of lines (an empty list makes a page with no text)."""
    n = len(pages)
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(n))}] /Count {n} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for i, lines in enumerate(pages):
        ops = ""
        if lines:
            ops = "BT /F1 10.5 Tf 64 740 Td 13.5 TL " + " ".join(
                (f"({_esc(line)}) Tj T*" if line else "T*") for line in lines) + " ET"
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>")
        objs.append(f"<< /Length {len(ops.encode('latin-1'))} >>\nstream\n{ops}\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for k, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{k} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def wrap(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        if not raw.strip():
            lines.append("")
            continue
        indent = "  " if raw.lstrip().startswith("- ") else ""
        lines.extend(textwrap.wrap(raw.strip(), WRAP, subsequent_indent=indent,
                                   break_long_words=False, break_on_hyphens=False))
    return lines


def paginate(lines: list[str]) -> list[list[str]]:
    return [lines[i:i + LINES_PER_PAGE] for i in range(0, len(lines), LINES_PER_PAGE)] or [[]]


def main() -> None:
    for src in sorted(SRC.glob("*.txt")):
        text = src.read_text(encoding="utf-8")
        text.encode("latin-1")  # fail loudly on characters Helvetica/WinAnsi cannot show
        target = OUT / (src.stem + ".pdf")
        target.write_bytes(text_pdf(paginate(wrap(text))))
        print(f"{target.relative_to(ROOT)}: {target.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
