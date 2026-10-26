import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { ApiError, apiRequest } from "../api/client";
import { Button } from "./Button";
import { ErrorState, LoadingState } from "./PageStates";
import { TextField } from "./TextField";

type CompanyChoice = { id: number; name: string };
type Lead = {
  id: number;
  normalized_contact_name: string;
  owner: number | null;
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
type LeadInput = Omit<Lead, "id" | "normalized_contact_name" | "owner">;
type CompanyInput = { name: string; website: string; industry: string; city: string; country: string };

const blankLead: LeadInput = {
  contact_name: "",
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
  const { id: _id, normalized_contact_name: _normalized, owner: _owner, ...fields } = lead;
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
        if (active) setValues(leadInput(lead));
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
  }, [leadId]);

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
      setSavedLeadId(saved.id);
      setSavedLeadIsEditable(canManageAll || saved.owner === userId);
      setNotice(
        saved.owner === null && !canManageAll
          ? "Lead saved as unassigned. A manager must assign it before it appears in your list."
          : `Lead saved. Normalized contact: ${saved.normalized_contact_name}.`,
      );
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
      <form className="lead-form" onSubmit={save} noValidate>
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
    </section>
  );
}
