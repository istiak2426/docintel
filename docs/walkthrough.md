# Walkthrough recording guide

This script is designed for a 3–5 minute screen recording. Use synthetic or approved sample documents only; do not show `.env`, credentials, or private uploads.

## Before recording

1. Start Docker Desktop and run `docker compose up --build -d`.
2. Verify `docker compose ps` shows the database healthy and API, worker, and frontend running.
3. Open http://localhost:3000 and http://localhost:8080/swagger in separate tabs.
4. Use `eval/dataset/walkthrough-invoice.csv` as the synthetic upload sample. The evaluation command generates PDF, image, and spreadsheet fixtures when needed.
5. Use the operating system’s screen recorder, enable microphone only if desired, and save the recording as `docs/walkthrough.mp4` (or provide a share link separately).

## Narration and actions

1. “This is DocIntel, a local invoice-processing prototype. The UI and API are bound to localhost.”
2. Show the upload control and accepted formats. Select the synthetic CSV and one additional sample together, then submit; uploads are queued independently.
3. Show the document status changing from queued/processing to completed or needs review; open the invoice fields.
4. Explain that the app also supports PDF/image OCR (Tesseract), Excel worksheets, and CSV.
5. Search for `DEMO-2026-001`; open its document result.
6. Show any line items and validation errors. Correct an invoice field and save. Explain that correction history is persisted.
7. Briefly show Swagger health/document endpoints and the worker logs.
8. Close by noting that the included evaluation uses synthetic fixtures, extraction is a rules-based baseline, and search is keyword-based rather than semantic.

## Submission status

This repository contains the walkthrough script, not a recording. Capture and add the actual recording before submission; a recording must be made on the candidate’s device/account or supplied by the candidate.
