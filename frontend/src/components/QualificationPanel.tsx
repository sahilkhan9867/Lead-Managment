import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, apiRequest } from "../api/client";
import { Button } from "./Button";
import { ErrorState, LoadingState } from "./PageStates";
import { TextField } from "./TextField";

type Decision = {
  id: number;
  decision: "qualified" | "not_qualified" | "withdrawn";
  reason: string;
  evidence_reference: string;
  decided_by_name: string;
  created_at: string;
};
type QualificationData = {
  current: Decision | null;
  history: Decision[];
  handoff_readiness: "not_assessed";
};

const decisionLabel: Record<Decision["decision"], string> = {
  qualified: "Qualified",
  not_qualified: "Not Qualified",
  withdrawn: "Withdrawn",
};

export function QualificationPanel({
  leadId,
  canManageAll,
}: {
  leadId: number;
  canManageAll: boolean;
}) {
  const [data, setData] = useState<QualificationData | null>(null);
  const [decision, setDecision] = useState<"qualified" | "not_qualified" | "withdrawn">("qualified");
  const [reason, setReason] = useState("");
  const [evidenceReference, setEvidenceReference] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setError("");
    try {
      setData(await apiRequest<QualificationData>(`/api/leads/${leadId}/qualification/`));
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not load qualification history.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [leadId]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      await apiRequest(`/api/leads/${leadId}/qualification/`, {
        method: "POST",
        body: JSON.stringify({
          expected_decision_id: data?.current?.id ?? null,
          decision,
          reason,
          evidence_reference: evidenceReference,
        }),
      });
      setReason("");
      setEvidenceReference("");
      await load();
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not save the qualification decision.");
    } finally {
      setSaving(false);
    }
  }

  const evidenceRequired = decision !== "withdrawn";
  const canWithdraw = data?.current && data.current.decision !== "withdrawn";

  return (
    <section className="qualification-panel" aria-labelledby="qualification-title">
      <h2 id="qualification-title">Human qualification</h2>
      <p className="page-state">A manager or admin records the decision and source. Qualification does not change the lead stage or mark it ready for Sales.</p>
      {error && <ErrorState message={error} onRetry={() => void load()} />}
      {loading ? <LoadingState label="Loading qualification…" /> : <>
        <div className="qualification-current">
          <p><strong>Current decision:</strong> {data?.current ? decisionLabel[data.current.decision] : "Not decided"}</p>
          <p><strong>Sales handoff readiness:</strong> Not assessed (Sales checklist pending).</p>
          {data?.current && <p>{data.current.reason}</p>}
          {data?.current?.evidence_reference && <p><strong>Evidence reference:</strong> {data.current.evidence_reference}</p>}
        </div>
        {canManageAll && <form className="qualification-form" onSubmit={save}>
          <div className="field"><label htmlFor="qualification-decision">Decision</label>
            <select id="qualification-decision" value={decision} onChange={(event) => setDecision(event.target.value as typeof decision)}>
              <option value="qualified">Qualified</option>
              <option value="not_qualified">Not Qualified</option>
              {canWithdraw && <option value="withdrawn">Withdraw current decision</option>}
            </select>
          </div>
          <TextField label="Reason" required maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} />
          {evidenceRequired && <TextField label="Evidence/source reference" required maxLength={1000} value={evidenceReference} onChange={(event) => setEvidenceReference(event.target.value)} />}
          <p className="page-state">No numeric thresholds or automatic decisions are used. Avoid adding sensitive personal information.</p>
          <Button type="submit" disabled={saving || !reason.trim() || (evidenceRequired && !evidenceReference.trim())}>{saving ? "Saving…" : "Save decision"}</Button>
        </form>}
        <section className="qualification-history" aria-label="Qualification history">
          <h3>Decision history</h3>
          {data?.history.length ? <ol>{data.history.map((item) => <li key={item.id}>
            <strong>{decisionLabel[item.decision]}</strong>
            <span>{item.reason}</span>
            {item.evidence_reference && <span>Evidence: {item.evidence_reference}</span>}
            <small>By {item.decided_by_name} · {new Date(item.created_at).toLocaleString()}</small>
          </li>)}</ol> : <p className="page-state">No qualification decisions recorded.</p>}
        </section>
      </>}
    </section>
  );
}
