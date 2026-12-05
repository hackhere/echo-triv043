"""Connectors · email and transcript parsing, and the connector endpoints, without a database or a model."""
import pathlib

import pytest

from core import connectors, ingest

DATA = pathlib.Path(__file__).resolve().parents[2] / "data" / "connectors"


def test_eml_becomes_a_dated_email_with_its_people_and_without_quoted_replies():
    doc = connectors.email_document((DATA / "ledger-too-many-connections.eml").read_bytes())
    assert doc["source_type"] == "email" and doc["source_date"] == "2026-12-01"
    assert doc["title"].startswith("Ledger billing export")
    head = doc["text"].split("\n")
    assert head[1] == "Email | 1 December 2026"
    assert head[2].startswith("From: Elena Rossi") and head[4].startswith("Cc: Wei Zhang")
    assert "too many connections for role ledger" in doc["text"]
    assert "Is the export still failing?" not in doc["text"], "quoted reply lines are left out"


def test_html_only_email_is_turned_into_text():
    raw = (b"Subject: Plan\r\nDate: Wed, 02 Dec 2026 10:00:00 +0000\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
           b"<html><style>p{}</style><p>We decided &amp; agreed.</p><ul><li>One</li><li>Two</li></ul></html>")
    text = connectors.email_document(raw)["text"]
    assert "We decided & agreed." in text and "- One" in text and "p{}" not in text


def test_vtt_transcript_keeps_speakers_and_drops_timestamps_and_notes():
    doc = connectors.transcript_document("atlas-weekly-sync-2026-12-03.vtt",
                                         (DATA / "atlas-weekly-sync-2026-12-03.vtt").read_bytes())
    assert doc["source_type"] == "meeting" and doc["source_date"] == "2026-12-03"
    assert doc["title"] == "Atlas weekly sync"
    text = doc["text"]
    assert "-->" not in text and "Fictional demo data" not in text and "WEBVTT" not in text
    assert "Speakers: Daniel Brooks, Hana Sato, Priya Raman" in text
    assert "Hana Sato: The mobile team can start on 11 January. We need about six weeks" in text
    assert "Hana Sato: The mobile team can start on 11 January. We need about six weeks, so a release in late February. " \
           "Offline mode changes" in text, "consecutive lines of one speaker are merged"


def test_srt_with_speaker_prefixes():
    srt = b"1\n00:00:01,000 --> 00:00:03,000\nSam Okafor: Pool alert fired.\n\n2\n00:00:03,500 --> 00:00:05,000\nNo action needed.\n"
    assert connectors.transcript_lines(srt.decode()) == [("Sam Okafor", "Pool alert fired. No action needed.")]


def test_import_sends_the_converted_text_through_the_normal_upload(monkeypatch):
    seen = {}
    monkeypatch.setattr(ingest, "ingest_document", lambda **kw: seen.update(kw) or {"ok": True})
    connectors.import_file("x.eml", (DATA / "ledger-too-many-connections.eml").read_bytes(), project="Ledger")
    assert seen["source_type"] == "email" and seen["project"] == "Ledger" and seen["source_date"] == "2026-12-01"
    assert seen["text"].startswith("Ledger billing export") and "filename" not in seen


@pytest.mark.parametrize("name", ["notes.docx", "noext", "a.pdf"])
def test_import_refuses_other_files(name):
    with pytest.raises(connectors.EchoError) as e:
        connectors.import_file(name, b"data", project="X")
    assert e.value.code == "unsupported_type"


def test_mailbox_is_off_without_settings(monkeypatch):
    for k in ("HOST", "USER", "PASSWORD", "FOLDER"):
        monkeypatch.setenv(f"IMAP_{k}", "")
    assert connectors.imap_config() is None
    status = {c["id"]: c["status"] for c in connectors.list_connectors()}
    assert status["imap"] == "not_set_up" and status["email_file"] == "ready" and status["gmail"] == "planned"
    with pytest.raises(connectors.EchoError):
        connectors.sync_mailbox("Inbox")
