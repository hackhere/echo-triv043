"""B6 · Ask: the memory overview and the evidence checks, without a database or a model."""
from core import answer

DOC = ("Atlas roadmap meeting - May\nMeeting notes | Project: Atlas | 6 May 2026\n\n"
       "Attendees: Daniel Brooks (Atlas product lead), Priya Raman (Payments lead)\n\n"
       "Decisions\n- Target launch date for Atlas is 15 August.\n- Offline mode moves to after launch.\n")
ITEM = {"id": "it_D05_1", "chunk_id": "ch_D05_1", "type": "decision", "title": "Set Atlas target launch date to 15 August",
        "approval_state": "approved", "memory_state": "superseded", "quote_text": "Target launch date for Atlas is 15 August.",
        "quote_start": DOC.index("Target"), "quote_end": DOC.index("Target") + 42,
        "replaced_by": {"title": "Move Atlas launch target to 30 September", "document_id": "D06", "at": "2026-07-08"}}
ROW = {"id": "D05", "title": "Atlas roadmap meeting - May", "source_type": "meeting", "project": "Atlas",
       "source_date": "2026-05-06", "summary": "Meeting notes on the Atlas launch plan.\n", "source_text": DOC, "items": [ITEM]}
PASSAGE = {"chunk_id": "ch_D05_2", "document_id": "D05", "document_title": ROW["title"], "source_type": "meeting",
           "project": "Atlas", "source_date": "2026-05-06", "locator": "Decisions",
           "text": DOC[DOC.index("Decisions"):], "start_offset": DOC.index("Decisions"), "end_offset": len(DOC)}


def out(*claims, status="answered"):
    return answer.AnswerOut(status=status, claims=[{"text": t, "evidence": [{"source": s, "quote": q} for s, q in ev]}
                                                   for t, ev in claims])


def test_opening_is_the_first_three_non_empty_lines_as_an_exact_prefix():
    op = answer.opening(DOC)
    assert op == DOC[:len(op)] and op.endswith("Priya Raman (Payments lead)")
    assert answer.opening("One line only") == "One line only"
    assert len(answer.opening("x" * 1000)) == answer.OPENING_CHARS


def test_an_overview_document_accepts_a_quote_from_anywhere_in_it():
    ov = answer.overview_source(ROW)
    claims = answer._validate(out(("Atlas was to launch on 15 August.", [("S2", "Offline mode moves to after launch.")])),
                              [PASSAGE, ov], {"D05": DOC})
    q = claims[0]["evidence"][0]["quote"]
    assert DOC[q["start"]:q["end"]] == "Offline mode moves to after launch."


def test_a_passage_only_accepts_quotes_from_its_own_text_and_summaries_never_count():
    ov = answer.overview_source(ROW)
    bad = out(("A meeting was held.", [("S1", "Atlas roadmap meeting - May")]),        # in the document, not in S1
              ("It planned the launch.", [("S2", "Meeting notes on the Atlas launch plan.")]))  # the summary
    assert answer._validate(bad, [PASSAGE, ov], {"D05": DOC}) == []


def test_prompt_markers_copied_into_a_quote_are_ignored_but_the_text_must_still_match():
    ov = answer.overview_source(ROW, full=True)
    good = out(("Offline mode came later.", [("S1", "<<<Offline mode moves to after launch.>>>")]))
    q = answer._validate(good, [ov], {"D05": DOC})[0]["evidence"][0]["quote"]
    assert DOC[q["start"]:q["end"]] == "Offline mode moves to after launch."
    bad = out(("Offline mode was cancelled.", [("S1", "<<<Offline mode is cancelled.>>>")]))
    assert answer._validate(bad, [ov], {"D05": DOC}) == []


def test_source_refs_written_into_a_claim_are_removed():
    ov = answer.overview_source(ROW)
    claims = answer._validate(out(("The May meeting (S1) set 15 August [S1, S2].", [("S1", "Target launch date for Atlas is 15 August.")])),
                              [PASSAGE, ov], {"D05": DOC})
    assert claims[0]["text"] == "The May meeting set 15 August."


def test_a_whole_document_is_labelled_only_by_the_items_it_cites():
    assert answer.chunk_label([ITEM], [(0, 27)], whole_document=True) is None         # only the title line
    assert answer.chunk_label([ITEM], [(ITEM["quote_start"], ITEM["quote_end"])], whole_document=True) == "superseded"
    assert answer.chunk_label([ITEM], [(0, 27)]) == "superseded"                       # a passage falls back to its items


def test_prompt_lists_every_document_with_opening_items_and_their_status():
    items, replaced = answer.index_items([ROW])
    ov = answer.overview_source(ROW)
    prompt = answer.build_prompt("What meetings do we have notes from?", [PASSAGE], [ov], items, replaced)
    assert "S1: D05" in prompt and "S2: D05" in prompt and "Memory overview" in prompt
    assert answer.opening(DOC) in prompt
    assert "summary (to find your way only, never quote it): Meeting notes on the Atlas launch plan." in prompt
    assert "quote: <<<Target launch date for Atlas is 15 August.>>>" in prompt
    assert "SUPERSEDED on 2026-07-08 by D06" in prompt
    assert "Passages found by search: none." in answer.build_prompt("Who is Priya?", [], [ov], items, replaced)


def test_small_memory_is_read_in_full_without_duplicate_passages():
    items, replaced = answer.index_items([ROW])
    ov = answer.overview_source(ROW, full=True)
    prompt = answer.build_prompt("Who is Priya?", [], [ov], items, replaced)
    assert "in full." in prompt and "full text:" in prompt and DOC in prompt
    assert "Passages found by search" not in prompt and "opening lines:" not in prompt
    assert answer.reads_in_full([ROW]) and not answer.reads_in_full([{**ROW, "source_text": "x" * (answer.FULL_MEMORY_CHARS + 1)}])


def test_the_reply_comes_back_with_refs_removed_and_is_empty_when_nothing_is_found(monkeypatch):
    calls = []
    monkeypatch.setattr(answer.search, "search_chunks", lambda q, k: [])
    monkeypatch.setattr(answer, "load_memory", lambda ids: [ROW])
    monkeypatch.setattr(answer.memory, "record_gap", lambda q: calls.append(q))
    monkeypatch.setattr(answer.db, "new_id", lambda p: "run_t")
    monkeypatch.setattr(answer.db, "fetch_one", lambda *a: None)
    monkeypatch.setattr(answer.records, "fetch_alerts", lambda *a, **k: [])
    reply = answer.AnswerOut(status="answered", answer="Atlas was set to launch on 15 August (S1).",
                             claims=[{"text": "It was 15 August.", "evidence": [{"source": "S1", "quote": "Target launch date for Atlas is 15 August."}]}])
    monkeypatch.setattr(answer.llm, "generate_json", lambda *a, **k: reply)
    r = answer.answer_question("When does Atlas launch?")
    assert r["answer"] == "Atlas was set to launch on 15 August." and r["memory_scope"] == "full_text" and r["documents_read"] == 1
    assert r["sources"][0]["label"] == "superseded"
    nothing = answer.AnswerOut(status="not_found", answer="Sorry.", gaps=["No such policy."])
    monkeypatch.setattr(answer.llm, "generate_json", lambda *a, **k: nothing)
    r = answer.answer_question("Parental leave?")
    assert r["status"] == "not_found" and r["answer"] == "" and calls == ["Parental leave?"]
