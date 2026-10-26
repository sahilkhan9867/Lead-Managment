import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { ApiError, apiRequest } from "../api/client";
import { Button } from "./Button";
import { ErrorState, LoadingState } from "./PageStates";
import { TextField } from "./TextField";
import { CallTimeline } from "./CallTimeline";
import { FollowUpPanel } from "./FollowUpPanel";
import { QualificationPanel } from "./QualificationPanel";
import { ProfileReferences } from "./ProfileReferences";

type CompanyChoice = { id: number; name: string };
type Lead = {
  id: number;
  normalized_contact_name: string;
  owner: number | null;
  owner_display_name?: string | null;
  stage: string;
  contact_name: string;
  designation: string;
  company: number | null;
  business_email: string;
  phone: string;
  city: string;
  country: string;
  industry: string;
  source: string;
  logistics_needs: string;
  trade_lanes: string;
};
type LeadInput = Omit<Lead, "id" | "normalized_contact_name" | "owner_display_name" | "stage">;
type CompanyInput = { name: string; website: string; industry: string; city: string; country: string };
type CallerChoice = { id: number; username: string; display_name: string };
type AssignmentHistory = {
  id: number; previous_owner_name: string; new_owner_name: string; assigned_by_name: string;
  reason: string; created_at: string;
};
type StageHistory = {
  id: number; previous_stage_label: string; new_stage_label: string; changed_by_name: string;
  reason: string; created_at: string;
};
const leadStages = [
  ["discovered", "Discovered"], ["enrichment", "Enrichment"],
  ["profile_matching", "Profile Matching"], ["profile_verification", "Profile Verification"],
  ["ai_analysis", "AI Analysis"], ["lead_qualification", "Lead Qualification"],
  ["qualified", "Qualified"], ["not_relevant", "Not Relevant"],
  ["ready_for_sales_handoff", "Ready for Sales Handoff"],
];

const blankLead: LeadInput = {
  contact_name: "",
  owner: null,
  designation: "",
  company: null,
  business_email: "",
  phone: "",
  city: "",
  country: "",
  industry: "",
  source: "Manual entry",
  logistics_needs: "",
  trade_lanes: "",
};
const blankCompany: CompanyInput = { name: "", website: "", industry: "", city: "", country: "" };

function leadInput(lead: Lead): LeadInput {
  const { id: _id, normalized_contact_name: _normalized, owner_display_name: _ownerName, stage: _stage, ...fields } = lead;
  return fields;
}

export function LeadForm({
  leadId,
  userId = 0,
  canManageAll = false,
}: { leadId?: number; userId?: number; canManageAll?: boolean }) {
  const [values, setValues] = useState<LeadInput>(blankLead);
  const [companies, setCompanies] = useState<CompanyChoice[]>([]);
  const [companyDraft, setCompanyDraft] = useState<CompanyInput>(blankCompany);
  const [companyErrors, setCompanyErrors] = useState<Record<string, string[]>>({});
  const [companyError, setCompanyError] = useState("");
  const [showCompanyForm, setShowCompanyForm] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string[]>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [savedLeadId, setSavedLeadId] = useState<number | null>(null);
  const [savedLeadIsEditable, setSavedLeadIsEditable] = useState(false);
  const [assignees, setAssignees] = useState<CallerChoice[]>([]);
  const [assignmentHistory, setAssignmentHistory] = useState<AssignmentHistory[]>([]);
  const [stageHistory, setStageHistory] = useState<StageHistory[]>([]);
  const [currentStage, setCurrentStage] = useState("discovered");
  const [stageTarget, setStageTarget] = useState("discovered");
  const [stageReason, setStageReason] = useState("");
  const [stageError, setStageError] = useState("");
  const [stageNotice, setStageNotice] = useState("");
  const [transitioning, setTransitioning] = useState(false);
  const [currentOwner, setCurrentOwner] = useState<number | null>(null);
  const [currentOwnerName, setCurrentOwnerName] = useState("");
  const [assignmentTarget, setAssignmentTarget] = useState("");
  const [assignmentReason, setAssignmentReason] = useState("");
  const [assignmentError, setAssignmentError] = useState("");
  const [assignmentNotice, setAssignmentNotice] = useState("");
  const [assigning, setAssigning] = useState(false);
  const [loading, setLoading] = useState(Boolean(leadId));
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    const requests: Promise<unknown>[] = [
      apiRequest<CompanyChoice[]>("/api/companies/choices/").then((items) => {
        if (active) setCompanies(items);
      }),
    ];
    if (leadId) {
      requests.push(apiRequest<Lead>(`/api/leads/${leadId}/`).then((lead) => {
        if (active) {
          setValues(leadInput(lead));
          setCurrentOwner(lead.owner);
          setCurrentOwnerName(lead.owner_display_name ?? "");
          setAssignmentTarget(lead.owner === null ? "" : String(lead.owner));
          setCurrentStage(lead.stage);
          setStageTarget(lead.stage);
        }
      }));
      requests.push(apiRequest<AssignmentHistory[]>(`/api/leads/${leadId}/assignment-history/`).then((history) => {
        if (active) setAssignmentHistory(history);
      }));
      requests.push(apiRequest<StageHistory[]>(`/api/leads/${leadId}/stage-history/`).then((history) => {
        if (active) setStageHistory(history);
      }));
    }
    if (canManageAll) {
      requests.push(apiRequest<CallerChoice[]>("/api/assignees/").then((items) => {
        if (active) setAssignees(items);
      }));
    }
    Promise.all(requests)
      .catch((requestError: unknown) => {
        if (active) setError(requestError instanceof ApiError ? requestError.message : "Could not load the lead form.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [leadId, canManageAll]);

  async function saveAssignment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!leadId) return;
    setAssigning(true); setAssignmentError(""); setAssignmentNotice("");
    const owner = assignmentTarget === "" ? null : Number(assignmentTarget);
    try {
      const result = await apiRequest<{ lead: Lead }>(`/api/leads/${leadId}/assignment/`, {
        method: "POST",
        body: JSON.stringify({ owner, expected_owner: currentOwner, reason: assignmentReason }),
      });
      setCurrentOwner(result.lead.owner);
      setCurrentOwnerName(result.lead.owner_display_name ?? "");
      setValues(leadInput(result.lead));
      setAssignmentReason("");
      setAssignmentNotice("Lead ownership updated.");
      setAssignmentHistory(await apiRequest<AssignmentHistory[]>(`/api/leads/${leadId}/assignment-history/`));
    } catch (requestError: unknown) {
      setAssignmentError(requestError instanceof ApiError ? requestError.message : "Could not update lead ownership.");
    } finally { setAssigning(false); }
  }

  async function saveStage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!leadId) return;
    setTransitioning(true); setStageError(""); setStageNotice("");
    try {
      const result = await apiRequest<{ lead: Lead }>(`/api/leads/${leadId}/stage-transition/`, {
        method: "POST",
        body: JSON.stringify({ expected_stage: currentStage, new_stage: stageTarget, reason: stageReason }),
      });
      setCurrentStage(result.lead.stage);
      setStageTarget(result.lead.stage);
      setStageReason("");
      setStageNotice("Lead stage updated.");
      setStageHistory(await apiRequest<StageHistory[]>(`/api/leads/${leadId}/stage-history/`));
    } catch (requestError: unknown) {
      setStageError(requestError instanceof ApiError ? requestError.message : "Could not update the lead stage.");
    } finally { setTransitioning(false); }
  }

  function update<K extends keyof LeadInput>(key: K, value: LeadInput[K]) {
    setValues((current) => ({ ...current, [key]: value }));
    setFieldErrors((current) => ({ ...current, [key]: [] }));
    setNotice("");
    setSavedLeadId(null);
    setSavedLeadIsEditable(false);
  }

  async function addCompany() {
    setCompanyErrors({});
    setCompanyError("");
    try {
      const company = await apiRequest<CompanyChoice>("/api/companies/", {
        method: "POST",
        body: JSON.stringify(companyDraft),
      });
      setCompanies((current) => [...current, company].sort((first, second) => first.name.localeCompare(second.name)));
      update("company", company.id);
      setCompanyDraft(blankCompany);
      setShowCompanyForm(false);
    } catch (requestError: unknown) {
      if (requestError instanceof ApiError) {
        setCompanyError(Object.keys(requestError.fields).length ? "Correct the company fields and try again." : requestError.message);
        setCompanyErrors(requestError.fields);
      } else {
        setCompanyError("Could not save the company. Try again.");
      }
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    setSavedLeadId(null);
    setSavedLeadIsEditable(false);
    setFieldErrors({});
    try {
      const saved = await apiRequest<Lead>(leadId ? `/api/leads/${leadId}/` : "/api/leads/", {
        method: leadId ? "PATCH" : "POST",
        body: JSON.stringify(values),
      });
      setValues(leadInput(saved));
      setCurrentOwner(saved.owner);
      setCurrentOwnerName(saved.owner_display_name ?? "");
      setAssignmentTarget(saved.owner === null ? "" : String(saved.owner));
      setSavedLeadId(saved.id);
      setSavedLeadIsEditable(canManageAll || saved.owner === userId);
      setNotice(!leadId && saved.owner !== null && canManageAll
        ? `Lead saved and assigned to ${saved.owner_display_name ?? "the selected caller"}.`
        : saved.owner === null && !canManageAll
          ? "Lead saved as unassigned. A manager must assign it before it appears in your list."
          : `Lead saved. Normalized contact: ${saved.normalized_contact_name}.`);
    } catch (requestError: unknown) {
      if (requestError instanceof ApiError) {
        setError(requestError.fields && Object.keys(requestError.fields).length === 0 ? requestError.message : "Correct the highlighted fields and try again.");
        setFieldErrors(requestError.fields);
      } else {
        setError("Could not save the lead. Try again.");
      }
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <LoadingState label="Loading lead…" />;
  if (error && leadId && !values.contact_name) return <ErrorState message={error} />;

  return (
    <section className="lead-workspace" aria-labelledby="lead-form-title">
      <p className="eyebrow">Lead operations</p>
      <h1 id="lead-form-title">{leadId ? "Edit lead" : "Add a lead"}</h1>
      <p className="intro">Enter a contact name and at least one business email, phone number, or company.</p>
      {leadId && <p className="page-state">Current owner: {currentOwner === null ? "Unassigned" : currentOwnerName || `Caller #${currentOwner}`}</p>}
      <form className="lead-form" onSubmit={save} noValidate>
        {!leadId && canManageAll && <div className="field creation-assignment">
          <label htmlFor="create-owner">Assign to caller (optional)</label>
          <select id="create-owner" value={values.owner ?? ""} onChange={(event) => update("owner", event.target.value ? Number(event.target.value) : null)}>
            <option value="">Leave unassigned</option>
            {assignees.map((caller) => <option value={caller.id} key={caller.id}>{caller.display_name} (@{caller.username})</option>)}
          </select>
          {assignees.length === 0 && <span className="page-state">No active callers yet. In the project terminal run <code>docker compose exec backend python manage.py provision_user YOUR_CALLER_NAME --role caller</code>, replace <code>YOUR_CALLER_NAME</code>, and enter a password when prompted. Refresh this page after provisioning.</span>}
        </div>}
        <TextField label="Contact name" name="contact_name" autoComplete="name" required value={values.contact_name} error={fieldErrors.contact_name?.[0]} onChange={(event) => update("contact_name", event.target.value)} />
        <TextField label="Job title" name="designation" value={values.designation} error={fieldErrors.designation?.[0]} onChange={(event) => update("designation", event.target.value)} />
        <div className="field">
          <label htmlFor="company">Company</label>
          <select id="company" value={values.company ?? ""} aria-invalid={Boolean(fieldErrors.company?.length)} aria-describedby={fieldErrors.company?.length ? "company-error" : undefined} onChange={(event) => update("company", event.target.value ? Number(event.target.value) : null)}>
            <option value="">Choose a company (optional)</option>
            {companies.map((company) => <option key={company.id} value={company.id}>{company.name}</option>)}
          </select>
          {fieldErrors.company?.[0] && <span className="field-error" id="company-error">{fieldErrors.company[0]}</span>}
        </div>
        {!showCompanyForm ? (
          <button className="link-button company-toggle" type="button" onClick={() => setShowCompanyForm(true)}>Add a company</button>
        ) : (
          <fieldset className="company-create">
            <legend>Add a company</legend>
            <TextField label="Company name" name="new-company-name" required value={companyDraft.name} error={companyErrors.name?.[0]} onChange={(event) => setCompanyDraft((current) => ({ ...current, name: event.target.value }))} />
            <TextField label="Website" name="new-company-website" type="url" value={companyDraft.website} error={companyErrors.website?.[0]} onChange={(event) => setCompanyDraft((current) => ({ ...current, website: event.target.value }))} />
            <TextField label="Company industry" name="new-company-industry" value={companyDraft.industry} error={companyErrors.industry?.[0]} onChange={(event) => setCompanyDraft((current) => ({ ...current, industry: event.target.value }))} />
            {companyError && <ErrorState message={companyError} />}
            <div className="company-actions">
              <Button type="button" onClick={addCompany}>Save company</Button>
              <Button type="button" variant="secondary" onClick={() => { setShowCompanyForm(false); setCompanyError(""); setCompanyErrors({}); }}>Cancel</Button>
            </div>
          </fieldset>
        )}
        <TextField label="Business email" name="business_email" type="email" autoComplete="email" value={values.business_email} error={fieldErrors.business_email?.[0]} onChange={(event) => update("business_email", event.target.value)} />
        <TextField label="Phone" name="phone" type="tel" autoComplete="tel" value={values.phone} error={fieldErrors.phone?.[0]} onChange={(event) => update("phone", event.target.value)} />
        <TextField label="City" name="city" autoComplete="address-level2" value={values.city} error={fieldErrors.city?.[0]} onChange={(event) => update("city", event.target.value)} />
        <TextField label="Country" name="country" autoComplete="country-name" value={values.country} error={fieldErrors.country?.[0]} onChange={(event) => update("country", event.target.value)} />
        <TextField label="Industry" name="industry" value={values.industry} error={fieldErrors.industry?.[0]} onChange={(event) => update("industry", event.target.value)} />
        <TextField label="Source" name="source" value={values.source} error={fieldErrors.source?.[0]} onChange={(event) => update("source", event.target.value)} />
        <div className="field">
          <label htmlFor="logistics-needs">Logistics needs</label>
          <textarea id="logistics-needs" value={values.logistics_needs} aria-invalid={Boolean(fieldErrors.logistics_needs?.length)} onChange={(event) => update("logistics_needs", event.target.value)} />
          {fieldErrors.logistics_needs?.[0] && <span className="field-error">{fieldErrors.logistics_needs[0]}</span>}
        </div>
        <div className="field">
          <label htmlFor="trade-lanes">Trade lanes</label>
          <textarea id="trade-lanes" value={values.trade_lanes} aria-invalid={Boolean(fieldErrors.trade_lanes?.length)} onChange={(event) => update("trade_lanes", event.target.value)} />
          {fieldErrors.trade_lanes?.[0] && <span className="field-error">{fieldErrors.trade_lanes[0]}</span>}
        </div>
        {error && <ErrorState message={error} />}
        {notice && <p className="success-message" role="status">{notice} {savedLeadIsEditable && <a href={`/?lead=${savedLeadId}`}>Edit this lead</a>}</p>}
        <Button type="submit" disabled={saving}>{saving ? "Saving…" : leadId ? "Save changes" : "Save lead"}</Button>
      </form>
      {leadId && canManageAll && <section className="assignment-panel" aria-labelledby="assignment-title">
        <h2 id="assignment-title">Lead assignment</h2>
        <p className="page-state">Current owner: {currentOwner === null ? "Unassigned" : assignees.find((caller) => caller.id === currentOwner)?.display_name ?? `Caller #${currentOwner}`}</p>
        <form className="assignment-form" onSubmit={saveAssignment}>
          <div className="field"><label htmlFor="assignment-owner">Assign to caller</label>
            <select id="assignment-owner" value={assignmentTarget} onChange={(event) => setAssignmentTarget(event.target.value)}>
              <option value="">Unassigned</option>
              {assignees.map((caller) => <option value={caller.id} key={caller.id}>{caller.display_name} (@{caller.username})</option>)}
            </select>
          </div>
          <TextField label="Reason for change" required maxLength={500} value={assignmentReason} onChange={(event) => setAssignmentReason(event.target.value)} />
          {assignmentError && <ErrorState message={assignmentError} />}
          {assignmentNotice && <p className="success-message" role="status">{assignmentNotice}</p>}
          <Button type="submit" disabled={assigning || assignmentReason.trim().length === 0}>{assigning ? "Saving…" : "Save assignment"}</Button>
        </form>
      </section>}
      {leadId && canManageAll && <section className="assignment-panel" aria-labelledby="stage-title">
        <h2 id="stage-title">Lead stage</h2>
        <p className="page-state">Current stage: {leadStages.find(([value]) => value === currentStage)?.[1] ?? currentStage}. Managers and admins may move it to any stage; enter a reason for the history.</p>
        <form className="assignment-form" onSubmit={saveStage}>
          <div className="field"><label htmlFor="stage-target">New stage</label>
            <select id="stage-target" value={stageTarget} onChange={(event) => setStageTarget(event.target.value)}>
              {leadStages.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
            </select>
          </div>
          <TextField label="Reason for stage change" required maxLength={500} value={stageReason} onChange={(event) => setStageReason(event.target.value)} />
          {stageError && <ErrorState message={stageError} />}
          {stageNotice && <p className="success-message" role="status">{stageNotice}</p>}
          <Button type="submit" disabled={transitioning || stageTarget === currentStage || stageReason.trim().length === 0}>{transitioning ? "Saving…" : "Update stage"}</Button>
        </form>
      </section>}
      {leadId && <section className="assignment-history" aria-labelledby="assignment-history-title">
        <h2 id="assignment-history-title">Ownership history</h2>
        {assignmentHistory.length ? <ol>{assignmentHistory.map((event) => <li key={event.id}>
          <strong>{event.previous_owner_name} → {event.new_owner_name}</strong>
          <span>{event.reason} · by {event.assigned_by_name} · {new Date(event.created_at).toLocaleString()}</span>
        </li>)}</ol> : <p className="page-state">No ownership changes recorded.</p>}
      </section>}
      {leadId && <section className="assignment-history" aria-labelledby="stage-history-title">
        <h2 id="stage-history-title">Stage history</h2>
        {stageHistory.length ? <ol>{stageHistory.map((event) => <li key={event.id}>
          <strong>{event.previous_stage_label} → {event.new_stage_label}</strong>
          <span>{event.reason} · by {event.changed_by_name} · {new Date(event.created_at).toLocaleString()}</span>
        </li>)}</ol> : <p className="page-state">No stage changes recorded.</p>}
      </section>}
      {leadId && <CallTimeline leadId={leadId} />}
      {leadId && <FollowUpPanel leadId={leadId} userId={userId} />}
      {leadId && <QualificationPanel leadId={leadId} canManageAll={canManageAll} />}
      {leadId && <ProfileReferences leadId={leadId} />}
    </section>
  );
}
