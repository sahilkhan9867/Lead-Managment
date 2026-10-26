import { useEffect, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import { ApiError, apiRequest } from "../api/client";
import { Button } from "./Button";
import { ErrorState, LoadingState } from "./PageStates";

type FileInfo = { headers: string[]; sample_rows: string[][]; row_count: number };
type RowResult = { row_number: number; status: "accepted" | "rejected" | "duplicate"; reason: string; lead?: number | null };
type Preview = { counts: Record<RowResult["status"], number>; rows: RowResult[]; rows_truncated: boolean };
type Batch = { id: number; filename: string; uploaded_by: string; created_at: string; accepted_count: number; rejected_count: number; duplicate_count: number; rows: RowResult[] };
type BatchList = { count: number; results: Omit<Batch, "rows">[] };

const fields = [
  ["contact_name", "Contact name"], ["business_email", "Business email"], ["phone", "Phone"],
  ["company_name", "Company name"], ["company_domain", "Company domain"], ["designation", "Designation"],
  ["city", "City"], ["country", "Country"], ["industry", "Industry"], ["source", "Source"],
  ["logistics_needs", "Logistics needs"], ["trade_lanes", "Trade lanes"],
];

function formFor(file: File, mapping?: Record<string, string>, key?: string) {
  const form = new FormData();
  form.append("file", file);
  if (mapping) form.append("mapping", JSON.stringify(mapping));
  if (key) form.append("idempotency_key", key);
  return form;
}

function guessField(header: string): string {
  const normalized = header.toLowerCase().replace(/[^a-z]/g, "");
  const aliases: Record<string, string[]> = {
    contact_name: ["name", "contact", "contactname", "leadname", "fullname"],
    business_email: ["email", "businessemail", "workemail"], phone: ["phone", "telephone", "mobile"],
    company_name: ["company", "companyname", "organization", "organisation"],
    company_domain: ["domain", "companydomain", "website"], designation: ["title", "designation", "jobtitle"],
    city: ["city"], country: ["country"], industry: ["industry"], source: ["source", "campaign"],
    logistics_needs: ["logisticsneeds", "needs"], trade_lanes: ["tradelanes", "lanes"],
  };
  return Object.entries(aliases).find(([, values]) => values.includes(normalized))?.[0] ?? "";
}

export function LeadImport() {
  const [file, setFile] = useState<File | null>(null);
  const [fileInfo, setFileInfo] = useState<FileInfo | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<Preview | null>(null);
  const [batch, setBatch] = useState<Batch | null>(null);
  const [history, setHistory] = useState<BatchList["results"]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const idempotencyKey = useRef(crypto.randomUUID());

  async function loadHistory() {
    try {
      const result = await apiRequest<BatchList>("/api/imports/");
      setHistory(result.results);
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not load import history.");
    }
  }

  useEffect(() => { void loadHistory(); }, []);

  function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0] ?? null;
    setFile(chosen); setFileInfo(null); setPreview(null); setBatch(null); setError("");
    idempotencyKey.current = crypto.randomUUID();
  }

  async function readFile() {
    if (!file) return;
    setLoading(true); setError("");
    try {
      const info = await apiRequest<FileInfo>("/api/imports/preview/", { method: "POST", body: formFor(file) });
      setFileInfo(info);
      const nextMapping: Record<string, string> = {};
      for (const header of info.headers) {
        const field = guessField(header);
        if (field && !Object.values(nextMapping).includes(header)) nextMapping[field] = header;
      }
      setMapping(nextMapping);
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not read the file.");
    } finally { setLoading(false); }
  }

  async function previewImport() {
    if (!file) return;
    setLoading(true); setError(""); setPreview(null);
    try {
      setPreview(await apiRequest<Preview>("/api/imports/preview/", { method: "POST", body: formFor(file, mapping) }));
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not preview these rows.");
    } finally { setLoading(false); }
  }

  async function commitImport() {
    if (!file) return;
    setLoading(true); setError("");
    try {
      const result = await apiRequest<Batch>("/api/imports/commit/", {
        method: "POST", body: formFor(file, mapping, idempotencyKey.current),
      });
      setBatch(result); idempotencyKey.current = crypto.randomUUID(); await loadHistory();
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not import this file.");
    } finally { setLoading(false); }
  }

  async function openBatch(id: number) {
    setLoading(true); setError("");
    try { setBatch(await apiRequest<Batch>(`/api/imports/${id}/`)); }
    catch (requestError: unknown) { setError(requestError instanceof ApiError ? requestError.message : "Could not load the import report."); }
    finally { setLoading(false); }
  }

  return (
    <section className="lead-import" aria-labelledby="import-title">
      <div className="directory-heading">
        <div><p className="eyebrow">Lead operations</p><h1 id="import-title">Import leads</h1></div>
        <Button type="button" variant="secondary" onClick={() => { window.location.href = "/"; }}>Back to leads</Button>
      </div>
      <p className="page-state">Upload CSV or XLSX files up to 5 MB and 5,000 rows. Files are parsed temporarily and discarded; import reports retain row numbers and outcomes, not source row contents.</p>
      <div className="import-upload">
        <label className="field">CSV or XLSX file<input type="file" accept=".csv,.xlsx" onChange={chooseFile} /></label>
        <Button type="button" variant="secondary" disabled={!file || loading} onClick={() => void readFile()}>Read file</Button>
      </div>
      {file && <p className="page-state">Selected: {file.name}</p>}
      {fileInfo && <>
        <p className="page-state">{fileInfo.row_count} non-empty data rows found. Map each field to a source column.</p>
        <div className="import-mapping">
          {fields.map(([key, label]) => <label className="field" key={key}>{label}
            <select value={mapping[key] ?? ""} onChange={(event) => { setMapping((current) => ({ ...current, [key]: event.target.value })); setPreview(null); }}>
              <option value="">Not mapped</option>
              {fileInfo.headers.map((header) => <option value={header} key={header}>{header}</option>)}
            </select>
          </label>)}
        </div>
        <div className="company-actions"><Button type="button" variant="secondary" disabled={loading} onClick={() => void previewImport()}>Preview and validate</Button>
          {preview && preview.counts.accepted > 0 && <Button type="button" disabled={loading} onClick={() => void commitImport()}>Import {preview.counts.accepted} rows</Button>}
        </div>
      </>}
      {error && <ErrorState message={error} />}
      {loading && <LoadingState label="Processing import…" />}
      {preview && <div className="import-report" aria-live="polite">
        <h2>Preview results</h2><p>{preview.counts.accepted} ready · {preview.counts.duplicate} duplicates · {preview.counts.rejected} rejected</p>
        {preview.rows_truncated && <p className="page-state">Showing the first 100 row results. The import report will include all rows.</p>}
        <ReportRows rows={preview.rows} />
      </div>}
      {batch && <div className="import-report" aria-live="polite">
        <h2>Import report #{batch.id}</h2>
        <p>{batch.accepted_count} accepted · {batch.duplicate_count} duplicates · {batch.rejected_count} rejected</p>
        <p className="page-state">Uploaded by {batch.uploaded_by} · {new Date(batch.created_at).toLocaleString()}</p>
        <ReportRows rows={batch.rows} />
      </div>}
      <div className="import-history"><h2>Recent imports</h2>
        {history.length ? history.map((item) => <button className="import-history-item" key={item.id} type="button" onClick={() => void openBatch(item.id)}>
          #{item.id} · {item.filename} · {item.accepted_count} accepted / {item.duplicate_count} duplicates / {item.rejected_count} rejected
        </button>) : <p className="page-state">No previous imports.</p>}
      </div>
    </section>
  );
}

function ReportRows({ rows }: { rows: RowResult[] }) {
  return <div className="table-scroll"><table><thead><tr><th>File row</th><th>Result</th><th>Details</th></tr></thead>
    <tbody>{rows.map((row) => <tr key={row.row_number}><td>{row.row_number}</td><td>{row.status}</td><td>{row.reason}</td></tr>)}</tbody>
  </table></div>;
}
