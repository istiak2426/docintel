# Full-stack synthetic smoke results

This run uploaded synthetic invoices through the real API and verified worker completion and all eight extracted fields.

- Documents completed: 6/6
- Exact field accuracy: 48/48 (100.0%)
- Mean upload-to-result latency: 5821.43 ms (1-second status polling interval)

| Format | Result | Fields | End-to-end latency (ms) |
|---|---|---:|---:|
| pdf_digital | completed | 8/8 | 4464.94 |
| pdf_scanned_ocr | completed | 8/8 | 8119.25 |
| image_ocr | completed | 8/8 | 6105.75 |
| excel_xlsx | completed | 8/8 | 5091.11 |
| excel_xls | completed | 8/8 | 5075.71 |
| csv | completed | 8/8 | 6071.81 |

Synthetic data only; this small smoke run is not a representative accuracy or capacity benchmark.
