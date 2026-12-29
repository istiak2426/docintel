# Walkthrough recording guide

This script is designed for a 3–5 minute screen recording. Use synthetic or approved sample documents only; do not show `.env`, credentials, or private uploads.

## Before recording

1. Start Docker Desktop and run `docker compose up --build -d`.
2. Verify `docker compose ps` shows the database healthy and API, worker, and frontend running.
3. Open http://localhost:3000 and http://localhost:8080/swagger in separate tabs.
4. Prepare a synthetic invoice PDF, image, spreadsheet, and CSV. A sample PDF can be generated with the evaluation command.
5. Use the operating system’s screen recorder, enable microphone only if desired, and save the recording as `docs/walkthrough.mp4` (or provide a share link separately).

## Narration and actions

1. “This is DocIntel, a local invoice-processing prototype. The UI and API are bound to localhost.”
2. Show the upload control and accepted formats. Upload a synthetic digital PDF and submit.
3. Show the document status changing from queued/processing to completed or needs review; open the invoice fields.
4. Upload an image-only PDF or image and explain that Tesseract OCR is used as a fallback.
5. Upload an `.xlsx` workbook or `.csv`; show worksheet/page text being searchable.
6. Search for the synthetic invoice number; open its document result.
7. Correct a field and save. Explain that correction history is persisted.
8. Briefly show Swagger health/document endpoints and the worker logs.
9. Close by noting that the included evaluation uses synthetic fixtures and the parser is a baseline, not a production accuracy claim.

## Submission status

This repository contains the walkthrough script, not a recording. Capture and add the actual recording before submission; a recording must be made on the candidate’s device/account or supplied by the candidate.
