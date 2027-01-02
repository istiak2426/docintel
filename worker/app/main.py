import logging
import os
import threading
import time

import psycopg
from fastapi import FastAPI
from psycopg.types.json import Jsonb

from app.extraction.invoice_extractor import extract_invoice
from app.parsers.document_parser import parse_document
from app.validation.invoice_validator import validate_invoice

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("docintel.worker")

app = FastAPI(title="DocIntel Worker")


def connection():
    return psycopg.connect(
        host=os.getenv("PGHOST", "db"),
        port=int(os.getenv("PGPORT", "5432")),
        dbname=os.getenv("PGDATABASE", "docintel"),
        user=os.getenv("PGUSER", "docintel"),
        password=os.environ["PGPASSWORD"],
        autocommit=True,
    )


def claim_job(cur):
    cur.execute(
        """
        UPDATE jobs AS job
        SET status='running', locked_at=now(), attempts=attempts+1
        WHERE job.id = (
          SELECT candidate.id FROM jobs AS candidate
          WHERE candidate.status='queued' AND candidate.run_after <= now()
            AND NOT EXISTS (
              SELECT 1 FROM jobs AS earlier
              WHERE earlier.document_id=candidate.document_id
                AND earlier.id<candidate.id
                AND earlier.status <> 'done'
            )
          ORDER BY candidate.run_after, candidate.id
          FOR UPDATE OF candidate SKIP LOCKED LIMIT 1
        )
        RETURNING job.id, job.document_id, job.page_id, job.job_type, job.attempts
        """
    )
    return cur.fetchone()


def finish_job(cur, job_id: int, status: str, error: str | None = None):
    cur.execute(
        "UPDATE jobs SET status=%s, locked_at=NULL, last_error=%s WHERE id=%s",
        (status, error, job_id),
    )


def _split_document(cur, document_id: int):
    cur.execute("SELECT storage_path, file_name FROM documents WHERE id=%s", (document_id,))
    document = cur.fetchone()
    if not document:
        raise RuntimeError("Document not found")

    storage_path, file_name = document
    pages = parse_document(storage_path, file_name)
    if not pages:
        raise ValueError("No pages or sheets were found in the document.")

    cur.execute("UPDATE documents SET status='processing', error_message=NULL, page_count=%s WHERE id=%s",
                (len(pages), document_id))
    for page in pages:
        cur.execute(
            """
            INSERT INTO pages(document_id, page_no, sheet_name, method, ocr_confidence, content, status)
            VALUES (%s,%s,%s,%s,%s,%s,'pending')
            ON CONFLICT (document_id, page_no) DO UPDATE
            SET sheet_name=EXCLUDED.sheet_name, method=EXCLUDED.method,
                ocr_confidence=EXCLUDED.ocr_confidence, content=EXCLUDED.content, status='pending'
            RETURNING id
            """,
            (document_id, page.page_no, page.sheet_name, page.method, page.ocr_confidence, page.content),
        )
        page_id = cur.fetchone()[0]
        cur.execute("INSERT INTO jobs(document_id, page_id, job_type) VALUES (%s,%s,'read_page')",
                    (document_id, page_id))

    for page in pages:
        cur.execute("SELECT id FROM pages WHERE document_id=%s AND page_no=%s", (document_id, page.page_no))
        page_id = cur.fetchone()[0]
        cur.execute("INSERT INTO jobs(document_id, page_id, job_type) VALUES (%s,%s,'extract')",
                    (document_id, page_id))

    cur.execute("INSERT INTO jobs(document_id, job_type) VALUES (%s,'validate')", (document_id,))
    for page in pages:
        cur.execute("SELECT id FROM pages WHERE document_id=%s AND page_no=%s", (document_id, page.page_no))
        page_id = cur.fetchone()[0]
        cur.execute("INSERT INTO jobs(document_id, page_id, job_type) VALUES (%s,%s,'embed')",
                    (document_id, page_id))


def _extract_page(cur, document_id: int, page_id: int):
    cur.execute("SELECT page_no, method, ocr_confidence, content FROM pages WHERE id=%s", (page_id,))
    page = cur.fetchone()
    if not page:
        raise RuntimeError(f"Page {page_id} not found")
    page_no, method, confidence, content = page
    invoice = extract_invoice(content or "")
    evidence = Jsonb(
        {
            "page": page_no,
            "method": method,
            "ocrConfidence": float(confidence) if confidence is not None else None,
        }
    )

    cur.execute(
        """
        SELECT id FROM invoices
        WHERE document_id=%s AND page_from=%s AND page_to=%s
        ORDER BY id LIMIT 1
        """,
        (document_id, page_no, page_no),
    )
    existing = cur.fetchone()
    values = (
        invoice["invoice_number"], invoice["invoice_date"], invoice["supplier_name"],
        invoice["customer_name"], invoice["subtotal"], invoice["tax"], invoice["total"],
        invoice["currency"], evidence,
    )
    if existing:
        invoice_id = existing[0]
        cur.execute(
            """
            UPDATE invoices SET invoice_number=%s, invoice_date=%s, supplier_name=%s,
                customer_name=%s, subtotal=%s, tax=%s, total=%s, currency=%s,
                field_evidence=%s, review_status='pending'
            WHERE id=%s
            """,
            (*values, invoice_id),
        )
    else:
        cur.execute(
            """
            INSERT INTO invoices(document_id, page_from, page_to, invoice_number, invoice_date,
                                 supplier_name, customer_name, subtotal, tax, total, currency,
                                 field_evidence)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            RETURNING id
            """,
            (document_id, page_no, page_no, *values),
        )
        invoice_id = cur.fetchone()[0]

    cur.execute("DELETE FROM line_items WHERE invoice_id=%s", (invoice_id,))
    for line_no, item in enumerate(invoice["line_items"], start=1):
        cur.execute(
            """
            INSERT INTO line_items(invoice_id, line_no, description, quantity, unit_price, amount)
            VALUES (%s,%s,%s,%s,%s,%s)
            """,
            (
                invoice_id,
                line_no,
                item["description"],
                item["quantity"],
                item["unit_price"],
                item["amount"],
            ),
        )

    cur.execute("DELETE FROM validation_errors WHERE invoice_id=%s", (invoice_id,))


def _validate_document(cur, document_id: int):
    cur.execute(
        "SELECT id, invoice_number, invoice_date, supplier_name, customer_name, subtotal, tax, total, currency "
        "FROM invoices WHERE document_id=%s ORDER BY id",
        (document_id,),
    )
    rows = cur.fetchall()
    if not rows:
        cur.execute(
            "UPDATE documents SET status='needs_review', error_message='No invoice fields could be extracted.' WHERE id=%s",
            (document_id,),
        )
        return

    document_needs_review = False
    for row in rows:
        invoice_id = row[0]
        invoice = {
            "invoice_number": row[1],
            "invoice_date": row[2],
            "supplier_name": row[3],
            "customer_name": row[4],
            "subtotal": row[5],
            "tax": row[6],
            "total": row[7],
            "currency": row[8],
        }
        cur.execute(
            """
            SELECT description, quantity, unit_price, amount
            FROM line_items WHERE invoice_id=%s ORDER BY line_no
            """,
            (invoice_id,),
        )
        line_items = [
            {"description": item[0], "quantity": item[1], "unit_price": item[2], "amount": item[3]}
            for item in cur.fetchall()
        ]
        errors = validate_invoice(invoice, line_items)

        invoice_number = invoice["invoice_number"]
        supplier_name = invoice["supplier_name"]
        duplicate_ids = []
        if invoice_number and supplier_name:
            cur.execute(
                """
                SELECT id FROM invoices
                WHERE id<>%s AND document_id<>%s
                  AND lower(btrim(invoice_number))=lower(btrim(%s))
                  AND lower(btrim(supplier_name))=lower(btrim(%s))
                ORDER BY id
                """,
                (invoice_id, document_id, invoice_number, supplier_name),
            )
            duplicate_ids = [duplicate[0] for duplicate in cur.fetchall()]
        if duplicate_ids:
            duplicate_error = {
                "rule_code": "duplicate_invoice",
                "field_name": "invoice_number",
                "severity": "error",
                "message": "An invoice with the same supplier and invoice number already exists.",
            }
            errors.append(duplicate_error)
            for duplicate_id in [invoice_id, *duplicate_ids]:
                cur.execute(
                    "DELETE FROM validation_errors WHERE invoice_id=%s AND rule_code='duplicate_invoice'",
                    (duplicate_id,),
                )
                cur.execute(
                    """
                    INSERT INTO validation_errors(invoice_id, rule_code, field_name, severity, message)
                    VALUES (%s,%s,%s,%s,%s)
                    """,
                    (
                        duplicate_id,
                        duplicate_error["rule_code"],
                        duplicate_error["field_name"],
                        duplicate_error["severity"],
                        duplicate_error["message"],
                    ),
                )
                cur.execute(
                    "UPDATE invoices SET review_status='needs_review' WHERE id=%s",
                    (duplicate_id,),
                )
                cur.execute(
                    """
                    UPDATE documents SET status='needs_review'
                    WHERE id=(SELECT document_id FROM invoices WHERE id=%s)
                      AND status='completed'
                    """,
                    (duplicate_id,),
                )

        for error in errors:
            if error["rule_code"] == "duplicate_invoice":
                continue
            cur.execute(
                "INSERT INTO validation_errors(invoice_id, rule_code, field_name, severity, message) "
                "VALUES (%s,%s,%s,%s,%s)",
                (invoice_id, error["rule_code"], error["field_name"], error["severity"], error["message"]),
            )
        if errors:
            document_needs_review = True
        status = "needs_review" if errors else "auto_approved"
        cur.execute("UPDATE invoices SET review_status=%s WHERE id=%s", (status, invoice_id))

    cur.execute(
        "UPDATE documents SET status=%s, error_message=NULL WHERE id=%s",
        ("needs_review" if document_needs_review else "completed", document_id),
    )


def process_job(cur, job):
    job_id, document_id, page_id, job_type, attempts = job
    try:
        if job_type == "split":
            _split_document(cur, document_id)
        elif job_type == "read_page":
            cur.execute(
                "UPDATE pages SET status='done' WHERE id=%s",
                (page_id,),
            )
            if cur.rowcount == 0:
                raise RuntimeError(f"Page {page_id} not found")
        elif job_type == "extract":
            _extract_page(cur, document_id, page_id)
        elif job_type == "validate":
            _validate_document(cur, document_id)
        elif job_type == "embed":
            cur.execute("SELECT content FROM pages WHERE id=%s", (page_id,))
            page = cur.fetchone()
            if not page:
                raise RuntimeError(f"Page {page_id} not found")
            cur.execute("DELETE FROM chunks WHERE page_id=%s", (page_id,))
            cur.execute(
                "INSERT INTO chunks(page_id, content, embedding) VALUES (%s,%s,NULL)",
                (page_id, (page[0] or "")[:8000]),
            )
        else:
            raise ValueError(f"Unsupported job type: {job_type}")

        finish_job(cur, job_id, "done")
    except Exception as exc:
        logger.exception("Job %s (%s) failed for document %s", job_id, job_type, document_id)
        cur.execute(
            """
            UPDATE jobs
            SET status=CASE WHEN attempts < max_attempts THEN 'queued' ELSE 'failed' END,
                run_after=now() + make_interval(secs => LEAST(60, attempts * 5)),
                locked_at=NULL, last_error=%s
            WHERE id=%s
            RETURNING status
            """,
            (str(exc)[:2000], job_id),
        )
        job_status = cur.fetchone()[0]
        if job_status == "failed":
            cur.execute(
                "UPDATE documents SET status='failed', error_message=%s WHERE id=%s",
                (str(exc)[:2000], document_id),
            )


def worker_loop():
    while True:
        try:
            with connection() as conn:
                with conn.cursor() as cur:
                    job = claim_job(cur)
                    if job:
                        process_job(cur, job)
        except Exception:
            logger.exception("Worker loop failed; will reconnect")
        time.sleep(1)


@app.on_event("startup")
def start_worker():
    threading.Thread(target=worker_loop, daemon=True, name="docintel-job-worker").start()


@app.get("/health")
def health():
    try:
        with connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
    except psycopg.Error as exc:
        logger.warning("Database health check failed: %s", exc)
        return {"status": "degraded"}
    return {"status": "ok"}
