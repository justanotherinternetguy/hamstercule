## What changed

- `hamstercule/web.py`: added arXiv Atom API support (`arxiv_search`, `arxiv_id`, `_arxiv_parse`, `_arxiv_query`, `_arxiv_get`, `_fetch_arxiv`) using stdlib `urllib` and `xml.etree.ElementTree`, with a 3-second wait between real arXiv API calls, plain `HamError` reporting on HTTP/rate-limit/XML/API-error/not-found failures, and `fetch()` handling for `arxiv:ID` and `https://arxiv.org/abs/ID` (metadata + abstract + PDF full text through the existing `pdftotext` path in `web.fetch()`, keeping the same missing-`pdftotext` message).
- `hamstercule/cli.py`: added `--arxiv` and `--since YYYY-MM-DD` to `ham search` (printing id, title, authors, date, abs URL and abstract, plus `--json` output matching `ham search`), and updated `ham search`/`ham fetch` help text.
- `hamstercule/prompts/_sources.md`: added two rows to the sources table for searching arXiv papers and reading one arXiv paper.

## How it was checked

Ran on `pve2-cpu` via `ham compute run`:
- `python3 -m hamstercule search --arxiv "speculative decoding" --since 2024-01-01 -n 2` returned matching papers (`2611.05611v1`, `2605.01106v1`) with id, title, authors, date, abs link, and abstract.
- `python3 -m hamstercule search --arxiv "attention is all you need" -n 2 --json` returned `{"engine": "arxiv", "results": [...]}` with all required fields populated.
- `python3 -m hamstercule fetch arxiv:1706.03762` on `pve2-cpu` (where `pdftotext` is not installed) exited non-zero with the existing missing-`pdftotext` message.
- `python3 -m hamstercule fetch arxiv:1706.03762` and `python3 -m hamstercule fetch https://arxiv.org/abs/1706.03762` with a `pdftotext` shim in `PATH` verified the real 2,215,244-byte `%PDF-` download from arXiv and returned the title, authors, date, abstract, and PDF text.
- Verified plain `HamError` messages for invalid `--since`, invalid date, invalid `arxiv:` id, HTTP 429 rate limit, Atom API error entries, and non-existent `arxiv:9999.99999`.
- Ran `python3 tests/run.py test_agents.Web test_fix_a test_fix_e` (56 tests, OK).
