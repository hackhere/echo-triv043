# Demo data: Kestrel Labs (fictional)

All people, projects and numbers here are invented. Kestrel Labs is a made-up logistics software company with four projects:
- **Beacon:** payments.
- **Atlas:** the mobile app.
- **Comet:** analytics.
- **Platform:** shared infrastructure.

[manifest.json](manifest.json) lists every file with its title, type, project and date. The seed script reads the metadata from there; it does not guess it from the text.

| Folder | Files | Used for |
|---|---|---|
| [sample/](sample/) | D01–D10 | Seeded into memory in date order before the demo. D03 and D09 are PDFs |
| [live_demo/](live_demo/) | L1, L2 (uploads), C1, C2 (Draft Check text) | Typed or uploaded live during the demo |
| [demo_extra/](demo_extra/) | EX1, EX2, EX3 | Simple example story (customer emails going to spam), loaded into the live memory: a decision, a fix six months later, and a new ticket from another team that repeats the problem |
| [eval/](eval/) | E1 | Evaluation only. It carries a hidden instruction that Echo must ignore, and is deleted after the test |
| [pdf_sources/](pdf_sources/) | D03, D09 as text | Source for the two PDFs. Rebuild with `python backend/scripts/build_pdfs.py` |

## The stories it tells

- **Forgotten fix (D01 → D02 → L1).** Beacon's March checkout outage was caused by sessions leaked in retry logic (D02). In December, Comet's exports fail with "too many connections" (L1). Echo should bring back D02.
- **Decision with conditions (D03 → D04 → L2, C1, C2).**
  - ADR-007 chose PostgreSQL because billing needed joins and transactions (D04).
  - L2 says those needs are gone. That opens a review of ADR-007; it does not change the decision by itself.
  - C1 (MongoDB, same scope) should raise a possible conflict.
  - C2 (MongoDB for an isolated sandbox) should not, because the scope is different.
- **Decision history (D05 → D06 → D07, D08).**
  - The Atlas launch target was 15 August (D05). The CTO moved it to 30 September (D06), and Atlas launched that day (D07).
  - A November sales note still says 15 August (D08). It has no authority to change the date, so Echo flags it for an update.
- **Lesson not adopted (D09):** UTC storage is recommended but not yet a standard.
- **Control (D10):** unrelated to every story above.

## Rules

- Every quote that the UI mocks in [contract/examples/](../contract/examples/) show must appear in the document it cites. [backend/tests/test_demo_data.py](../backend/tests/test_demo_data.py) checks this, along with document sizes (150–400 words for D01–D10) and the manifest.
- Run the check before changing any document: `python -m pytest backend/tests`.
