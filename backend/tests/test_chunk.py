from core.chunk import CHARS_PER_TOKEN, chunk_text

TARGET = 500 * CHARS_PER_TOKEN


def check_invariants(text, chunks, slack=120):
    prev_end = 0
    for i, c in enumerate(chunks):
        assert c.index == i
        assert c.text == text[c.start:c.end]
        assert c.text == c.text.strip() and c.text
        assert c.start >= prev_end, "chunks must be in order and not overlap"
        assert len(c.text) <= TARGET + slack
        prev_end = c.end
    covered = "".join(c.text for c in chunks)
    assert "".join(text.split()) == "".join(covered.split()), "every non-space character is in some chunk"


def test_short_text_is_one_chunk():
    text = "We chose Postgres.\n\nBilling needs joins."
    chunks = chunk_text(text)
    assert len(chunks) == 1 and chunks[0].start == 0 and chunks[0].end == len(text)
    assert chunks[0].locator == "para 1"
    check_invariants(text, chunks)


def test_long_text_splits_on_paragraphs():
    paras = [f"Paragraph {i}. " + "The team discussed the billing schema and its joins. " * 6 for i in range(40)]
    text = "\n\n".join(paras)
    chunks = chunk_text(text)
    assert len(chunks) > 3
    check_invariants(text, chunks)
    assert all(c.text.startswith("Paragraph") for c in chunks), "cuts fall on paragraph boundaries"


def test_headings_start_sections_and_name_the_locator():
    body = "Some context sentence about the decision process here. " * 12
    text = f"# Context\n{body}\n\n## Decision\nWe chose Postgres.\n{body}\n\nConsequences:\n{body}"
    chunks = chunk_text(text)
    check_invariants(text, chunks)
    assert [c.locator for c in chunks] == ["Context", "Decision", "Consequences"]
    assert chunks[1].text.startswith("## Decision")


def test_plain_section_titles_count_as_headings():
    filler = "This sentence pads the section so it is long enough to stand alone. " * 9
    text = (f"ADR-007: PostgreSQL for billing-linked tracking events\nStatus: Approved\n{filler}\n\n"
            f"Context\n{filler}\n\nAlternatives considered\n{filler}")
    chunks = chunk_text(text, target_tokens=200)
    check_invariants(text, chunks, slack=400)
    assert [c.locator for c in chunks] == ["para 1", "Context", "Alternatives considered"]
    one_liner = chunk_text("Root cause\n\nunknown at this point, still checking.")
    assert one_liner[0].locator == "para 1", "a title alone in its paragraph is not treated as a heading"


def test_pdf_pages_become_locators():
    page1 = "Launch review notes. " * 120
    page2 = "Second page content. " * 120
    text = page1.strip() + "\n\n" + page2.strip()
    chunks = chunk_text(text, page_starts=[0, len(page1.strip()) + 2])
    check_invariants(text, chunks)
    assert chunks[0].locator == "p.1" and chunks[-1].locator == "p.2"


def test_one_huge_paragraph_is_split_by_sentence():
    text = " ".join(f"Sentence number {i} explains a small detail of the incident." for i in range(300))
    chunks = chunk_text(text)
    check_invariants(text, chunks)
    assert len(chunks) > 3
    assert all(c.text.endswith(".") for c in chunks[:-1])


def test_unbroken_run_is_hard_split():
    text = "x" * (TARGET * 3 + 17)
    chunks = chunk_text(text)
    check_invariants(text, chunks, slack=0)
    assert len(chunks) == 4


def test_chat_transcript_lines():
    text = "\n".join(f"Priya: line {i} about the tracking event schema and Postgres." for i in range(200))
    chunks = chunk_text(text)
    check_invariants(text, chunks)
    assert all(c.text.startswith("Priya:") for c in chunks), "cuts fall on speaker turns"


def test_empty_text():
    assert chunk_text("") == []
