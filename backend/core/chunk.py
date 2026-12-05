"""B3 · Split document text into ~500-token chunks for search.

Splits on paragraphs (blank lines) and starts a new chunk at headings where it can.
Oversized paragraphs are split by line, then by sentence, then at spaces.
Every chunk keeps its start/end character offsets into the original text, and
chunk.text == text[start:end] always holds, so search hits can be highlighted exactly.

Locator (shown next to evidence): "p.N" for PDFs, else the heading the chunk sits under,
else "para N".

Status: built.
"""
from __future__ import annotations

import bisect
import re
from collections.abc import Callable
from dataclasses import dataclass

CHARS_PER_TOKEN = 4
_PARAGRAPH = re.compile(r"[^\n]+(?:\n[^\n]+)*")          # runs of non-empty lines
_LINE = re.compile(r"[^\n]+")
_MD_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")
_LABEL_HEADING = re.compile(r"^([A-Z][\w /&()-]{1,40}):$")  # e.g. "Decision:" on its own line
_PLAIN_HEADING = re.compile(r"^[A-Z][A-Za-z0-9 &/()'-]{1,31}$")  # e.g. "Alternatives considered" above its text
_SPLITTERS = (re.compile(r"\n"), re.compile(r"(?<=[.!?])\s+"), re.compile(r"\s+"))


@dataclass
class Chunk:
    index: int
    start: int
    end: int
    text: str
    locator: str | None   # e.g. "p.2", a section heading, or "para 3"


@dataclass
class _Block:
    start: int
    end: int
    para: int                 # 1-based paragraph number
    heading: str | None = None


def _heading_text(line: str, first_of_several: bool = False) -> str | None:
    """Markdown heading, "Label:" line, or (only as the first line of a multi-line paragraph)
    a short title-like line with at most four words and no punctuation at the end."""
    line = line.strip()
    m = _MD_HEADING.match(line) or _LABEL_HEADING.match(line)
    if m:
        return m.group(1).strip()[:60]
    if first_of_several and _PLAIN_HEADING.match(line) and len(line.split()) <= 4:
        return line
    return None


def _trim(text: str, s: int, e: int) -> tuple[int, int]:
    while s < e and text[s].isspace():
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    return s, e


def _split(text: str, s: int, e: int, limit: int) -> list[tuple[int, int]]:
    """Cut text[s:e] into pieces of at most `limit` chars, preferring line, then sentence, then word breaks."""
    if e - s <= limit:
        return [(s, e)]
    span = text[s:e]
    cuts: list[int] = []
    for pattern in _SPLITTERS:
        cuts = [m.end() for m in pattern.finditer(span) if 0 < m.end() < len(span)]
        if cuts:
            break
    if not cuts:  # one unbroken run of characters: hard cut
        return [(i, min(i + limit, e)) for i in range(s, e, limit)]
    pieces, prev = [], 0
    for c in cuts + [len(span)]:
        if c > prev:
            pieces.append((s + prev, s + c))
            prev = c
    packed: list[tuple[int, int]] = []
    cur_s, cur_e = pieces[0]
    for a, b in pieces[1:]:
        if b - cur_s <= limit:
            cur_e = b
        else:
            packed.append((cur_s, cur_e))
            cur_s, cur_e = a, b
    packed.append((cur_s, cur_e))
    out: list[tuple[int, int]] = []
    for a, b in packed:
        out.extend(_split(text, a, b, limit) if b - a > limit else [(a, b)])
    return out


def _blocks(text: str, limit: int) -> list[_Block]:
    blocks: list[_Block] = []
    for para_no, para in enumerate(_PARAGRAPH.finditer(text), start=1):
        body_start = para.start()
        multi_line = "\n" in para.group()
        for n, line in enumerate(_LINE.finditer(para.group())):
            heading = _heading_text(line.group(), first_of_several=(n == 0 and multi_line))
            if heading is None:
                continue
            ls, le = para.start() + line.start(), para.start() + line.end()
            if ls > body_start:
                for a, b in _split(text, body_start, ls, limit):
                    blocks.append(_Block(a, b, para_no))
            blocks.append(_Block(ls, le, para_no, heading))
            body_start = le
        if body_start < para.end():
            for a, b in _split(text, body_start, para.end(), limit):
                blocks.append(_Block(a, b, para_no))
    trimmed = []
    for b in blocks:
        s, e = _trim(text, b.start, b.end)
        if s < e:
            trimmed.append(_Block(s, e, b.para, b.heading))
    return trimmed


def chunk_text(text: str, page_starts: list[int] | None = None, target_tokens: int = 500) -> list[Chunk]:
    target = max(200, target_tokens * CHARS_PER_TOKEN)
    blocks = _blocks(text, target)
    groups: list[list[_Block]] = []
    for b in blocks:
        cur = groups[-1] if groups else None
        size = (cur[-1].end - cur[0].start) if cur else 0
        starts_section = b.heading is not None and size >= target // 4
        if cur is None or starts_section or (b.end - cur[0].start > target and not _only_headings(cur)):
            groups.append([b])
        else:
            cur.append(b)

    chunks: list[Chunk] = []
    heading_at: list[tuple[int, str]] = [(b.start, b.heading) for b in blocks if b.heading]
    heading_pos = [p for p, _ in heading_at]
    for i, g in enumerate(groups):
        s, e = g[0].start, g[-1].end
        chunks.append(Chunk(index=i, start=s, end=e, text=text[s:e], locator=_locator(s, g[0], page_starts, heading_pos, heading_at)))
    return chunks


def locator_finder(text: str, page_starts: list[int] | None = None,
                   target_tokens: int = 500) -> Callable[[int], str | None]:
    """Return a function mapping a character offset to its locator: "p.N" for PDFs, otherwise
    the nearest section heading above it (e.g. "Decision"), otherwise "para N"."""
    if page_starts:
        return lambda offset: f"p.{max(1, bisect.bisect_right(page_starts, offset))}"
    blocks = _blocks(text, max(200, target_tokens * CHARS_PER_TOKEN))
    heads = [(b.start, b.heading) for b in blocks if b.heading]
    head_pos = [p for p, _ in heads]
    block_pos = [b.start for b in blocks]

    def find(offset: int) -> str | None:
        k = bisect.bisect_right(head_pos, offset)
        if k:
            return heads[k - 1][1]
        j = bisect.bisect_right(block_pos, offset)
        return f"para {blocks[j - 1].para}" if j else None
    return find


def _only_headings(group: list[_Block]) -> bool:
    return all(b.heading for b in group)


def _locator(start: int, first: _Block, page_starts: list[int] | None,
             heading_pos: list[int], heading_at: list[tuple[int, str]]) -> str | None:
    if page_starts:
        return f"p.{max(1, bisect.bisect_right(page_starts, start))}"
    k = bisect.bisect_right(heading_pos, start)
    if k:
        return heading_at[k - 1][1]
    return f"para {first.para}"
