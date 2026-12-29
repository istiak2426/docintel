CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE users (
  id            BIGSERIAL PRIMARY KEY,
  email         TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE documents (
  id            BIGSERIAL PRIMARY KEY,
  uploaded_by   BIGINT REFERENCES users(id),
  file_name     TEXT NOT NULL,
  storage_path  TEXT NOT NULL,
  mime_type     TEXT NOT NULL,
  size_bytes    BIGINT NOT NULL CHECK (size_bytes >= 0),
  sha256        CHAR(64) NOT NULL UNIQUE,
  page_count    INT,
  status        TEXT NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued','processing','completed','needs_review','partial','failed')),
  error_message TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per PDF/image page or spreadsheet sheet
CREATE TABLE pages (
  id             BIGSERIAL PRIMARY KEY,
  document_id    BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  page_no        INT NOT NULL,
  sheet_name     TEXT,
  method         TEXT CHECK (method IN ('digital','ocr','spreadsheet')),
  ocr_confidence NUMERIC(5,4),
  content        TEXT,
  status         TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','done','failed')),
  search_vector  TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', coalesce(content,''))) STORED,
  UNIQUE (document_id, page_no)
);

CREATE TABLE jobs (
  id           BIGSERIAL PRIMARY KEY,
  document_id  BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  page_id      BIGINT REFERENCES pages(id) ON DELETE CASCADE,
  job_type     TEXT NOT NULL CHECK (job_type IN ('split','read_page','extract','validate','embed')),
  status       TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','done','failed')),
  attempts     INT NOT NULL DEFAULT 0,
  max_attempts INT NOT NULL DEFAULT 3,
  run_after    TIMESTAMPTZ NOT NULL DEFAULT now(),
  locked_at    TIMESTAMPTZ,
  last_error   TEXT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One document may hold many invoices
CREATE TABLE invoices (
  id                  BIGSERIAL PRIMARY KEY,
  document_id         BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  page_from           INT,
  page_to             INT,
  invoice_number      TEXT,
  invoice_date        DATE,
  supplier_name       TEXT,
  customer_name       TEXT,
  subtotal            NUMERIC(18,4),
  tax                 NUMERIC(18,4),
  total               NUMERIC(18,4),
  currency            CHAR(3),
  field_evidence      JSONB NOT NULL DEFAULT '{}',  -- page, source text, confidence
  raw_ai_output       JSONB,
  review_status       TEXT NOT NULL DEFAULT 'pending'
                      CHECK (review_status IN ('pending','auto_approved','needs_review','corrected')),
  created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE line_items (
  id          BIGSERIAL PRIMARY KEY,
  invoice_id  BIGINT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
  line_no     INT NOT NULL,
  description TEXT,
  quantity    NUMERIC(18,4),
  unit_price  NUMERIC(18,4),
  amount      NUMERIC(18,4),
  UNIQUE (invoice_id, line_no)
);

CREATE TABLE validation_errors (
  id         BIGSERIAL PRIMARY KEY,
  invoice_id BIGINT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
  rule_code  TEXT NOT NULL,
  field_name TEXT,
  severity   TEXT NOT NULL CHECK (severity IN ('warning','error')),
  message    TEXT NOT NULL,
  resolved   BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- PDF-PDF and PDF-Excel cross verification
CREATE TABLE cross_checks (
  id               BIGSERIAL PRIMARY KEY,
  left_invoice_id  BIGINT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
  right_invoice_id BIGINT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
  result           TEXT NOT NULL CHECK (result IN ('match','mismatch')),
  differences      JSONB NOT NULL DEFAULT '{}',
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE corrections (
  id           BIGSERIAL PRIMARY KEY,
  invoice_id   BIGINT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
  field_name   TEXT NOT NULL,
  old_value    TEXT,
  new_value    TEXT,
  corrected_by BIGINT REFERENCES users(id),
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE processing_history (
  id          BIGSERIAL PRIMARY KEY,
  document_id BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  step        TEXT NOT NULL,
  status      TEXT NOT NULL,
  duration_ms INT,
  detail      JSONB,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 384 dimensions: e.g. multilingual-e5-small. Change if the model changes.
CREATE TABLE chunks (
  id        BIGSERIAL PRIMARY KEY,
  page_id   BIGINT NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
  content   TEXT NOT NULL,
  embedding VECTOR(384)
);

CREATE INDEX ix_documents_status ON documents(status);
CREATE INDEX ix_jobs_queue ON jobs(run_after, id) WHERE status = 'queued';
CREATE INDEX ix_pages_search ON pages USING GIN(search_vector);
CREATE INDEX ix_chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops);
-- Not UNIQUE: duplicates must be saved and flagged
CREATE INDEX ix_invoices_dup ON invoices(lower(supplier_name), lower(invoice_number));
