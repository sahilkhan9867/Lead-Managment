import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { ApiError, apiRequest, type PaginatedResponse } from "../api/client";
import { Button } from "./Button";
import { DataTable } from "./DataTable";
import { ErrorState, LoadingState } from "./PageStates";
import { TextField } from "./TextField";

type CompanyChoice = { id: number; name: string };
type LeadRow = {
  id: number;
  contact_name: string;
  company: number | null;
  business_email: string;
  phone: string;
  stage: string;
  owner: number | null;
  owner_display_name: string | null;
  industry: string;
  source: string;
  city: string;
  country: string;
};
type Filters = {
  search: string;
  stage: string;
  owner: string;
  company: string;
  industry: string;
  source: string;
  city: string;
  country: string;
  created_after: string;
  created_before: string;
};

const emptyFilters: Filters = {
  search: "", stage: "", owner: "", company: "", industry: "", source: "", city: "", country: "",
  created_after: "", created_before: "",
};
const stages = [
  ["discovered", "Discovered"],
  ["enrichment", "Enrichment"],
  ["profile_matching", "Profile matching"],
  ["profile_verification", "Profile verification"],
  ["ai_analysis", "AI analysis"],
  ["lead_qualification", "Lead qualification"],
  ["qualified", "Qualified"],
  ["not_relevant", "Not relevant"],
  ["ready_for_sales_handoff", "Ready for sales handoff"],
];

export function LeadDirectory({ canReviewDuplicates = false, canImport = false }: { canReviewDuplicates?: boolean; canImport?: boolean }) {
  const [filters, setFilters] = useState<Filters>(emptyFilters);
  const [companies, setCompanies] = useState<CompanyChoice[]>([]);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<PaginatedResponse<LeadRow> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadLeads(activeFilters: Filters, activePage: number) {
    setLoading(true);
    setError("");
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(activeFilters)) {
      if (value.trim()) params.set(key, value.trim());
    }
    params.set("page", String(activePage));
    try {
      const result = await apiRequest<PaginatedResponse<LeadRow>>(`/api/leads/?${params.toString()}`);
      setData(result);
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not load leads.");
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest<CompanyChoice[]>("/api/companies/choices/"),
      apiRequest<PaginatedResponse<LeadRow>>("/api/leads/?page=1"),
    ]).then(([choices, leads]) => {
      if (active) {
        setCompanies(choices);
        setData(leads);
      }
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof ApiError ? requestError.message : "Could not load leads.");
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, []);

  function changeFilter(key: keyof Filters, value: string) {
    setFilters((current) => ({ ...current, [key]: value }));
  }

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPage(1);
    void loadLeads(filters, 1);
  }

  function goToPage(nextPage: number) {
    setPage(nextPage);
    void loadLeads(filters, nextPage);
  }

  const companyNames = new Map(companies.map((company) => [company.id, company.name]));

  return (
    <section className="lead-directory" aria-labelledby="lead-directory-title">
      <div className="directory-heading">
        <div>
          <p className="eyebrow">Lead operations</p>
          <h1 id="lead-directory-title">Leads</h1>
        </div>
        <div className="company-actions">
          {canImport && <Button type="button" variant="secondary" onClick={() => { window.location.href = "/?imports=1"; }}>Import leads</Button>}
          {canReviewDuplicates && <Button type="button" variant="secondary" onClick={() => { window.location.href = "/?duplicates=1"; }}>Review duplicates</Button>}
          <Button type="button" onClick={() => { window.location.href = "/?new=1"; }}>Add a lead</Button>
        </div>
      </div>
      <form className="lead-filters" onSubmit={applyFilters}>
        <TextField label="Search contacts and companies" name="search" type="search" value={filters.search} onChange={(event) => changeFilter("search", event.target.value)} />
        <div className="field">
          <label htmlFor="filter-stage">Stage</label>
          <select id="filter-stage" value={filters.stage} onChange={(event) => changeFilter("stage", event.target.value)}>
            <option value="">All stages</option>
            {stages.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="filter-company">Company</label>
          <select id="filter-company" value={filters.company} onChange={(event) => changeFilter("company", event.target.value)}>
            <option value="">All companies</option>
            {companies.map((company) => <option key={company.id} value={company.id}>{company.name}</option>)}
          </select>
        </div>
        <TextField label="Owner ID" name="owner" placeholder="User ID or unassigned" value={filters.owner} onChange={(event) => changeFilter("owner", event.target.value)} />
        <TextField label="Industry" name="industry" value={filters.industry} onChange={(event) => changeFilter("industry", event.target.value)} />
        <TextField label="Source" name="source" value={filters.source} onChange={(event) => changeFilter("source", event.target.value)} />
        <TextField label="City" name="city" value={filters.city} onChange={(event) => changeFilter("city", event.target.value)} />
        <TextField label="Country" name="country" value={filters.country} onChange={(event) => changeFilter("country", event.target.value)} />
        <TextField label="Created from" name="created_after" type="date" value={filters.created_after} onChange={(event) => changeFilter("created_after", event.target.value)} />
        <TextField label="Created to" name="created_before" type="date" value={filters.created_before} onChange={(event) => changeFilter("created_before", event.target.value)} />
        <Button type="submit" disabled={loading}>Apply filters</Button>
      </form>
      {error && <ErrorState message={error} onRetry={() => void loadLeads(filters, page)} />}
      {loading ? <LoadingState label="Loading leads…" /> : data && (
        <>
          <p className="result-count" role="status">{data.count} lead{data.count === 1 ? "" : "s"}</p>
          <DataTable
            rows={data.results}
            columns={[
              { key: "contact", header: "Contact", render: (lead) => <a href={`/?lead=${lead.id}`}>{lead.contact_name}</a> },
              { key: "company", header: "Company", render: (lead) => lead.company ? companyNames.get(lead.company) ?? "Company" : "—" },
              { key: "email", header: "Business email", render: (lead) => lead.business_email || "—" },
              { key: "phone", header: "Phone", render: (lead) => lead.phone || "—" },
              { key: "stage", header: "Stage", render: (lead) => stages.find(([value]) => value === lead.stage)?.[1] ?? lead.stage },
              { key: "owner", header: "Owner", render: (lead) => lead.owner_display_name ?? "Unassigned" },
              { key: "source", header: "Source", render: (lead) => lead.source || "—" },
            ]}
            getRowKey={(lead) => lead.id}
            label="Leads"
            emptyMessage="No leads match these filters."
          />
          <div className="pagination-controls" aria-label="Lead pages">
            <Button type="button" variant="secondary" disabled={!data.previous || loading} onClick={() => goToPage(Math.max(1, page - 1))}>Previous</Button>
            <span>Page {page}</span>
            <Button type="button" variant="secondary" disabled={!data.next || loading} onClick={() => goToPage(page + 1)}>Next</Button>
          </div>
        </>
      )}
    </section>
  );
}
