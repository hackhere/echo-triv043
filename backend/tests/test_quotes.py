from core.quotes import locate, locate_within

SOURCE = (
    "ADR-004 — Primary database\n\n"
    "We considered MongoDB but rejected it because billing requires\n"
    "multi-table joins and “strict transactions” across invoices.\n\n"
    "Owner: Priya Raman. Review again if billing moves to a separate service."
)


def text_at(span):
    return SOURCE[span[0]:span[1]]


def test_exact_match():
    q = "billing requires\nmulti-table joins"
    assert text_at(locate(q, SOURCE)) == q


def test_whitespace_and_case_differences():
    span = locate("We considered mongodb but rejected it because billing requires multi-table joins", SOURCE)
    assert text_at(span).startswith("We considered MongoDB")
    assert text_at(span).endswith("multi-table joins")


def test_curly_vs_straight_quotes_and_dashes():
    assert locate('joins and "strict transactions" across invoices', SOURCE)
    assert text_at(locate("ADR-004 - Primary database", SOURCE)) == "ADR-004 — Primary database"


def test_quote_wrapped_in_quote_marks_and_trailing_period():
    span = locate('"Review again if billing moves to a separate service."', SOURCE)
    assert text_at(span) == "Review again if billing moves to a separate service"


def test_ellipsis_parts_in_order():
    span = locate("We considered MongoDB ... strict transactions", SOURCE)
    assert text_at(span).startswith("We considered MongoDB")
    assert text_at(span).endswith("strict transactions")
    assert locate("strict transactions ... We considered MongoDB", SOURCE) is None


def test_invented_quote_is_rejected():
    assert locate("We rejected MongoDB because it was too expensive", SOURCE) is None
    assert locate("billing requires multi-table joins and eventual consistency", SOURCE) is None


def test_too_short_to_be_evidence():
    assert locate("billing", SOURCE) is None
    assert locate("", SOURCE) is None
    assert locate("... ...", SOURCE) is None


def test_locate_within_a_window():
    start = SOURCE.index("Owner:")
    assert locate_within("Review again if billing moves", SOURCE, start, len(SOURCE))
    assert locate_within("We considered MongoDB but rejected it", SOURCE, start, len(SOURCE)) is None
    s, e = locate_within("Priya Raman. Review again", SOURCE, start, len(SOURCE))
    assert SOURCE[s:e] == "Priya Raman. Review again"


def test_quote_may_run_across_bullet_points():
    source = ("What we tried\n- Doubled the number of checkout pods. The errors came back within an hour.\n"
              "- Raised the gateway timeout from 30 to 60 seconds. Requests still timed out.\n")
    q = "The errors came back within an hour. Raised the gateway timeout from 30 to 60 seconds."
    s, e = locate(q, source)
    assert source[s:e].startswith("The errors came back") and source[s:e].endswith("60 seconds")
    assert locate("checkout pods 2. Raised", source) is None
    assert locate("from 30 60 seconds", source) is None, "an inline dash is not a list marker"
