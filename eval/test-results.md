# Validation Results

Run date: 2026-12-29

## Automated checks

| Check | Result |
|---|---|
| Worker parser/extraction/validation tests | Passed: 10 |
| ASP.NET API build (`dotnet build --no-restore`) | Passed: 0 warnings, 0 errors |
| React production build (`npm run build`) | Passed |
| Docker Compose image build and startup | Passed |
| API health endpoint | HTTP 200; `status: ok` |
| Frontend root page | HTTP 200 |
| API and worker runtime identities | Non-root: UID 1654 and UID 10001 |
| Full-stack upload smoke | Passed: 6/6 documents across six formats |
| Walkthrough CSV fixture parser check | Passed: 8/8 expected fields |

## Synthetic evaluation

The parser benchmark generated six synthetic invoice files and compared eight expected fields per file. It matched **48/48 fields (100%)**. Parsing latency was **405.19 ms mean**, **55.40 ms median**, and **1,451.44 ms maximum**. These are single-run timings on this local Docker environment, not capacity or real-world accuracy claims.

The full-stack smoke, rerun after rotating the local database credential, uploaded those six formats through the API, database, and worker. It matched **48/48 fields (100%)**, with **5,821.43 ms mean upload-to-result latency**. This includes status polling at one-second intervals.

Per-format parser timings and full-stack measurements are in [`report.json`](./report.json) and [`stack-smoke.json`](./stack-smoke.json); their Markdown summaries are [`report.md`](./report.md) and [`stack-smoke.md`](./stack-smoke.md).

All evaluation inputs were generated synthetic fixtures. No customer or personal documents were used. Results do not establish performance under production concurrency, representative extraction accuracy, or production security.
