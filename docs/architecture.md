# Architecture

## Component diagram

```mermaid
flowchart LR
    Browser[React UI<br/>localhost:3000 or configured LAN address] -->|same-origin HTTP / multipart| Proxy[Nginx /api proxy]
    Proxy --> API[ASP.NET Core API<br/>private Compose network]
    API -->|parameterized SQL| DB[(PostgreSQL 16<br/>pgvector)]
    API -->|randomized storage path| Store[(Local storage mount)]
    Worker[Python worker<br/>Tesseract + Poppler] -->|SKIP LOCKED job claim| DB
    Worker -->|read source file| Store
    Worker -->|pages, invoices, validation, chunks| DB
    DB -->|status/results/search| API

    subgraph Processing
      Split[Type detection and page/sheet parsing]
      OCR[PDF/image OCR fallback]
      Extract[Invoice field extraction]
      Validate[Required-field, amount, line-item, duplicate checks]
      Search[PostgreSQL full-text indexing]
      Split --> OCR --> Extract --> Validate --> Search
    end
    Worker --> Split
```

## Processing lifecycle

1. The UI accepts multiple selected files and sends each file as an independent upload. The API validates extension and size, computes SHA-256, writes a new file under a randomized name, creates the document record, and enqueues `split`. Identical file content returns the existing document without enqueuing duplicate work.
2. The worker claims one eligible job with PostgreSQL row locking (`FOR UPDATE SKIP LOCKED`). Earlier unfinished jobs for a document prevent later jobs from running out of order, while different documents can be processed concurrently by additional worker replicas.
3. The parser creates one `pages` row per PDF/image page or spreadsheet sheet. Digital PDF text is preferred; blank/image-only PDF pages and images use OCR. CSV/text become searchable text pages.
4. Per-page extraction creates or updates invoice fields and table-shaped line items. Validation records missing-field warnings, arithmetic/line-item errors, and duplicate supplier/invoice-number errors.
5. PostgreSQL generated `tsvector` values and a GIN index provide keyword search. Vector columns exist for future embedding integration; no vectors are generated and semantic search is not implemented.

## Database entities

`database/schema.sql` is the source of truth. Main relationships:

```mermaid
erDiagram
    users ||--o{ documents : uploads
    documents ||--o{ pages : contains
    documents ||--o{ jobs : queues
    documents ||--o{ invoices : extracts
    pages ||--o{ jobs : processes
    pages ||--o{ chunks : indexes
    invoices ||--o{ line_items : contains
    invoices ||--o{ validation_errors : validates
    invoices ||--o{ corrections : corrects
    invoices ||--o{ cross_checks : compares
    documents ||--o{ processing_history : records
```

The schema includes `users`, `documents`, `pages`, `jobs`, `invoices`, `line_items`, `validation_errors`, `cross_checks`, `corrections`, `processing_history`, and `chunks`. `documents.sha256` prevents duplicate document content; foreign keys cascade dependent records when a document is intentionally removed.

## Operational/security boundary

Compose binds the UI to loopback by default; `HOST_BIND_ADDRESS` can bind only the UI to a selected LAN address. The API and database remain bound to loopback or the private Compose network. Development Swagger is enabled for the local Compose environment. The prototype does not implement authentication, authorization, TLS, AV scanning, or production secrets management; do not expose it to an untrusted network.
