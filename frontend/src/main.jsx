import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

const API = "http://localhost:8080/api";

function App() {
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [documents, setDocuments] = useState([]);
  const [selected, setSelected] = useState(null);
  const [result, setResult] = useState(null);
  const [query, setQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);

  async function loadDocument(id) {
    setSelected(id);
    const response = await fetch(`${API}/documents/${id}/result`);
    if (response.ok) setResult(await response.json());
  }

  async function loadDocuments() {
    const response = await fetch(`${API}/documents`);
    if (response.ok) setDocuments(await response.json());
  }

  async function upload(event) {
    event.preventDefault();
    if (!file) return;
    setUploading(true);
    const form = new FormData();
    form.append("file", file);
    const response = await fetch(`${API}/documents`, { method: "POST", body: form });
    if (response.ok) {
      const data = await response.json();
      await loadDocument(data.id);
      await loadDocuments();
    }
    setUploading(false);
  }

  async function refresh() {
    if (!selected) return;
    await loadDocument(selected);
  }

  async function retry() {
    if (!selected) return;
    await fetch(`${API}/documents/${selected}/retry`, { method: "POST" });
    await refresh();
  }

  async function correct(invoiceId, fields) {
    await fetch(`${API}/invoices/${invoiceId}/correction`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(fields),
    });
    await refresh();
  }

  async function search(event) {
    event.preventDefault();
    const response = await fetch(`${API}/documents?q=${encodeURIComponent(query)}`);
    setSearchResults(response.ok ? await response.json() : []);
  }

  useEffect(() => {
    loadDocuments();
  }, []);

  useEffect(() => {
    if (!selected) return;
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
        <span className="environment">Local workspace</span>
      </header>

      <section className="workspace">
        <div className="panel upload-panel">
          <h2>Upload document</h2>
          <form onSubmit={upload}>
            <label className="drop-zone">
              <input type="file" accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.bmp,.txt,.csv,.xlsx,.xlsm,.xls" onChange={e => setFile(e.target.files[0])} />
              <strong>{file ? file.name : "Choose a document"}</strong>
              <span>PDF, image, text, CSV or spreadsheet</span>
            </label>
            <button disabled={!file || uploading}>{uploading ? "Uploading…" : "Process document"}</button>
          </form>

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
                  {result.document.status === "failed" && <button onClick={retry}>Retry</button>}
                </div>
              </div>

              {result.invoices.length === 0 ? (
                <div className="waiting">
                  <div className="spinner" />
                  <p>Waiting for the worker to finish extraction…</p>
                </div>
              ) : result.invoices.map(invoice => (
                <Invoice key={invoice.id} invoice={invoice} onCorrect={correct} />
              ))}
            </>
          )}
        </div>
      </section>
    </main>
  );
}

function Invoice({ invoice, onCorrect }) {
  const [editing, setEditing] = useState(false);
  const [fields, setFields] = useState({
    invoice_number: invoice.invoiceNumber || "",
    supplier_name: invoice.supplierName || "",
    customer_name: invoice.customerName || "",
    total: invoice.total || "",
  });

  function save() {
    onCorrect(invoice.id, Object.fromEntries(Object.entries(fields).filter(([, value]) => value !== "")));
    setEditing(false);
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
          <Data label="Supplier" value={invoice.supplierName} />
          <Data label="Customer" value={invoice.customerName} />
          <Data label="Total" value={invoice.total} />
          <button onClick={() => setEditing(true)}>Correct fields</button>
        </div>
      )}
    </article>
  );
}

function Data({ label, value }) {
  return <div className="data"><span>{label}</span><strong>{value ?? "—"}</strong></div>;
}

createRoot(document.getElementById("root")).render(<App />);
