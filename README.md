# DocIntel

DocIntel is a local document-intake prototype for extracting invoice fields from PDF, image, Excel, and CSV files. It includes an ASP.NET Core API, a Python processing worker, PostgreSQL with pgvector, and a React UI.

> **Prototype/security notice:** extraction uses deterministic patterns and Tesseract OCR; it is not an AI model and is not production-hardened. The service binds to localhost, has no user authentication, and must not be exposed to an untrusted network. Test with synthetic or approved documents only.

The API and worker containers run as unprivileged users.

## Features

- Upload `.pdf`, `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`, `.xlsx`, `.xlsm`, `.xls`, `.csv`, and `.txt`.
- Extract digital PDF text; OCR image-only PDF pages and raster images.
- Read each Excel worksheet as a searchable page; normalize CSV rows to text.
- Extract invoice number/date, supplier/customer, subtotal, tax, total, and currency with deterministic patterns.
- Validate required fields and total arithmetic; search extracted text; correct fields; retry failed jobs.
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

- Invoice extraction is a baseline rule-based parser; layouts, languages, currencies, handwriting, and multi-invoice pages need broader labeled data and validation.
- Tesseract currently uses its installed English language data by default.
- Embedding storage is reserved in the schema; this prototype does not generate semantic vectors. Search uses PostgreSQL full-text search.
- Local Compose has no authentication, TLS termination, malware scanning, tenant isolation, retention policy, or object-store encryption. Add these controls before any shared or production deployment.
- Evaluation fixtures are synthetic and small. Collect consented, representative ground truth before reporting a production accuracy claim.
