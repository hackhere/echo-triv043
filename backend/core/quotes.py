"""B3 · Find a model-supplied quote in the source text.

The model is asked for exact quotes. This module checks each one really is in the source:
first by exact match, then allowing differences in whitespace, letter case, curly vs straight
quote marks, dash styles, list markers at the start of a line ("- ", "* ", "2. ", "## "), so a
quote may run across consecutive bullet points, and quote marks wrapped around the whole quote. An ellipsis ("...")
inside a quote is allowed: each part must appear in order, close together.

A quote that is not found returns None, and the item or claim that relied on it is dropped.
Offsets always point into the original source, so the UI can highlight the real text.

Status: built.
"""
from __future__ import annotations

import re

MIN_QUOTE_CHARS = 12      # shorter quotes match too easily to count as evidence
MIN_PART_CHARS = 4        # each part around an ellipsis
MAX_ELLIPSIS_GAP = 400    # chars allowed between ellipsis parts in the source

_CHAR_MAP = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
    "…": "...", " ": " ",
}
_EDGE = " .,;:!?\"'"
_LIST_MARKER = re.compile(r"(?m)^[ \t]*(?:[-*+•>]|#{1,6}|\d{1,2}[.)])[ \t]+")


def _normalize(text: str) -> tuple[str, list[int]]:
    """Normalized text plus, for each normalized char, the index of the source char it came from."""
    out: list[str] = []
    where: list[int] = []
    pending_space = False
    markers = {i for m in _LIST_MARKER.finditer(text) for i in range(m.start(), m.end())}
    for i, ch in enumerate(text):
        rep = " " if i in markers else _CHAR_MAP.get(ch, ch)
        if rep.isspace():
            pending_space = bool(out)
            continue
        if pending_space:
            out.append(" ")
            where.append(i - 1)
            pending_space = False
        for c in rep.lower():
            out.append(c)
            where.append(i)
    return "".join(out), where


def _span(where: list[int], j: int, length: int) -> tuple[int, int]:
    return where[j], where[j + length - 1] + 1


def locate(quote: str, source: str) -> tuple[int, int] | None:
    """Return (start, end) offsets of `quote` in `source`, or None if it is not there."""
    if not quote or not source:
        return None
    q = quote.strip()
    if len(q) >= MIN_QUOTE_CHARS:
        i = source.find(q)
        if i >= 0:
            return i, i + len(q)

    norm_source, where = _normalize(source)
    norm_quote, _ = _normalize(q)
    parts = [p.strip(_EDGE) for p in norm_quote.split("...")]
    parts = [p for p in parts if p]
    if not parts or sum(len(p) for p in parts) < MIN_QUOTE_CHARS:
        return None

    if len(parts) == 1:
        j = norm_source.find(parts[0])
        return _span(where, j, len(parts[0])) if j >= 0 else None

    if any(len(p) < MIN_PART_CHARS for p in parts):
        return None
    j = norm_source.find(parts[0])
    while j >= 0:
        end = j + len(parts[0])
        for part in parts[1:]:
            k = norm_source.find(part, end)
            if k < 0 or k - end > MAX_ELLIPSIS_GAP:
                break
            end = k + len(part)
        else:
            return where[j], where[end - 1] + 1
        j = norm_source.find(parts[0], j + 1)
    return None


def locate_within(quote: str, source: str, start: int, end: int) -> tuple[int, int] | None:
    """Like locate(), but the quote must sit inside source[start:end] (e.g. the cited chunk)."""
    found = locate(quote, source[start:end])
    return (found[0] + start, found[1] + start) if found else None
