import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, apiRequest, type PaginatedResponse } from "../api/client";
import { Button } from "./Button";
import { ErrorState, LoadingState } from "./PageStates";
import { TextField } from "./TextField";

type Disposition = "interested" | "follow_up" | "not_interested";
type CallState = "scheduled" | "completed" | "cancelled";
type CallEvent = {
  id: number; kind: string; previous_status: CallState; new_status: CallState;
  disposition: Disposition | ""; reason: string; actor_name: string; created_at: string;
};
type Correction = { id: number; text: string; reason: string; corrected_by_name: string; created_at: string };
type CallItem = {
  id: number; call_at: string; status: CallState; disposition: Disposition | ""; note: string;
  created_by_name: string; created_at: string; events: CallEvent[]; corrections: Correction[];
};
const dispositions: [Disposition, string][] = [
  ["interested", "Interested"], ["follow_up", "Follow-up"], ["not_interested", "Not Interested"],
];
const dispositionLabel = (value: Disposition | "") => dispositions.find(([key]) => key === value)?.[1] ?? "—";

function localDateTimeNow() {
  const now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 16);
}

export function CallTimeline({ leadId }: { leadId: number }) {
  const [data, setData] = useState<PaginatedResponse<CallItem> | null>(null);
  const [callAt, setCallAt] = useState(localDateTimeNow());
  const [status, setStatus] = useState<"scheduled" | "completed">("completed");
  const [disposition, setDisposition] = useState<Disposition | "">("");
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);

  async function load(requestedPage = page) {
    setLoading(true); setError("");
    try {
      setData(await apiRequest<PaginatedResponse<CallItem>>(`/api/leads/${leadId}/calls/?page=${requestedPage}`));
      setPage(requestedPage);
    }
    catch (requestError: unknown) { setError(requestError instanceof ApiError ? requestError.message : "Could not load call history."); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(1); }, [leadId]);

  async function createCall(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setError("");
    try {
      await apiRequest(`/api/leads/${leadId}/calls/`, {
        method: "POST",
        body: JSON.stringify({
          call_at: new Date(callAt).toISOString(), status,
          disposition: status === "completed" ? disposition : "", note,
        }),
      });
      setCallAt(localDateTimeNow()); setStatus("completed"); setDisposition(""); setNote("");
      await load(1);
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not save the call.");
    } finally { setSaving(false); }
  }

  return (
    <section className="call-timeline" aria-labelledby="call-timeline-title">
      <h2 id="call-timeline-title">Calls and notes</h2>
      <p className="page-state">Record business-relevant information only. Avoid sensitive personal details. Saved notes cannot be edited; append a correction to preserve the original.</p>
      <form className="call-entry-form" onSubmit={createCall}>
        <TextField label="Call date and time" type="datetime-local" required value={callAt} onChange={(event) => setCallAt(event.target.value)} />
        <div className="field"><label htmlFor="call-status">Activity state</label>
          <select id="call-status" value={status} onChange={(event) => setStatus(event.target.value as "scheduled" | "completed")}>
            <option value="completed">Completed</option><option value="scheduled">Scheduled</option>
          </select>
        </div>
        {status === "completed" && <div className="field"><label htmlFor="call-disposition">Disposition</label>
          <select id="call-disposition" required value={disposition} onChange={(event) => setDisposition(event.target.value as Disposition | "")}>
            <option value="">Choose an outcome</option>
            {dispositions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </div>}
        <div className="field call-note-field"><label htmlFor="call-note">Call note (optional)</label>
          <textarea id="call-note" maxLength={2000} value={note} onChange={(event) => setNote(event.target.value)} />
        </div>
        <Button type="submit" disabled={saving || (status === "completed" && !disposition)}>{saving ? "Saving…" : status === "scheduled" ? "Schedule call" : "Save call"}</Button>
      </form>
      {error && <ErrorState message={error} onRetry={() => void load()} />}
      {loading ? <LoadingState label="Loading call history…" /> : data?.results.length ? (
        <>
          <div className="call-list">{data.results.map((call) => <CallCard key={call.id} call={call} onChanged={() => load(page)} />)}</div>
          <div className="pagination-controls" aria-label="Call history pages">
            <Button type="button" variant="secondary" disabled={!data.previous || loading} onClick={() => void load(Math.max(1, page - 1))}>Previous calls</Button>
            <span>Page {page}</span>
            <Button type="button" variant="secondary" disabled={!data.next || loading} onClick={() => void load(page + 1)}>Older calls</Button>
          </div>
        </>
      ) : <p className="page-state">No calls recorded for this lead yet.</p>}
    </section>
  );
}

function CallCard({ call, onChanged }: { call: CallItem; onChanged: () => Promise<void> }) {
  const [state, setState] = useState<"completed" | "cancelled">("completed");
  const [disposition, setDisposition] = useState<Disposition | "">("");
  const [reason, setReason] = useState("");
  const [correction, setCorrection] = useState("");
  const [correctionReason, setCorrectionReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function changeState(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      await apiRequest(`/api/calls/${call.id}/state/`, {
        method: "POST",
        body: JSON.stringify({ expected_status: "scheduled", new_status: state, disposition: state === "completed" ? disposition : "", reason }),
      });
      await onChanged();
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not update the call.");
    } finally { setBusy(false); }
  }

  async function addCorrection(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      await apiRequest(`/api/calls/${call.id}/corrections/`, {
        method: "POST", body: JSON.stringify({ text: correction, reason: correctionReason }),
      });
      setCorrection(""); setCorrectionReason(""); await onChanged();
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not append the correction.");
    } finally { setBusy(false); }
  }

  return (
    <article className="call-card">
      <div className="call-card-heading"><strong>{new Date(call.call_at).toLocaleString()}</strong><span>{call.status}</span></div>
      {call.status === "completed" && <p className="call-disposition">Disposition: {dispositionLabel(call.disposition)}</p>}
      <p className="call-attribution">Recorded by {call.created_by_name} · {new Date(call.created_at).toLocaleString()}</p>
      {call.note && <div className="call-note"><strong>Original note</strong><p>{call.note}</p></div>}
      {call.corrections.map((item) => <div className="call-correction" key={item.id}>
        <strong>Correction · {item.corrected_by_name} · {new Date(item.created_at).toLocaleString()}</strong>
        <p>{item.text}</p>{item.reason && <small>{item.reason}</small>}
      </div>)}
      {call.events.length > 1 && <details className="call-audit"><summary>Activity history</summary><ol>
        {call.events.map((event) => <li key={event.id}>{event.kind === "created" ? "Call recorded" : `${event.previous_status} → ${event.new_status}`}
          {event.disposition && ` · ${dispositionLabel(event.disposition)}`} · {event.actor_name} · {new Date(event.created_at).toLocaleString()}{event.reason && ` · ${event.reason}`}</li>)}
      </ol></details>}
      {call.status === "scheduled" && <form className="call-action-form" onSubmit={changeState}>
        <h3>Update scheduled call</h3>
        <div className="field"><label htmlFor={`call-state-${call.id}`}>New state</label>
          <select id={`call-state-${call.id}`} value={state} onChange={(event) => setState(event.target.value as "completed" | "cancelled")}>
            <option value="completed">Completed</option><option value="cancelled">Cancelled</option>
          </select>
        </div>
        {state === "completed" && <div className="field"><label htmlFor={`call-result-${call.id}`}>Disposition</label>
          <select id={`call-result-${call.id}`} required value={disposition} onChange={(event) => setDisposition(event.target.value as Disposition | "")}>
            <option value="">Choose an outcome</option>{dispositions.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
          </select>
        </div>}
        <TextField label="Reason for status change" required maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} />
        <Button type="submit" disabled={busy || !reason.trim() || (state === "completed" && !disposition)}>Save call state</Button>
      </form>}
      <details className="call-correction-details"><summary>Append a note correction</summary>
        <form className="call-correction-form" onSubmit={addCorrection}>
          <div className="field"><label htmlFor={`correction-${call.id}`}>Correction text</label>
            <textarea id={`correction-${call.id}`} required maxLength={2000} value={correction} onChange={(event) => setCorrection(event.target.value)} />
          </div>
          <TextField label="Correction reason (optional)" maxLength={500} value={correctionReason} onChange={(event) => setCorrectionReason(event.target.value)} />
          <Button type="submit" variant="secondary" disabled={busy || !correction.trim()}>Append correction</Button>
        </form>
      </details>
      {error && <ErrorState message={error} />}
    </article>
  );
}
