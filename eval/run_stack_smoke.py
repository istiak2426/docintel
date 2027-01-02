import json
import mimetypes
import os
import tempfile
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from run_evaluation import FIELDS, _expected, _make_csv, _same, generate_cases

API_URL = os.getenv("DOCINTEL_API_URL", "http://localhost:8080").rstrip("/")
OUTPUT = Path("/eval/stack-smoke.json")


def _request(url: str, data: bytes | None = None, headers: dict[str, str] | None = None):
    request = Request(url, data=data, headers=headers or {})
    with urlopen(request, timeout=10) as response:
        return response.status, response.read()


def _upload(path: Path) -> int:
    boundary = f"----DocIntel{uuid.uuid4().hex}"
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    status, response = _request(
        f"{API_URL}/api/documents",
        body,
        {"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    if status != 202:
        raise AssertionError(f"Upload returned HTTP {status}: {response.decode(errors='replace')}")
    return json.loads(response)["id"]


def _wait_for_result(document_id: int, allow_failure: bool = False) -> dict:
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        _, response = _request(f"{API_URL}/api/documents/{document_id}/result")
        result = json.loads(response)
        status = result["document"]["status"]
        if status not in {"queued", "processing"}:
            if status == "failed" and not allow_failure:
                raise AssertionError(f"Document {document_id} failed: {result['document']['errorMessage']}")
            return result
        time.sleep(1)
    raise TimeoutError(f"Document {document_id} did not finish within 120 seconds")


def _assert_unsupported_upload_rejected(temp: Path):
    path = temp / "unsupported.doc"
    path.write_bytes(b"not supported")
    boundary = f"----DocIntel{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    try:
        status, _ = _request(
            f"{API_URL}/api/documents",
            body,
            {"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
    except HTTPError as exc:
        if exc.code == 400:
            return
        raise AssertionError(f"Unsupported upload returned HTTP {exc.code}, expected 400") from exc
    raise AssertionError(f"Unsupported upload unexpectedly returned HTTP {status}")


def _assert_duplicate_detection(temp: Path, run_id: str) -> list[dict]:
    expected = _expected(f"DUPLICATE-{run_id}", "Duplicate Test Supplier")
    paths = [temp / "duplicate-a.csv", temp / "duplicate-b.csv"]
    ids = []
    for path, suffix in zip(paths, ("a", "b")):
        _make_csv(path, expected, f"{run_id}-{suffix}")
        ids.append(_upload(path))

    results = []
    for document_id in ids:
        result = _wait_for_result(document_id)
        invoice = result["invoices"][0]
        if result["document"]["status"] != "needs_review":
            raise AssertionError(f"Duplicate document {document_id} was not flagged for review.")
        if not any(error["ruleCode"] == "duplicate_invoice" for error in invoice["validationErrors"]):
            raise AssertionError(f"Duplicate invoice error missing from document {document_id}.")
        actual_fields = {
            "invoice_number": invoice["invoiceNumber"],
            "invoice_date": invoice["invoiceDate"],
            "supplier_name": invoice["supplierName"],
            "customer_name": invoice["customerName"],
            "subtotal": invoice["subtotal"],
            "tax": invoice["tax"],
            "total": invoice["total"],
            "currency": invoice["currency"],
            "line_items": invoice["lineItems"],
        }
        matches = [field for field in FIELDS if _same(field, expected[field], actual_fields[field])]
        if len(matches) != len(FIELDS):
            raise AssertionError(
                f"Duplicate case: only {len(matches)}/{len(FIELDS)} fields matched; "
                f"expected={expected}, actual={actual_fields}"
            )
        results.append(
            {
                "format": "duplicate_invoice",
                "document_id": document_id,
                "status": result["document"]["status"],
                "fields_correct": len(matches),
                "fields_total": len(FIELDS),
                "end_to_end_latency_ms": None,
            }
        )
    return results


def _assert_corrupt_upload_fails_and_retries(temp: Path) -> dict:
    path = temp / "corrupted.pdf"
    path.write_bytes(b"not a valid PDF")
    document_id = _upload(path)
    failed = _wait_for_result(document_id, allow_failure=True)
    if failed["document"]["status"] != "failed":
        raise AssertionError(f"Corrupt PDF ended with status {failed['document']['status']}, expected failed.")

    status, response = _request(f"{API_URL}/api/documents/{document_id}/retry", data=b"")
    if status != 202 or json.loads(response)["status"] != "queued":
        raise AssertionError(f"Failed document retry returned HTTP {status}: {response!r}")
    retried = _wait_for_result(document_id, allow_failure=True)
    if retried["document"]["status"] != "failed":
        raise AssertionError(f"Corrupt PDF retry ended with status {retried['document']['status']}, expected failed.")
    return {
        "document_id": document_id,
        "initial_status": failed["document"]["status"],
        "retry_status": retried["document"]["status"],
        "retry_endpoint_accepted": True,
    }


def main():
    results = []
    deadline = time.monotonic() + 45
    while True:
        try:
            _request(f"{API_URL}/api/health")
            break
        except URLError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)

    with tempfile.TemporaryDirectory(prefix="docintel-stack-smoke-") as temp_dir:
        for format_name, path, expected in generate_cases(Path(temp_dir), uuid.uuid4().hex[:8]):
            started = time.perf_counter()
            document_id = _upload(path)
            result = _wait_for_result(document_id)
            elapsed_ms = (time.perf_counter() - started) * 1000
            if not result["invoices"]:
                raise AssertionError(f"{format_name}: no invoice was extracted")
            actual = result["invoices"][0]
            actual_fields = {
                "invoice_number": actual["invoiceNumber"],
                "invoice_date": actual["invoiceDate"],
                "supplier_name": actual["supplierName"],
                "customer_name": actual["customerName"],
                "subtotal": actual["subtotal"],
                "tax": actual["tax"],
                "total": actual["total"],
                "currency": actual["currency"],
                "line_items": actual.get("lineItems", []),
            }
            matches = [field for field in FIELDS if _same(field, expected[field], actual_fields[field])]
            if len(matches) != len(FIELDS):
                raise AssertionError(
                    f"{format_name}: only {len(matches)}/{len(FIELDS)} fields matched; "
                    f"expected={expected}, actual={actual_fields}"
                )
            results.append(
                {
                    "format": format_name,
                    "document_id": document_id,
                    "status": result["document"]["status"],
                    "fields_correct": len(matches),
                    "fields_total": len(FIELDS),
                    "end_to_end_latency_ms": round(elapsed_ms, 2),
                }
            )

        _assert_unsupported_upload_rejected(Path(temp_dir))
        run_id = uuid.uuid4().hex[:8]
        results.extend(_assert_duplicate_detection(Path(temp_dir), run_id))
        corrupt_check = _assert_corrupt_upload_fails_and_retries(Path(temp_dir))

    fields_correct = sum(result["fields_correct"] for result in results)
    fields_total = sum(result["fields_total"] for result in results)
    valid_documents_passed = len(results)
    report = {
        "description": "Synthetic end-to-end smoke test through API, database, worker, and extraction pipeline.",
        "results": results,
        "documents_tested": valid_documents_passed,
        "documents_passed": valid_documents_passed,
        "documents_failed": 0,
        "document_success_rate": 1.0 if valid_documents_passed else 0,
        "document_failure_rate": 0.0 if valid_documents_passed else 1.0,
        "fields_correct": fields_correct,
        "fields_total": fields_total,
        "field_accuracy": fields_correct / fields_total if fields_total else 0,
        "unsupported_upload_rejected": True,
        "corrupt_document_failure_and_retry": corrupt_check,
        "mean_end_to_end_latency_ms": round(
            sum(result["end_to_end_latency_ms"] or 0 for result in results if result["end_to_end_latency_ms"] is not None)
            / sum(result["end_to_end_latency_ms"] is not None for result in results), 2
        ) if any(result["end_to_end_latency_ms"] is not None for result in results) else 0,
    }
    OUTPUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    markdown = [
        "# Full-stack synthetic smoke results",
        "",
        "This run uploaded synthetic invoices through the real API and verified worker completion and all eight extracted fields.",
        "",
        f"- Valid documents processed: {report['documents_passed']}/{report['documents_tested']} "
        f"({report['document_success_rate']:.1%} success, {report['document_failure_rate']:.1%} failure)",
        f"- Exact field accuracy: {fields_correct}/{fields_total} ({report['field_accuracy']:.1%})",
        f"- Mean upload-to-result latency: {report['mean_end_to_end_latency_ms']} ms (1-second status polling interval)",
        f"- Failure handling: unsupported extension rejected; corrupt PDF failed and retry endpoint accepted "
        f"(then failed again, as expected).",
        "",
        "| Format | Result | Fields | End-to-end latency (ms) |",
        "|---|---|---:|---:|",
    ]
    for result in results:
        markdown.append(
            f"| {result['format']} | {result['status']} | "
            f"{result['fields_correct']}/{result['fields_total']} | "
            f"{result['end_to_end_latency_ms'] if result['end_to_end_latency_ms'] is not None else 'n/a'} |"
        )
    markdown.extend(
        [
            "",
            "Synthetic data only; this small smoke run is not a representative accuracy or capacity benchmark.",
            "",
        ]
    )
    OUTPUT.with_suffix(".md").write_text("\n".join(markdown), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
