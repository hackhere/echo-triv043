"""B7 · Discovery checks without a model or a database."""
from core import discover
from core.discover import AssumptionCheck, Match, VerifyOut, best_per_prior, check_matches, needs_review

NEW_TEXT = ("Platform update: billing migration complete\n\nSummary\nWith the billing migration complete, tracking events "
            "no longer need to be joined with billing records or written in the same transaction.")
EVIDENCE = "With the billing migration complete, tracking events no longer need to be joined with billing records or written in the same transaction."


def row(id_, type_="decision", memory="current", doc="D04"):
    return {"id": id_, "type": type_, "memory_state": memory, "document_id": doc, "title": f"title {id_}",
            "statement": "s", "quote_text": "q", "quote_start": 0, "quote_end": 1, "quote_locator": None,
            "approval_state": "approved", "assumptions": ["Tracking events must be joined with billing records"]}


TRIGGER = {**row("it_L2_1", "project_update", "none", "L2"), "quote_text": "trigger quote", "quote_start": 5, "quote_end": 18}
PRIOR = row("it_D04_1")


def match(**kw):
    base = dict(new_id="N1", candidate_id="C1", label="prior_decision", why_relevant="  ADR-007   relied on billing joins. ",
                scope_match="same", new_evidence=EVIDENCE, next_check="Re-evaluate ADR-007.",
                assumptions=[AssumptionCheck(assumption="Tracking events must be joined with billing records",
                                             status="changed", evidence=EVIDENCE)])
    return Match(**{**base, **kw})


def check(*matches, pairs=None):
    return check_matches(VerifyOut(matches=list(matches)), NEW_TEXT, {"N1": TRIGGER}, {"C1": PRIOR, "C2": row("it_D03_1")},
                         pairs or {"N1": ["C1", "C2"]})


def test_verified_match_becomes_a_strong_card_with_offsets():
    (m,) = check(match())
    assert m["kind"] == "prior_decision" and m["strength"] == "strong"
    assert NEW_TEXT[m["quote"]["start"]:m["quote"]["end"]] == EVIDENCE and m["quote"]["locator"] == "Summary"
    assert m["assumptions"][0]["status"] == "changed" and m["why_relevant"] == "ADR-007 relied on billing joins."
    assert needs_review(m), "same scope + a changed assumption of a current decision opens a review"


def test_unshown_pairs_unknown_labels_and_repeats_are_ignored():
    assert check(match(candidate_id="C9")) == []
    assert check(match(label="unrelated")) == []
    assert check(match(), pairs={"N1": ["C2"]}) == []
    assert len(check(match(), match())) == 1


def test_unverifiable_evidence_falls_back_and_changed_needs_proof():
    (m,) = check(match(new_evidence="Something the document never says.",
                       assumptions=[AssumptionCheck(assumption="a", status="changed", evidence="not in the text")]))
    assert m["quote"]["text"] == "trigger quote"
    assert m["assumptions"][0] == {"assumption": "a", "status": "unknown", "evidence": None}
    assert not needs_review(m)


def test_draft_check_match_without_a_real_quote_is_dropped():
    out = check_matches(VerifyOut(matches=[match(new_evidence="made up")]), NEW_TEXT, {"N1": None}, {"C1": PRIOR}, {"N1": ["C1"]})
    assert out == []


def test_different_scope_is_context_not_a_conflict():
    (m,) = check(match(label="possible_conflict", scope_match="different"))
    assert m["strength"] == "needs_review" and not needs_review(m)


def test_reviews_only_for_current_decisions():
    m = check(match(label="possible_conflict"))[0]
    assert needs_review(m)
    assert not needs_review({**m, "prior": {**PRIOR, "memory_state": "superseded"}})
    assert not needs_review({**m, "prior": {**PRIOR, "type": "lesson"}})


def test_one_card_per_past_item_keeps_the_most_important():
    a = {"prior": PRIOR, "kind": "related_lesson", "strength": "strong", "scope_match": "same"}
    b = {"prior": PRIOR, "kind": "possible_conflict", "strength": "needs_review", "scope_match": "unclear"}
    c = {"prior": row("it_D02_3", "lesson"), "kind": "related_lesson", "strength": "needs_review", "scope_match": "different"}
    assert best_per_prior([a, b, c]) == [b]


def test_prompt_lists_candidates_once_and_says_which_to_compare():
    p = discover.build_prompt("NEW document L2:", NEW_TEXT, [("N1", TRIGGER, "[project_update] x"), ("N2", TRIGGER, "[issue] y")],
                              {"C1": {**PRIOR, "document_title": "ADR-007", "project": "Platform", "source_date": None,
                                      "scope": None, "rationale": None}},
                              {"N1": ["C1"], "N2": ["C1"]})
    assert p.count("C1 [decision") == 1 and p.count("compare with: C1") == 2
    assert "<<<\n" + NEW_TEXT + "\n>>>" in p


def test_prompt_labels_never_reach_people():
    cands = {"C1": PRIOR, "C2": row("it_D03_1", doc="D03")}
    plain = discover.plain_labels
    assert plain("N2 proposes revisiting the choice made in D03 (C2).", cands, ("N1", "N2")) == \
        "The new item proposes revisiting the choice made in D03."
    assert plain("It contradicts C1 and ADR-007 (C1, C2).", cands, ("N1",)) == "It contradicts D04 and ADR-007."
    assert plain("The draft (N1) repeats C2.", cands, ("N1",), "the draft") == "The draft repeats D03."
    # labels that were not in the prompt are real text and stay
    assert plain("Wear N95 masks; see C9 (C9).", cands, ("N1",)) == "Wear N95 masks; see C9 (C9)."
    (m,) = check(match(why_relevant="N1 removes the billing joins C1 relied on (C1).", next_check="Ask the C1 owners."))
    assert m["why_relevant"] == "The new item removes the billing joins D04 relied on." and m["next_check"] == "Ask the D04 owners."


def test_a_fix_is_only_offered_for_a_problem():
    """potential_solution on a discussion or decision is a category error (seen: a database choice
    'solved' by a connection-pool fix just because both mention PostgreSQL)."""
    fix = match(label="potential_solution", assumptions=[])
    assert check(fix) == [], "TRIGGER is a project_update, so the fix is dropped"
    issue = {**TRIGGER, "type": "issue"}
    out = check_matches(VerifyOut(matches=[fix]), NEW_TEXT, {"N1": issue}, {"C1": PRIOR}, {"N1": ["C1"]})
    assert [m["kind"] for m in out] == ["potential_solution"]
    draft = check_matches(VerifyOut(matches=[fix]), NEW_TEXT, {"N1": None}, {"C1": PRIOR}, {"N1": ["C1"]})
    assert [m["kind"] for m in draft] == ["potential_solution"], "a draft may describe a problem"


def test_a_fix_points_at_a_solution_not_at_another_issue():
    issue = {**TRIGGER, "type": "issue"}
    fix = match(label="potential_solution", assumptions=[])
    older_issue = row("it_D01_1", "issue", "none", "D01")
    solution = row("it_D02_2", "solution", "none", "D02")
    out = check_matches(VerifyOut(matches=[fix, match(label="potential_solution", candidate_id="C2", assumptions=[])]),
                        NEW_TEXT, {"N1": issue}, {"C1": older_issue, "C2": solution}, {"N1": ["C1", "C2"]})
    assert [m["prior"]["id"] for m in out] == ["it_D02_2"]


def test_each_label_points_at_the_right_kind_of_item():
    """A 'past decision' must be a decision and a 'lesson' a lesson or solution; a conflict can be with any fact."""
    issue, event = row("it_D05_4", "issue", "none", "D05"), row("it_D07_1", "event", "none", "D07")
    cands = {"C1": issue, "C2": event}
    pairs = {"N1": ["C1", "C2"]}
    def labels(*ms):
        out = check_matches(VerifyOut(matches=list(ms)), NEW_TEXT, {"N1": TRIGGER}, cands, pairs)
        return [(m["kind"], m["prior"]["id"]) for m in out]
    assert labels(match(label="prior_decision", assumptions=[])) == [], "an issue is not a past decision"
    assert labels(match(label="related_lesson", assumptions=[])) == [], "an issue is not a lesson"
    assert labels(match(label="possible_conflict", candidate_id="C2", assumptions=[])) == [("possible_conflict", "it_D07_1")]
