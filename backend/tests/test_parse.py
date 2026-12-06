import pytest

from conftest import make_pdf
from core.parse import MAX_TEXT_CHARS, MAX_UPLOAD_BYTES, ParseError, clean, parse_paste, parse_upload

BODY = "We chose Postgres over MongoDB because billing needs joins and transactions."


def code_of(fn, *args) -> str:
    with pytest.raises(ParseError) as err:
        fn(*args)
    return err.value.code


def test_txt_is_cleaned():
    raw = "﻿Title\r\n\r\n\r\n\r\nLine one.   \r\nLine\ttwo.\x07\r\n"
    p = parse_upload("notes.txt", raw.encode("utf-8"))
    assert p.text == "Title\n\nLine one.\nLine    two."
    assert p.page_starts == []


def test_markdown_accepted_and_case_insensitive_extension():
    assert parse_upload("ADR-004.MD", f"# Decision\n\n{BODY}".encode()).text.startswith("# Decision")


def test_cp1252_text_is_decoded():
    assert "café" in parse_upload("a.txt", f"Meeting at the café. {BODY}".encode("cp1252")).text


def test_unsupported_types():
    assert code_of(parse_upload, "spec.docx", b"PK\x03\x04 whatever") == "unsupported_type"
    assert code_of(parse_upload, "README", BODY.encode()) == "unsupported_type"
    assert code_of(parse_upload, "data.txt", b"\x00\x01\x02" + BODY.encode()) == "unsupported_type"


def test_file_too_large():  # 200 MB limit
    assert code_of(parse_upload, "big.txt", b"a" * (MAX_UPLOAD_BYTES + 1)) == "too_large"


def test_text_over_char_limit_is_rejected_not_cut():
    with pytest.raises(ParseError) as err:
        parse_paste("word " * (MAX_TEXT_CHARS // 4))
    assert err.value.code == "too_large"
    assert "20,000" in err.value.message


def test_text_at_limit_is_kept_whole():
    text = ("x" * 99 + "\n") * (MAX_TEXT_CHARS // 100)
    assert len(parse_paste(text).text) == MAX_TEXT_CHARS - 1


def test_empty_or_tiny_text():
    assert code_of(parse_paste, "   \n\n ") == "no_text"
    assert code_of(parse_upload, "a.md", b"ok") == "no_text"


def test_pdf_pages_and_offsets():
    p = parse_upload("D03.pdf", make_pdf(["Atlas launch review\nPage one text here.", "Second page: " + BODY]))
    assert p.pages == 2
    assert len(p.page_starts) == 2 and p.page_starts[0] == 0
    assert p.text[p.page_starts[1]:].startswith("Second page:")
    assert "Atlas launch review" in p.text


def test_pdf_without_text_layer():
    assert code_of(parse_upload, "scan.pdf", make_pdf(["", ""])) == "no_text"


def test_broken_pdf():
    assert code_of(parse_upload, "x.pdf", b"%PDF-1.4\nnot really a pdf") in {"unsupported_type", "no_text"}


def test_pdf_bytes_with_wrong_extension():
    assert code_of(parse_upload, "x.txt", make_pdf([BODY])) == "unsupported_type"


def test_clean_is_idempotent():
    once = clean("A  \r\n\r\n\r\nB C​")
    assert once == "A\n\nB C" and clean(once) == once
