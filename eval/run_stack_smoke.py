import json
import mimetypes
import os
import tempfile
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from run_evaluation import FIELDS, _same, generate_cases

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


def _wait_for_result(document_id: int) -> dict:
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        _, response = _request(f"{API_URL}/api/documents/{document_id}/result")
        result = json.loads(response)
        status = result["document"]["status"]
        if status not in {"queued", "processing"}:
            if status == "failed":
                raise AssertionError(f"Document {document_id} failed: {result['document']['errorMessage']}")
            return result
        time.sleep(1)
    raise TimeoutError(f"Document {document_id} did not finish within 120 seconds")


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

    fields_correct = sum(result["fields_correct"] for result in results)
    fields_total = sum(result["fields_total"] for result in results)
    report = {
        "description": "Synthetic end-to-end smoke test through API, database, worker, and extraction pipeline.",
        "results": results,
        "documents_passed": len(results),
        "fields_correct": fields_correct,
        "fields_total": fields_total,
        "field_accuracy": fields_correct / fields_total if fields_total else 0,
        "mean_end_to_end_latency_ms": round(
            sum(result["end_to_end_latency_ms"] for result in results) / len(results), 2
        ) if results else 0,
    }
    OUTPUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    markdown = [
        "# Full-stack synthetic smoke results",
        "",
        "This run uploaded synthetic invoices through the real API and verified worker completion and all eight extracted fields.",
        "",
        f"- Documents completed: {report['documents_passed']}/{len(results)}",
        f"- Exact field accuracy: {fields_correct}/{fields_total} ({report['field_accuracy']:.1%})",
        f"- Mean upload-to-result latency: {report['mean_end_to_end_latency_ms']} ms (1-second status polling interval)",
        "",
        "| Format | Result | Fields | End-to-end latency (ms) |",
        "|---|---|---:|---:|",
    ]
    for result in results:
        markdown.append(
            f"| {result['format']} | {result['status']} | "
            f"{result['fields_correct']}/{result['fields_total']} | {result['end_to_end_latency_ms']} |"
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
