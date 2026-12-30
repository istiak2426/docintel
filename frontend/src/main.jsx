import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? "http://localhost:8080/api" : "/api");
const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === "true";
const DEMO_DOCUMENT = {
  id: 1,
  fileName: "sample-invoice.csv",
  status: "completed",
  createdAt: "2026-12-01T00:00:00Z",
};
const DEMO_RESULT = {
  document: DEMO_DOCUMENT,
  invoices: [{
    id: 1,
    pageFrom: 1,
    pageTo: 1,
    invoiceNumber: "SAMPLE-INV-001",
    invoiceDate: "2026-12-01",
    supplierName: "Demo Supplier Ltd",
    customerName: "Demo Customer Ltd",
    subtotal: 120,
    tax: 18,
    total: 138,
    currency: "BDT",
    reviewStatus: "needs_review",
    lineItems: [{
      lineNo: 1,
      description: "Synthetic sample service",
      quantity: 2,
      unitPrice: 50,
      amount: 100,
    }],
    validationErrors: [{
      ruleCode: "line_item_subtotal_mismatch",
      fieldName: "subtotal",
      severity: "warning",
      message: "Sample only: line-item amount does not match the invoice subtotal.",
    }],
  }],
};

function App() {
  const [files, setFiles] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [uploadResults, setUploadResults] = useState([]);
  const [actionError, setActionError] = useState("");
  const [documents, setDocuments] = useState(DEMO_MODE ? [DEMO_DOCUMENT] : []);
  const [selected, setSelected] = useState(DEMO_MODE ? DEMO_DOCUMENT.id : null);
  const [result, setResult] = useState(DEMO_MODE ? DEMO_RESULT : null);
  const [query, setQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);

  async function loadDocument(id) {
    if (DEMO_MODE) {
      if (id === DEMO_DOCUMENT.id) {
        setSelected(id);
        setResult(DEMO_RESULT);
      }
      return;
    }
    setSelected(id);
    const response = await fetch(`${API}/documents/${id}/result`);
    if (response.ok) setResult(await response.json());
  }

  async function loadDocuments() {
    if (DEMO_MODE) return;
    const response = await fetch(`${API}/documents`);
    if (response.ok) setDocuments(await response.json());
  }

  async function upload(event) {
    event.preventDefault();
    if (DEMO_MODE) return;
    if (!files.length) return;
    const fileInput = event.currentTarget.querySelector('input[type="file"]');
    setUploading(true);
    setUploadResults([]);
    const results = [];
    let firstDocumentId = null;
    for (const file of files) {
      const form = new FormData();
      form.append("file", file);
      try {
        const response = await fetch(`${API}/documents`, { method: "POST", body: form });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          results.push({ fileName: file.name, error: data.error || `Upload failed (${response.status}).` });
          continue;
        }
        results.push({ fileName: file.name, documentId: data.id });
        firstDocumentId ??= data.id;
      } catch (error) {
        results.push({ fileName: file.name, error: error.message || "Upload failed." });
      }
    }
    setUploadResults(results);
    setFiles([]);
    if (fileInput) fileInput.value = "";
    try {
      await loadDocuments();
      if (firstDocumentId) await loadDocument(firstDocumentId);
    } finally {
      setUploading(false);
    }
  }

  async function refresh() {
    if (!selected) return;
    await loadDocument(selected);
  }

  async function retry() {
    if (!selected || DEMO_MODE) return;
    try {
      const response = await fetch(`${API}/documents/${selected}/retry`, { method: "POST" });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.error || `Retry failed (${response.status}).`);
      }
      setActionError("");
      await refresh();
    } catch (error) {
      setActionError(error.message || "Retry failed.");
    }
  }

  async function correct(invoiceId, fields) {
    if (DEMO_MODE) throw new Error("Corrections are disabled in this static demo.");
    const response = await fetch(`${API}/invoices/${invoiceId}/correction`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(fields),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.error || `Correction failed (${response.status}).`);
    }
    await refresh();
  }

  async function search(event) {
    event.preventDefault();
    if (DEMO_MODE) {
      const term = query.trim().toLowerCase();
      const searchable = `${DEMO_DOCUMENT.fileName} SAMPLE-INV-001 Demo Supplier Ltd Demo Customer Ltd Synthetic sample service`.toLowerCase();
      setSearchResults(!term || searchable.includes(term)
        ? [{ documentId: DEMO_DOCUMENT.id, fileName: DEMO_DOCUMENT.fileName, excerpt: "Synthetic sample invoice for demonstration only." }]
        : []);
      return;
    }
    const response = await fetch(`${API}/documents?q=${encodeURIComponent(query)}`);
    setSearchResults(response.ok ? await response.json() : []);
  }

  useEffect(() => {
    if (DEMO_MODE) return;
    loadDocuments();
  }, []);

  useEffect(() => {
    if (!selected || DEMO_MODE) return;
    const timer = setInterval(refresh, 3000);
    return () => clearInterval(timer);
  }, [selected]);

  return (
    <main>
      <header>
        <div>
          <span className="brand-mark">DI</span>
          <h1>DocIntel</h1>
        </div>
        <span className="environment">{DEMO_MODE ? "Free static demo" : "Local workspace"}</span>
      </header>

      {DEMO_MODE && (
        <aside className="demo-notice" role="status">
          Static demo with synthetic sample data only. Uploads, live extraction, and corrections are disabled.
        </aside>
      )}

      <section className="workspace">
        <div className="panel upload-panel">
          <h2>{DEMO_MODE ? "Sample document" : "Upload document"}</h2>
          <form onSubmit={upload}>
            <label className="drop-zone">
              <input disabled={DEMO_MODE} type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.bmp,.txt,.csv,.xlsx,.xlsm,.xls" onChange={e => setFiles(Array.from(e.target.files || []))} />
              <strong>{DEMO_MODE ? "Uploads disabled" : files.length ? `${files.length} document${files.length === 1 ? "" : "s"} selected` : "Choose documents"}</strong>
              <span>{DEMO_MODE ? "Explore the synthetic invoice shown here." : "PDF, image, text, CSV or spreadsheet; select multiple files"}</span>
            </label>
            <button disabled={DEMO_MODE || !files.length || uploading}>{DEMO_MODE ? "Processing unavailable" : uploading ? "Uploading…" : "Process documents"}</button>
          </form>
          {uploadResults.length > 0 && (
            <ul className="upload-results">
              {uploadResults.map((item, index) => (
                <li key={`${item.fileName}-${index}`} className={item.error ? "upload-error" : ""}>
                  {item.error ? `${item.fileName}: ${item.error}` : `${item.fileName}: queued as #${item.documentId}`}
                </li>
              ))}
            </ul>
          )}

          <form className="search" onSubmit={search}>
            <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search extracted text" />
            <button type="submit">Search</button>
          </form>
          {searchResults.length > 0 && (
            <div className="search-results">
              {searchResults.map(item => (
                <button key={item.documentId} onClick={() => loadDocument(item.documentId)}>
                  <strong>{item.fileName}</strong>
                  <span>{item.excerpt}</span>
                </button>
              ))}
            </div>
          )}
          <div className="recent-documents">
            <h3>Recent documents</h3>
            {documents.map(document => (
              <button key={document.id} onClick={() => loadDocument(document.id)}>
                <strong>{document.fileName}</strong>
                <span className={`status ${document.status}`}>{document.status}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="panel result-panel">
          {!result ? (
            <div className="empty">
              <div className="empty-icon">⌁</div>
              <h2>No document selected</h2>
              <p>Upload a document to inspect extraction and validation results.</p>
            </div>
          ) : (
            <>
              <div className="result-header">
                <div>
                  <p className="eyebrow">Document #{result.document.id}</p>
                  <h2>{result.document.fileName}</h2>
                </div>
                <div className="actions">
                  <span className={`status ${result.document.status}`}>{result.document.status}</span>
                  {!DEMO_MODE && result.document.status === "failed" && <button onClick={retry}>Retry</button>}
                </div>
              </div>
              {actionError && <p className="upload-error">{actionError}</p>}

              {result.invoices.length === 0 ? (
                <div className="waiting">
                  <div className="spinner" />
                  <p>Waiting for the worker to finish extraction…</p>
                </div>
              ) : result.invoices.map(invoice => (
                <Invoice key={invoice.id} invoice={invoice} onCorrect={correct} readOnly={DEMO_MODE} />
              ))}
            </>
          )}
        </div>
      </section>
    </main>
  );
}

function Invoice({ invoice, onCorrect, readOnly = false }) {
  const [editing, setEditing] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [fields, setFields] = useState({
    invoice_number: invoice.invoiceNumber || "",
    invoice_date: invoice.invoiceDate || "",
    supplier_name: invoice.supplierName || "",
    customer_name: invoice.customerName || "",
    subtotal: invoice.subtotal ?? "",
    tax: invoice.tax ?? "",
    total: invoice.total || "",
    currency: invoice.currency || "",
  });

  async function save() {
    try {
      await onCorrect(invoice.id, Object.fromEntries(Object.entries(fields).filter(([, value]) => value !== "")));
      setSaveError("");
      setEditing(false);
    } catch (error) {
      setSaveError(error.message || "Could not save the correction.");
    }
  }

  return (
    <article className="invoice">
      <div className="invoice-heading">
        <h3>Invoice {invoice.invoiceNumber || "unidentified"}</h3>
        <span className={`review ${invoice.reviewStatus}`}>{invoice.reviewStatus}</span>
      </div>
      {editing ? (
        <div className="fields">
          {Object.keys(fields).map(field => (
            <label key={field}>
              {field.replaceAll("_", " ")}
              <input value={fields[field]} onChange={e => setFields({ ...fields, [field]: e.target.value })} />
            </label>
          ))}
          <button onClick={save}>Save correction</button>
        </div>
      ) : (
        <div className="fields">
          <Data label="Invoice date" value={invoice.invoiceDate} />
          <Data label="Supplier" value={invoice.supplierName} />
          <Data label="Customer" value={invoice.customerName} />
          <Data label="Subtotal" value={invoice.subtotal} />
          <Data label="Tax" value={invoice.tax} />
          <Data label="Total" value={invoice.total} />
          <Data label="Currency" value={invoice.currency} />
          {!readOnly && <button onClick={() => setEditing(true)}>Correct fields</button>}
        </div>
      )}
      {saveError && <p className="upload-error">{saveError}</p>}
      {invoice.lineItems?.length > 0 && (
        <div className="line-items">
          <h4>Line items</h4>
          <table>
            <thead><tr><th>Description</th><th>Qty</th><th>Unit price</th><th>Amount</th></tr></thead>
            <tbody>{invoice.lineItems.map(item => (
              <tr key={item.lineNo}>
                <td>{item.description}</td><td>{item.quantity}</td><td>{item.unitPrice ?? "—"}</td><td>{item.amount}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      {invoice.validationErrors?.length > 0 && (
        <div className="validation-errors">
          <strong>Review required</strong>
          <ul>{invoice.validationErrors.map((error, index) => (
            <li key={`${error.ruleCode}-${index}`}>{error.message}</li>
          ))}</ul>
        </div>
      )}
    </article>
  );
}

function Data({ label, value }) {
  return <div className="data"><span>{label}</span><strong>{value ?? "—"}</strong></div>;
}

createRoot(document.getElementById("root")).render(<App />);
