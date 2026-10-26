import { useEffect, useState } from "react";
import { ApiError, apiRequest } from "../api/client";
import { Button } from "./Button";
import { ErrorState, LoadingState } from "./PageStates";

type Lead = { id: number; contact_name: string; business_email: string; phone: string; company: number | null; city: string; country: string };
type Candidate = { lead_low: Lead; lead_high: Lead; reasons: string[] };

const reasonLabels: Record<string, string> = {
  email: "Same normalized email",
  phone: "Same normalized phone",
  domain_name: "Same contact name and company domain",
};

export function DuplicateReview() {
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
  const [reason, setReason] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      setCandidates(await apiRequest<Candidate[]>("/api/duplicates/"));
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not load duplicate candidates.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);

  async function resolve(candidate: Candidate, decision: "linked" | "not_duplicate") {
    const key = candidate.lead_low.id;
    setBusy(key);
    setError("");
    try {
      await apiRequest("/api/duplicates/", {
        method: "POST",
        body: JSON.stringify({ lead_ids: [candidate.lead_low.id, candidate.lead_high.id], decision, reason }),
      });
      setReason("");
      await load();
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not save this review.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="duplicate-review" aria-labelledby="duplicate-review-title">
      <div className="directory-heading">
        <div><p className="eyebrow">Lead quality</p><h1 id="duplicate-review-title">Duplicate review</h1></div>
        <Button type="button" variant="secondary" onClick={() => { window.location.href = "/"; }}>Back to leads</Button>
      </div>
      <p className="page-state">Candidates are based on matching email, phone, or contact name plus company domain. No lead data is merged.</p>
      {error && <ErrorState message={error} onRetry={() => void load()} />}
      {loading ? <LoadingState label="Checking for duplicate candidates…" /> : candidates.length === 0 ? (
        <p className="page-state">No unresolved duplicate candidates.</p>
      ) : candidates.map((candidate) => (
        <article className="duplicate-card" key={`${candidate.lead_low.id}-${candidate.lead_high.id}`}>
          <p className="duplicate-reasons">{candidate.reasons.map((item) => reasonLabels[item] ?? item).join(" · ")}</p>
          <div className="duplicate-records">
            {[candidate.lead_low, candidate.lead_high].map((lead) => (
              <div key={lead.id}>
                <h2><a href={`/?lead=${lead.id}`}>{lead.contact_name}</a> <span>#{lead.id}</span></h2>
                <p>{lead.business_email || "No email"} · {lead.phone || "No phone"}</p>
                <p>{[lead.city, lead.country].filter(Boolean).join(", ") || "No location"}</p>
              </div>
            ))}
          </div>
          <label className="field duplicate-reason-field">Review note <input maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Optional note" /></label>
          <div className="company-actions">
            <Button type="button" disabled={busy !== null} onClick={() => void resolve(candidate, "linked")}>Link as related</Button>
            <Button type="button" variant="secondary" disabled={busy !== null} onClick={() => void resolve(candidate, "not_duplicate")}>Not a duplicate</Button>
          </div>
        </article>
      ))}
    </section>
  );
}
