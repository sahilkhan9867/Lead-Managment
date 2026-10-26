import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, apiRequest, type PaginatedResponse } from "../api/client";
import { Button } from "./Button";
import { ErrorState, LoadingState } from "./PageStates";
import { TextField } from "./TextField";

type FollowUpState = "scheduled" | "completed" | "cancelled";
type Person = { id: number; username: string; display_name: string; role: string };
type Event = {
  id: number; kind: string; previous_due_at: string | null; new_due_at: string;
  previous_assignee_name: string; new_assignee_name: string;
  previous_status: FollowUpState; new_status: FollowUpState; reason: string;
  actor_name: string; created_at: string;
};
type FollowUp = {
  id: number; due_at: string; assigned_to: number; assigned_to_name: string;
  status: FollowUpState; is_overdue: boolean; created_by_name: string;
  created_at: string; history: Event[];
};

const labelForStatus = (status: FollowUpState) => status[0].toUpperCase() + status.slice(1);

function localTimeCandidates(value: string): string[] {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value);
  if (!match) return [];
  const [, y, m, d, h, min] = match;
  const wallTime = Date.UTC(Number(y), Number(m) - 1, Number(d), Number(h), Number(min));
  const candidates = new Set<string>();
  for (let offset = -14 * 60; offset <= 14 * 60; offset += 15) {
    const utcMillis = wallTime + offset * 60_000;
    const candidate = new Date(utcMillis);
    if (
      candidate.getTimezoneOffset() === offset &&
      candidate.getFullYear() === Number(y) && candidate.getMonth() === Number(m) - 1 &&
      candidate.getDate() === Number(d) && candidate.getHours() === Number(h) &&
      candidate.getMinutes() === Number(min)
    ) candidates.add(candidate.toISOString());
  }
  return [...candidates].sort();
}

function oneHourFromNow() {
  const now = new Date(Date.now() + 60 * 60_000);
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 16);
}

function localLabel(utc: string) {
  const date = new Date(utc);
  const offset = -date.getTimezoneOffset();
  const sign = offset >= 0 ? "+" : "−";
  const hours = String(Math.floor(Math.abs(offset) / 60)).padStart(2, "0");
  const minutes = String(Math.abs(offset) % 60).padStart(2, "0");
  return `${date.toLocaleString()} (UTC${sign}${hours}:${minutes})`;
}

export function FollowUpPanel({ leadId, userId }: { leadId: number; userId: number }) {
  const [data, setData] = useState<PaginatedResponse<FollowUp> | null>(null);
  const [people, setPeople] = useState<Person[]>([]);
  const [dueLocal, setDueLocal] = useState(oneHourFromNow());
  const [dueUtc, setDueUtc] = useState("");
  const [assignee, setAssignee] = useState("");
  const [reason, setReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const candidates = localTimeCandidates(dueLocal);
  const selectedDueUtc = candidates.length === 1 ? candidates[0] : dueUtc;

  async function load(requestedPage = page) {
    setLoading(true); setError("");
    try {
      const [items, choices] = await Promise.all([
        apiRequest<PaginatedResponse<FollowUp>>(`/api/leads/${leadId}/follow-ups/?page=${requestedPage}`),
        apiRequest<Person[]>(`/api/leads/${leadId}/follow-up-assignees/`),
      ]);
      setData(items); setPeople(choices); setPage(requestedPage);
      setAssignee((current) => choices.some((person) => String(person.id) === current)
        ? current : choices.some((person) => person.id === userId)
          ? String(userId) : choices[0] ? String(choices[0].id) : "");
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not load follow-ups.");
    } finally { setLoading(false); }
  }
  useEffect(() => { void load(1); }, [leadId]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setError("");
    try {
      await apiRequest(`/api/leads/${leadId}/follow-ups/`, {
        method: "POST",
        body: JSON.stringify({ due_at: selectedDueUtc, assigned_to: Number(assignee), reason }),
      });
      setDueLocal(oneHourFromNow()); setDueUtc(""); setReason(""); await load(1);
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not schedule the follow-up.");
    } finally { setSaving(false); }
  }

  return (
    <section className="follow-up-panel" aria-labelledby="follow-up-title">
      <h2 id="follow-up-title">Follow-ups</h2>
      <p className="page-state">Times use your browser timezone ({Intl.DateTimeFormat().resolvedOptions().timeZone}) and are stored in UTC. Overdue status is calculated automatically; no reminders are sent.</p>
      <form className="follow-up-create" onSubmit={create}>
        <div className="field"><label htmlFor="follow-up-due">Due date and time</label>
          <input id="follow-up-due" type="datetime-local" required value={dueLocal} onChange={(event) => { setDueLocal(event.target.value); setDueUtc(""); }} />
          {candidates.length === 0 && <span className="field-error">That local time is invalid or skipped by a daylight-saving change. Choose another time.</span>}
        </div>
        {candidates.length > 1 && <div className="field"><label htmlFor="follow-up-time-choice">This time occurs twice; choose which one</label>
          <select id="follow-up-time-choice" value={dueUtc} onChange={(event) => setDueUtc(event.target.value)}>
            <option value="">Choose the time occurrence</option>
            {candidates.map((candidate, index) => <option key={candidate} value={candidate}>{index === 0 ? "First" : "Second"} · {localLabel(candidate)}</option>)}
          </select>
        </div>}
        {candidates.length === 1 && <input type="hidden" value={candidates[0]} readOnly />}
        <div className="field"><label htmlFor="follow-up-assignee">Assigned to</label>
          <select id="follow-up-assignee" required value={assignee} onChange={(event) => setAssignee(event.target.value)}>
            <option value="">Choose an assignee</option>
            {people.map((person) => <option value={person.id} key={person.id}>{person.display_name} · {person.role}</option>)}
          </select>
          {people.length === 0 && <span className="field-error">No eligible assignee. Assign the lead to an active caller first, or choose a manager/admin for an unassigned lead.</span>}
        </div>
        <TextField label="Scheduling note (optional)" maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} />
        <Button type="submit" disabled={saving || loading || !assignee || candidates.length === 0 || (candidates.length > 1 && !dueUtc)}>{saving ? "Scheduling…" : "Schedule follow-up"}</Button>
      </form>
      {error && <ErrorState message={error} onRetry={() => void load(page)} />}
      {loading ? <LoadingState label="Loading follow-ups…" /> : data?.results.length ? <>
        <div className="follow-up-list">{data.results.map((item) => <FollowUpCard key={item.id} item={item} onChanged={() => load(page)} />)}</div>
        <div className="pagination-controls" aria-label="Follow-up pages">
          <Button type="button" variant="secondary" disabled={!data.previous || loading} onClick={() => void load(Math.max(1, page - 1))}>Previous</Button>
          <span>Page {page}</span>
          <Button type="button" variant="secondary" disabled={!data.next || loading} onClick={() => void load(page + 1)}>Next</Button>
        </div>
      </> : <p className="page-state">No follow-ups scheduled.</p>}
    </section>
  );
}

function FollowUpCard({ item, onChanged }: { item: FollowUp; onChanged: () => Promise<void> }) {
  const [newDueLocal, setNewDueLocal] = useState("");
  const [newDueUtc, setNewDueUtc] = useState("");
  const [rescheduleReason, setRescheduleReason] = useState("");
  const [stateReason, setStateReason] = useState("");
  const [action, setAction] = useState<"completed" | "cancelled">("completed");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const candidates = localTimeCandidates(newDueLocal);
  const selectedNewDueUtc = candidates.length === 1 ? candidates[0] : newDueUtc;

  async function reschedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      await apiRequest(`/api/follow-ups/${item.id}/reschedule/`, {
        method: "POST",
        body: JSON.stringify({ expected_due_at: item.due_at, due_at: selectedNewDueUtc, reason: rescheduleReason }),
      });
      setNewDueLocal(""); setNewDueUtc(""); setRescheduleReason(""); await onChanged();
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not reschedule the follow-up.");
    } finally { setBusy(false); }
  }

  async function changeState(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      await apiRequest(`/api/follow-ups/${item.id}/state/`, {
        method: "POST", body: JSON.stringify({ expected_status: "scheduled", new_status: action, reason: stateReason }),
      });
      setStateReason(""); await onChanged();
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not update the follow-up.");
    } finally { setBusy(false); }
  }

  return (
    <article className={`follow-up-card${item.is_overdue ? " is-overdue" : ""}`}>
      <div className="follow-up-heading"><strong>{new Date(item.due_at).toLocaleString()}</strong>
        <span className={`follow-up-status status-${item.status}`}>{item.is_overdue ? "Overdue" : labelForStatus(item.status)}</span>
      </div>
      <p>Assigned to {item.assigned_to_name} · created by {item.created_by_name}</p>
      <details><summary>History</summary><ol>{item.history.map((event) => <li key={event.id}>
        {event.kind} · {event.actor_name} · {new Date(event.created_at).toLocaleString()}
        {event.reason && ` · ${event.reason}`}
        {event.previous_due_at && ` · ${new Date(event.previous_due_at).toLocaleString()} → ${new Date(event.new_due_at).toLocaleString()}`}
        {event.kind === "reassigned" && ` · ${event.previous_assignee_name} → ${event.new_assignee_name}`}
      </li>)}</ol></details>
      {item.status === "scheduled" && <div className="follow-up-actions">
        <form className="follow-up-reschedule" onSubmit={reschedule}>
          <h3>Reschedule</h3>
          <div className="field"><label htmlFor={`reschedule-${item.id}`}>New due time</label>
            <input id={`reschedule-${item.id}`} type="datetime-local" required value={newDueLocal} onChange={(event) => { setNewDueLocal(event.target.value); setNewDueUtc(""); }} />
            {newDueLocal && candidates.length === 0 && <span className="field-error">Choose a valid local time outside a skipped daylight-saving hour.</span>}
          </div>
          {newDueLocal && candidates.length > 1 && <div className="field"><label htmlFor={`reschedule-choice-${item.id}`}>Choose time occurrence</label>
            <select id={`reschedule-choice-${item.id}`} value={newDueUtc} onChange={(event) => setNewDueUtc(event.target.value)}>
              <option value="">Choose occurrence</option>{candidates.map((candidate, index) => <option key={candidate} value={candidate}>{index === 0 ? "First" : "Second"} · {localLabel(candidate)}</option>)}
            </select>
          </div>}
          <TextField label="Reason" required maxLength={500} value={rescheduleReason} onChange={(event) => setRescheduleReason(event.target.value)} />
          <Button type="submit" variant="secondary" disabled={busy || !rescheduleReason.trim() || candidates.length === 0 || !selectedNewDueUtc}>Reschedule</Button>
        </form>
        <form className="follow-up-state-form" onSubmit={changeState}>
          <h3>Update status</h3>
          <div className="field"><label htmlFor={`follow-up-state-${item.id}`}>Action</label>
            <select id={`follow-up-state-${item.id}`} value={action} onChange={(event) => setAction(event.target.value as "completed" | "cancelled")}>
              <option value="completed">Complete</option><option value="cancelled">Cancel</option>
            </select>
          </div>
          <TextField label="Reason" required maxLength={500} value={stateReason} onChange={(event) => setStateReason(event.target.value)} />
          <Button type="submit" disabled={busy || !stateReason.trim()}>{action === "completed" ? "Complete follow-up" : "Cancel follow-up"}</Button>
        </form>
      </div>}
      {error && <ErrorState message={error} />}
    </article>
  );
}
