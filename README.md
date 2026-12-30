# DocIntel

DocIntel is a local document-intake prototype for extracting invoice fields from PDF, image, Excel, and CSV files. It includes an ASP.NET Core API, a Python processing worker, PostgreSQL with pgvector, and a React UI.

> **Prototype/security notice:** extraction uses deterministic patterns and Tesseract OCR; it is not an AI model and is not production-hardened. The service binds to localhost, has no user authentication, and must not be exposed to an untrusted network. Test with synthetic or approved documents only.

The API and worker containers run as unprivileged users.

## Features

- Upload `.pdf`, `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`, `.xlsx`, `.xlsm`, `.xls`, `.csv`, and `.txt`.
- Select and upload multiple files from the UI; each file is queued independently.
- Extract digital text from every PDF page; OCR image-only PDF pages and raster images with contrast normalization and upscaling for small images.
- Read each Excel worksheet as a searchable page; normalize CSV rows to text.
- Extract invoice number/date, supplier/customer, subtotal, tax, total, currency, and clearly tabular line items with deterministic patterns.
- Flag missing fields, arithmetic inconsistencies, line-item mismatches, and duplicate supplier/invoice-number pairs for review.
- Search extracted text with PostgreSQL keyword search; inspect validation errors; correct invoice fields; retry failed jobs.
- Keep uploads and PostgreSQL data local in Docker volumes/bind mounts.

## Prerequisites

- Windows 10/11 with Docker Desktop and WSL 2 enabled, or Docker Engine with Compose.
- At least 4 GB available memory for Docker; OCR benefits from additional CPU/RAM.

## Setup and run

From PowerShell in the repository root:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set `DB_PASSWORD` to a strong, unique local password. Keep `.env` private; it is ignored by Git.

```powershell
docker compose up --build -d
docker compose ps
```

Wait until the database is healthy and all services are running.

| Service | Address |
|---|---|
| React UI | http://localhost:3000 |
| API health | http://localhost:8080/api/health |
| API Swagger (development Compose profile) | http://localhost:8080/swagger |
| PostgreSQL | `127.0.0.1:5432`, database/user `docintel` |

### Access from another device on your local network

By default, the UI is reachable only from this computer. To share it on a trusted LAN, set `HOST_BIND_ADDRESS` in `.env` to this computer's LAN IPv4 address (find it with `ipconfig`), then recreate the frontend:

```powershell
docker compose up --build -d frontend
```

Open `http://<HOST_BIND_ADDRESS>:3000` from another device on the same network. Only the frontend port is bound to that address; the API and database remain bound to localhost or the private Compose network. This prototype has no login, so anyone who can reach the UI can upload, view, and correct documents. Use only on a trusted network with synthetic or approved files, and do not configure router port forwarding.

### Free static assessment demo

The root `render.yaml` deploys the React UI as a free Render static site with `VITE_DEMO_MODE=true`. It displays synthetic invoice data only; uploads, live extraction, retries, and corrections are disabled. It is not a deployment of the API, worker, database, or a complete document-processing application.

Upload a test document in the UI, or use the API:

```powershell
curl.exe -F "file=@C:\path\to\invoice.pdf" http://localhost:8080/api/documents
curl.exe http://localhost:8080/api/documents/1
curl.exe http://localhost:8080/api/documents/1/result
curl.exe "http://localhost:8080/api/documents?q=invoice"
```

The upload response contains the document ID. Processing is asynchronous. Inspect worker activity with:

```powershell
docker compose logs -f worker
```

Stop services without deleting database data:

```powershell
docker compose down
```

`docker compose down -v` deletes the PostgreSQL volume and all database records. Do not use it unless you intend to erase that data.

## Automated tests

The worker test image includes synthetic fixtures and checks digital/scanned PDFs, image OCR, `.xlsx`, `.xls`, CSV, extraction, and validation:

```powershell
docker compose --profile test run --build --rm worker-tests
```

Run the reproducible synthetic evaluation:

```powershell
docker compose --profile test run --build --rm evaluation
```

The evaluation command writes actual run results to `eval/report.json` and `eval/report.md`. It reports exact field accuracy and per-format latency for six synthetic samples. Results are machine-specific and are not representative real-world accuracy claims.

The latest validation run is summarized in `eval/test-results.md`.

For a full-stack upload-to-result run across all six sample formats:

```powershell
docker compose --profile test run --build --rm stack-smoke
```

This writes the actual run to `eval/stack-smoke.json` and `eval/stack-smoke.md`.

Additional local checks:

```powershell
dotnet build backend\DocIntel.Api\DocIntel.Api.csproj
Set-Location frontend
npm.cmd ci
npm.cmd run build
Set-Location ..
```

## Configuration and data

- `.env.example` documents Compose variables. Do not commit `.env` or real credentials.
- `storage/` contains uploaded documents and is intentionally ignored by Git.
- `database/schema.sql` defines the PostgreSQL schema and is applied when the database volume is first initialized.
- `docs/architecture.md` includes the component diagram and entity overview.
- `docs/ai-disclosure.md` records AI-assisted development and representative prompts.
- `docs/walkthrough.md` contains the walkthrough script and recording checklist.

## Known limitations / next production steps

- Extraction is a rule-based baseline, not an LLM or trained invoice model. It returns null for unmatched fields and only extracts line items from clearly delimited tables; arbitrary layouts, languages, currencies, handwriting, and multiple invoices on one page need broader labeled data and validation.
- Tesseract currently uses its installed English language data by default.
- Search is keyword-based PostgreSQL full-text search. The pgvector schema is reserved for future use; semantic embeddings/search are not implemented.
- Multi-file selection uploads files sequentially, not as one atomic batch. API limits are 50 MB per file.
- Compose has no authentication, TLS termination, malware scanning, tenant isolation, retention policy, or object-store encryption. Keep it on a trusted local network and use synthetic/approved documents only; add these controls before any shared or production deployment.
- The 1,000-page scale, concurrency, and latency under load have not been measured. Evaluation fixtures are synthetic and small; collect consented, representative ground truth before reporting a production accuracy claim.
- `docs/walkthrough.md` is a recording guide only; record the actual walkthrough before submission.
