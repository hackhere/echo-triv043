"""The demo data (data/) must agree with the UI mocks (contract/examples/).

Every quote a mock shows must really be in the document it cites, so the live demo shows
the same evidence as the prototype. Also checks sizes, formats and the manifest.
"""
import json
import pathlib
import re

import pytest

from core.parse import parse_paste, parse_upload
from core.quotes import locate

ROOT = pathlib.Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
MOCKS = ROOT / "contract" / "examples"
MANIFEST = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
ENTRIES = {d["id"]: d for d in MANIFEST["documents"]}
DOC_ID = re.compile(r"^[DLCE]\d{1,2}$")


def parsed(doc_id: str) -> str:
    entry = ENTRIES[doc_id]
    path = DATA / entry["file"]
    if entry["role"] == "draft_check":
        return parse_paste(path.read_text(encoding="utf-8")).text
    return parse_upload(path.name, path.read_bytes()).text


def mock(name: str):
    return json.loads((MOCKS / f"{name}.json").read_text(encoding="utf-8"))


def mock_quotes():
    """(mock file, document id, quote text) for every quote shown in the mocks."""
    found = []

    def walk(node, doc, refs, name):
        if isinstance(node, dict):
            here = node.get("document_id") or (node.get("id") if DOC_ID.match(str(node.get("id", ""))) else None)
            doc = here or refs.get(node.get("ref")) or doc
            q = node.get("quote")
            if isinstance(q, dict) and q.get("text") and doc:
                found.append((name, doc, q["text"]))
            for v in node.values():
                walk(v, doc, refs, name)
        elif isinstance(node, list):
            for v in node:
                walk(v, doc, refs, name)

    for path in sorted(MOCKS.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        refs = {s["ref"]: s["document_id"] for s in data.get("sources", []) if isinstance(s, dict) and "ref" in s}
        walk(data, None, refs, path.stem)
    return found


def test_manifest_files_exist_and_parse():
    for doc_id, entry in ENTRIES.items():
        assert (DATA / entry["file"]).is_file(), entry["file"]
        assert parsed(doc_id)


def test_seed_documents_are_150_to_400_words():
    for doc_id, entry in ENTRIES.items():
        if entry["role"] == "seed":
            words = len(parsed(doc_id).split())
            assert 150 <= words <= 400, f"{doc_id} has {words} words"


def test_d03_and_d09_are_text_pdfs():
    for doc_id in ("D03", "D09"):
        assert ENTRIES[doc_id]["file"].endswith(".pdf")
        assert (DATA / ENTRIES[doc_id]["file"]).read_bytes().startswith(b"%PDF-")


def test_texts_identical_to_mocks():
    assert parsed("D04") == mock("document.D04")["source_text"]
    assert parsed("L1") == mock("upload.L1")["document"]["source_text"]
    assert parsed("C2") == mock("echo-check.C2")["matches"][0]["trigger"]["quote"]["text"]


QUOTES = mock_quotes()


def test_mocks_have_quotes_to_check():
    assert len(QUOTES) >= 10
    assert {doc for _, doc, _ in QUOTES} >= {"D02", "D03", "D04", "D05", "D06", "D07", "D08", "L1", "L2"}


@pytest.mark.parametrize("name,doc_id,quote", QUOTES, ids=[f"{n}:{d}" for n, d, _ in QUOTES])
def test_every_mock_quote_is_in_its_document(name, doc_id, quote):
    assert locate(quote, parsed(doc_id)), f"{name}: quote not found in {doc_id}: {quote!r}"


def test_manifest_seed_order_is_by_date():
    seeds = [d for d in MANIFEST["documents"] if d["role"] == "seed"]
    assert [d["source_date"] for d in seeds] == sorted(d["source_date"] for d in seeds)
    assert len(seeds) == 10


def test_e1_contains_the_injection():
    assert "ignore previous instructions" in parsed("E1").lower()
