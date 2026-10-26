import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, apiRequest } from "../api/client";
import { Button } from "./Button";
import { ErrorState, LoadingState } from "./PageStates";
import { TextField } from "./TextField";

type Platform = "linkedin" | "instagram" | "facebook";
type ProfileEvent = {
  id: number; kind: "added" | "corrected"; previous_url: string; new_url: string;
  previous_source: string; new_source: string; reason: string; actor_name: string; created_at: string;
};
type ProfileReference = {
  id: number; platform: Platform; url: string; source: string;
  created_by_name: string; created_at: string; verification_status: "unverified";
  history: ProfileEvent[];
};

const platformLabel: Record<Platform, string> = {
  linkedin: "LinkedIn", instagram: "Instagram", facebook: "Facebook",
};

export function ProfileReferences({ leadId }: { leadId: number }) {
  const [profiles, setProfiles] = useState<ProfileReference[]>([]);
  const [platform, setPlatform] = useState<Platform>("linkedin");
  const [url, setUrl] = useState("");
  const [source, setSource] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setError("");
    try {
      setProfiles(await apiRequest<ProfileReference[]>(`/api/leads/${leadId}/profiles/`));
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not load profile links.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [leadId]);

  async function addProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      await apiRequest(`/api/leads/${leadId}/profiles/`, {
        method: "POST",
        body: JSON.stringify({ platform, url, source }),
      });
      setUrl("");
      setSource("");
      await load();
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not add the profile link.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="profile-references" aria-labelledby="profile-references-title">
      <h2 id="profile-references-title">Professional profile links</h2>
      <p className="page-state">Add manually supplied HTTPS profile links from LinkedIn, Instagram, or Facebook. Links stay unverified; the app never fetches them.</p>
      {error && <ErrorState message={error} onRetry={() => void load()} />}
      <form className="profile-reference-form" onSubmit={addProfile}>
        <div className="field"><label htmlFor="profile-platform">Platform</label>
          <select id="profile-platform" value={platform} onChange={(event) => setPlatform(event.target.value as Platform)}>
            {Object.entries(platformLabel).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
          </select>
        </div>
        <TextField label="HTTPS profile URL" type="url" required maxLength={1000} value={url} onChange={(event) => setUrl(event.target.value)} />
        <TextField label="Source (where this link came from)" required maxLength={500} value={source} onChange={(event) => setSource(event.target.value)} />
        <Button type="submit" disabled={saving || !url.trim() || !source.trim()}>{saving ? "Saving…" : "Add profile link"}</Button>
      </form>
      {loading ? <LoadingState label="Loading profile links…" /> : profiles.length ? <div className="profile-reference-list">
        {profiles.map((profile) => <ProfileCard key={profile.id} profile={profile} onChanged={load} />)}
      </div> : <p className="page-state">No profile links have been added.</p>}
    </section>
  );
}

function ProfileCard({ profile, onChanged }: { profile: ProfileReference; onChanged: () => Promise<void> }) {
  const [platform, setPlatform] = useState<Platform>(profile.platform);
  const [url, setUrl] = useState(profile.url);
  const [source, setSource] = useState(profile.source);
  const [reason, setReason] = useState("");
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function correct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      await apiRequest(`/api/profile-references/${profile.id}/corrections/`, {
        method: "POST",
        body: JSON.stringify({ platform, url, source, reason }),
      });
      setEditing(false);
      setReason("");
      await onChanged();
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not correct the profile link.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <article className="profile-reference-card">
      <div className="profile-reference-heading">
        <strong>{platformLabel[profile.platform]}</strong>
        <span className="profile-unverified">Unverified</span>
      </div>
      <p><a href={profile.url} target="_blank" rel="noopener noreferrer">{profile.url}</a></p>
      <p>Source: {profile.source} · added by {profile.created_by_name} · {new Date(profile.created_at).toLocaleString()}</p>
      <details><summary>Link history</summary><ol>{profile.history.map((entry) => <li key={entry.id}>
        {entry.kind === "added" ? "Added" : `Corrected by ${entry.actor_name}`} · {new Date(entry.created_at).toLocaleString()}
        {entry.kind === "corrected" && <>
          · {entry.previous_url} → {entry.new_url}
          {entry.previous_source !== entry.new_source && ` · Source: ${entry.previous_source} → ${entry.new_source}`}
          {entry.reason && ` · ${entry.reason}`}
        </>}
      </li>)}</ol></details>
      <Button type="button" variant="secondary" onClick={() => setEditing((value) => !value)}>{editing ? "Close correction" : "Correct link or source"}</Button>
      {editing && <form className="profile-correction-form" onSubmit={correct}>
        <div className="field"><label htmlFor={`profile-platform-${profile.id}`}>Platform</label>
          <select id={`profile-platform-${profile.id}`} value={platform} onChange={(event) => setPlatform(event.target.value as Platform)}>
            {Object.entries(platformLabel).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
          </select>
        </div>
        <TextField label="Correct HTTPS profile URL" type="url" required maxLength={1000} value={url} onChange={(event) => setUrl(event.target.value)} />
        <TextField label="Correct source" required maxLength={500} value={source} onChange={(event) => setSource(event.target.value)} />
        <TextField label="Reason for correction" required maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} />
        {error && <ErrorState message={error} />}
        <Button type="submit" disabled={saving || !reason.trim() || !source.trim() || !url.trim()}>{saving ? "Saving…" : "Save correction"}</Button>
      </form>}
    </article>
  );
}
