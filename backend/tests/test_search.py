"""B5 · Rank fusion and spreading, without a database."""
from core import search


def test_ranked_rows_fuse_lists_and_drop_rank_columns():
    rows = [  # the same item can come back once per list it is in
        {"list": "fts", "r": 1, "id": "it_a", "document_id": "D02", "title": "a"},
        {"list": "tri", "r": 3, "id": "it_a", "document_id": "D02", "title": "a"},
        {"list": "fts", "r": 2, "id": "it_b", "document_id": "D01", "title": "b"},
        {"list": "tri", "r": 1, "id": "it_c", "document_id": "D09", "title": "c"},
    ]
    out = search._ranked_rows(rows, search._RANK_KEYS)
    assert [h["id"] for h in out] == ["it_a", "it_c", "it_b"], "in two lists beats first in one"
    assert all("list" not in h and "r" not in h for h in out)
    assert out[0]["score"] == round(1 / 61 + 1 / 63, 5) and out[0]["title"] == "a"


def test_chunk_hits_keep_chunk_id_and_drop_the_list_id():
    rows = [{"list": "fts", "r": 1, "id": "ch_D04_1", "chunk_id": "ch_D04_1", "document_id": "D04", "text": "t"}]
    (hit,) = search._ranked_rows(rows, (*search._RANK_KEYS, "id"))
    assert hit["chunk_id"] == "ch_D04_1" and "id" not in hit


def test_spread_takes_at_most_per_doc_first_then_fills():
    hits = [{"id": i, "document_id": d} for i, d in [("1", "A"), ("2", "A"), ("3", "A"), ("4", "B")]]
    assert [h["id"] for h in search.spread(hits, 3, per_doc=2)] == ["1", "2", "4"]
    assert [h["id"] for h in search.spread(hits, 4, per_doc=2)] == ["1", "2", "4", "3"]
