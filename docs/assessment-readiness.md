# Assessment readiness

This checklist maps the current prototype to the supplied AI Engineer assessment. It is intentionally candid; synthetic test success is not evidence of production-scale accuracy.

| Assessment area | Current status |
|---|---|
| PDF, image, Excel, CSV processing | Implemented for digital/multi-page PDFs, scanned PDF pages, raster images, `.xlsx`/`.xls` sheets, and CSV. OCR includes contrast normalization and small-image upscaling. Corrupt PDFs fail through the job retry path. |
| Multiple documents | The UI supports selecting multiple files and uploads them sequentially through the single-document API. |
| Invoice fields | Rule-based extraction returns the requested header fields when recognizable; unmatched values remain null. Line items are extracted only from clearly delimited tables. |
| Validation | Missing-field flags, subtotal/tax/total arithmetic, line-item arithmetic/subtotal checks, and duplicate supplier/invoice-number checks are implemented. |
| Backend and worker | ASP.NET REST API, PostgreSQL job queue, Python OCR/parser worker, status/results, correction, retry, and keyword search are implemented. |
| Database and search | PostgreSQL stores documents, pages, invoices, line items, jobs, errors, corrections, and processing metadata. Search is keyword full-text only; semantic embeddings are not implemented. |
| Frontend | React upload/status/results/search/correction UI displays line items and validation findings. |
| AI extraction | **Not satisfied as an AI-model requirement.** The user chose local-only processing; the extractor is deterministic rules, not a trained or generative model. Do not describe it as LLM-powered. |
| Automated testing and evaluation | Worker tests and a synthetic six-format evaluation cover parser/extractor/validator behavior. Full-stack smoke exercises API, worker, duplicates, invalid files, and retry behavior. There is no representative labeled customer dataset or 1,000-page/load benchmark. |
| Walkthrough | A guide exists; the actual recording is still required. |
| Candidate materials | Updated CV, portfolio selection/access, academic reference, professional reference, and form submission must be supplied/completed by the candidate. |
| Security | No authentication, TLS, malware scanning, or tenant isolation. Do not expose to the public internet or process confidential documents. |

Before submission, review the latest measured run in `../eval/test-results.md`, record the walkthrough, ensure the reviewers can read the private Git repository, and complete the requested CV/reference form using accurate candidate-provided information.
