"""B4 · Extraction checks without a model or a database: the model's reply is faked."""
import pathlib

import pytest

from core import extract, ingest, llm
from core.chunk import chunk_text, locator_finder
from core.extract import ExtractedItem, ExtractionOut, clean_items, topic_slug
from core.parse import parse_upload

DATA = pathlib.Path(__file__).resolve().parents[2] / "data"
D04 = DATA / "sample" / "D04-adr-007-postgresql.md"
DECISION_QUOTE = "We will store billing-linked tracking events in PostgreSQL, using monthly table partitioning."


def d04():
    text = parse_upload(D04.name, D04.read_bytes()).text
    return text, chunk_text(text)


def item(**kw):
    base = dict(type="decision", title="Use PostgreSQL", statement="Tracking events go to PostgreSQL.",
                evidence_quote=DECISION_QUOTE, approval_state="approved")
    return ExtractedItem(**{**base, **kw})


def test_quote_offsets_and_locator_match_the_contract_example():
    text, chunks = d04()
    items, warnings = clean_items([item(topic_key="Event store / database", people=["Lena Fischer", "lena fischer"])],
                                  text, chunks)
    assert warnings == []
    (it,) = items
    assert text[it["quote_start"]:it["quote_end"]] == DECISION_QUOTE
    assert (it["quote_start"], it["quote_end"], it["quote_locator"]) == (417, 510, "Decision")  # document.D04.json
    assert it["topic_key"] == "event-store-database"
    assert it["people"] == ["Lena Fischer"]
    assert it["chunk_index"] is not None


def test_items_without_a_real_quote_or_type_are_dropped_and_reported():
    text, chunks = d04()
    raw = [item(), item(evidence_quote="We will use MongoDB for everything."), item(evidence_quote="x"),
           item(type="vibe"), item(type="Project Update", evidence_quote="Revisit if billing joins or transactional requirements change.")]
    items, warnings = clean_items(raw, text, chunks)
    assert [i["type"] for i in items] == ["decision", "project_update"]
    assert "2 extracted items dropped: quote not found in source" in warnings
    assert "1 extracted item dropped: unknown type or empty text" in warnings


def test_bad_dates_and_states_are_not_guessed():
    text, chunks = d04()
    (it,) = clean_items([item(effective_date="April 10th", approval_state="signed off")], text, chunks)[0]
    assert it["effective_date"] is None and it["approval_state"] == "unknown"
    (it,) = clean_items([item(effective_date="2026-04-10")], text, chunks)[0]
    assert it["effective_date"] == "2026-04-10"


def test_same_quote_twice_is_kept_once():
    text, chunks = d04()
    items, _ = clean_items([item(), item(title="Duplicate")], text, chunks)
    assert len(items) == 1


def test_topic_slug():
    assert topic_slug("Atlas launch date") == "atlas-launch-date"
    assert topic_slug("  --  ") is None and topic_slug(None) is None
    assert len(topic_slug("x" * 200)) == 60


def test_locator_uses_pages_for_pdfs():
    find = locator_finder("a" * 300, [0, 100, 200])
    assert [find(0), find(150), find(250)] == ["p.1", "p.2", "p.3"]


def test_prompt_lists_existing_topics_and_fences_the_document():
    p = extract.build_prompt("Body text", title="T", source_type="adr", project="Platform", source_date=None,
                             existing_topics=[("event-store-database", "Use PostgreSQL", "Platform", "billing events"),
                                              ("atlas-launch-date", "Launch on 15 August")])
    assert '- event-store-database: "Use PostgreSQL" (Platform; scope: billing events)' in p
    assert '- atlas-launch-date: "Launch on 15 August"\n' in p
    assert "Source date: unknown" in p and "<<<\nBody text\n>>>" in p


def test_extract_items_with_a_faked_model(monkeypatch):
    text, chunks = d04()
    seen = {}

    def fake_generate_json(task, instructions, prompt, model_cls, **kw):
        seen.update(task=task, instructions=instructions, prompt=prompt, **kw)
        return ExtractionOut(summary="  Approves   PostgreSQL. ", items=[item(keywords="  event store database ")])

    monkeypatch.setattr(llm, "generate_json", fake_generate_json)
    out = extract.extract_items(text, chunks, title="ADR-007", source_type="adr", project="Platform",
                                source_date="2026-04-10", existing_topics=[], document_id="D04")
    assert out.summary == "Approves PostgreSQL."
    assert len(out.items) == 1 and out.warnings == []
    assert seen["task"] == "extract" and seen["document_id"] == "D04"
    assert "untrusted data" in seen["instructions"]
    # keywords: a lone string becomes a list (lenient), then trimmed and joined for the search vector
    assert out.items[0]["keywords"] == "event store database"
    assert "- keywords:" in seen["instructions"]


def test_keywords_are_deduplicated_clipped_and_capped():
    text, chunks = d04()
    words = ["PgBouncer", "pgbouncer", "x" * 100] + [f"term {n}" for n in range(10)]
    items, _ = clean_items([item(keywords=words)], text, chunks)
    kept = items[0]["keywords"].split("; ")
    assert kept[0] == "PgBouncer" and "pgbouncer" not in kept, "case-insensitive duplicates go"
    assert len(kept) == 8 and all(len(k) <= 60 for k in kept)
    (bare,) = clean_items([item()], text, chunks)[0]
    assert bare["keywords"] == "", "no keywords is an empty string (the column is not null)"


def test_no_items_gives_a_warning(monkeypatch):
    text, chunks = d04()
    monkeypatch.setattr(llm, "generate_json", lambda *a, **k: ExtractionOut(summary="Nothing.", items=[]))
    out = extract.extract_items(text, chunks, title="t", source_type="note", project="p", source_date=None,
                                existing_topics=[])
    assert out.items == [] and "No decisions" in out.warnings[0]


def test_fixture_ids_cover_the_demo_documents():
    ids = set(ingest.fixture_ids().values())
    assert {"D01", "D04", "D09", "L1", "L2", "E1"} <= ids
    assert not ids & {"C1", "C2"}, "Draft Check texts are never uploaded, so they get no fixture id"
    text = parse_upload(D04.name, D04.read_bytes()).text
    assert ingest.fixture_ids()[ingest.content_hash(text)] == "D04"


@pytest.mark.parametrize("kw, message", [
    (dict(title=" "), "title is required"),
    (dict(source_type="memo"), "source_type must be one of"),
    (dict(project=""), "project is required"),
    (dict(source_date="10/04/2026"), "YYYY-MM-DD"),
])
def test_upload_fields_are_validated(kw, message):
    from core.errors import EchoError
    args = dict(title="T", source_type="note", project="Atlas", source_date=None, text="Some pasted text here.")
    with pytest.raises(EchoError, match=message):
        ingest.ingest_document(**{**args, **kw})


def test_file_and_text_together_are_rejected():
    from core.errors import EchoError
    with pytest.raises(EchoError, match="not both"):
        ingest.ingest_document(title="T", source_type="note", project="A", text="hello there", filename="a.txt", data=b"x")
    with pytest.raises(EchoError, match="paste some text"):
        ingest.ingest_document(title="T", source_type="note", project="A", text="  ")
