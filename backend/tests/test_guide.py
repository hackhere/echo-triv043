"""The built-in Echo user guide: served as a document, shown to the answer step, quotable as evidence."""
from app import schemas
from core import answer, documents, guide


def test_guide_detail_matches_the_contract():
    d = schemas.DocumentDetail(**guide.detail())
    assert d.id == "GUIDE" and d.items == [] and "Writer mode" in d.source_text


def test_get_document_returns_the_guide_without_the_database():
    assert documents.get_document("GUIDE")["title"] == "Echo user guide"


def test_prompt_ends_with_the_full_guide():
    prompt = answer.build_prompt("How does writer mode work?", [], [answer.guide_source()], {}, {})
    assert 'GUIDE "Echo user guide" (how this Echo website works; not company knowledge)' in prompt
    assert "To use the passcode, choose Writer mode in the top bar" in prompt


def test_a_guide_quote_is_valid_evidence_and_a_made_up_one_is_not():
    src = answer.guide_source()
    out = answer.AnswerOut(status="answered", answer="x", claims=[
        answer.ClaimOut(text="Draft Check saves nothing.", evidence=[answer.EvidenceOut(
            source="S1", quote="Draft Check needs writer mode, because each check uses the AI.")]),
        answer.ClaimOut(text="Invented.", evidence=[answer.EvidenceOut(
            source="S1", quote="Writer mode is free for everyone forever.")]),
    ])
    claims = answer._validate(out, [src], {guide.GUIDE_ID: guide.text()})
    assert [c["text"] for c in claims] == ["Draft Check saves nothing."]
    claims, sources = answer._renumber(claims, [src], {})
    assert sources[0]["document_id"] == "GUIDE" and sources[0]["project"] == "Echo"
    schemas.Source(**sources[0])


def test_tidy_answer_keeps_points_and_drops_markdown_and_refs():
    raw = "**PostgreSQL** was chosen (S1).\n\n1. Joins with billing [S2]\n* One transaction\n- Approved 10 April"
    assert answer.tidy_answer(raw) == "PostgreSQL was chosen.\n- Joins with billing\n- One transaction\n- Approved 10 April"


def test_ai_window_cuts_large_text_at_a_line_break():
    from core.extract import AI_TEXT_CHARS, ai_window
    small = "short text"
    assert ai_window(small) == (small, False)
    big = ("line of text\n" * (AI_TEXT_CHARS // 10))
    shown, cut = ai_window(big)
    assert cut and len(shown) <= AI_TEXT_CHARS and big.startswith(shown) and shown.endswith("text")


def test_large_file_text_allowed_but_paste_limited():
    from core.parse import MAX_TEXT_CHARS, ParseError, parse_paste, parse_upload
    text = ("word " * 20 + "\n") * (MAX_TEXT_CHARS // 50)
    assert len(parse_upload("big.txt", text.encode()).text) > MAX_TEXT_CHARS
    try:
        parse_paste(text)
        raise AssertionError("paste over the limit was accepted")
    except ParseError as e:
        assert e.code == "too_large"


def test_forgotten_knowledge_needs_cited_documents():
    from core import answer
    assert answer.forgotten_knowledge([{"document_id": "GUIDE"}]) == []
