import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { apiRequest, ApiError } from "./api/client";
import { AppShell } from "./components/AppShell";
import { Button } from "./components/Button";
import { ErrorState, LoadingState } from "./components/PageStates";
import { TextField } from "./components/TextField";
import { LeadForm } from "./components/LeadForm";
import { LeadDirectory } from "./components/LeadDirectory";
import { DuplicateReview } from "./components/DuplicateReview";
import { LeadImport } from "./components/LeadImport";
import { NotificationInbox } from "./components/NotificationInbox";

type User = { id: string; username: string; role: string; display_name: string };

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const routeParams = new URLSearchParams(window.location.search);
  const leadParam = routeParams.get("lead");
  const leadId = leadParam && /^\d+$/.test(leadParam) ? Number(leadParam) : undefined;
  const showLeadForm = routeParams.has("new") || leadId !== undefined;
  const showDuplicates = routeParams.has("duplicates");
  const showImports = routeParams.has("imports");

  useEffect(() => {
    apiRequest<{ user: User }>("/api/auth/session/")
      .then((data) => setUser(data.user))
      .catch((requestError: unknown) => {
        if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) return;
        setError("Could not connect to the application. Try again.");
      })
      .finally(() => setLoading(false));
  }, []);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    try {
      const data = await apiRequest<{ user: User }>("/api/auth/login/", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setPassword("");
      setUser(data.user);
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not connect to the application. Try again.");
    }
  }

  async function signOut() {
    try {
      await apiRequest<void>("/api/auth/session/", { method: "DELETE" });
      setUser(null);
      setError("");
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not sign out. Try again.");
    }
  }

  return (
    <AppShell>
      <section className="welcome-card" aria-label={user ? "Lead workspace" : "Sign in"}>
        {!user && <p className="eyebrow">Lead operations</p>}
        {!user && <h1 id="welcome-title">Lead Generation &amp; Social Profiling</h1>}
        {loading ? (
          <LoadingState label="Checking your session…" />
        ) : user ? (
          <>
            <div className="signed-in-bar">
              <p className="status-label">Signed in as {user.display_name} · {user.role}</p>
              {user.role !== "researcher" && <NotificationInbox />}
              <Button onClick={signOut} type="button" variant="secondary">Sign out</Button>
            </div>
            {error && <ErrorState message={error} />}
            {user.role === "researcher" ? (
              <ErrorState message="Your role does not have access to lead records." />
            ) : showLeadForm ? (
              <LeadForm
                leadId={leadId}
                userId={Number(user.id)}
                canManageAll={user.role === "admin" || user.role === "manager"}
              />
            ) : showDuplicates && (user.role === "admin" || user.role === "manager") ? (
              <DuplicateReview />
            ) : showImports && user.role === "admin" ? (
              <LeadImport />
            ) : (
              <LeadDirectory canReviewDuplicates={user.role === "admin" || user.role === "manager"} canImport={user.role === "admin"} />
            )}
          </>
        ) : (
          <form className="sign-in-form" onSubmit={signIn}>
            <p className="intro">Sign in with your provisioned account to continue.</p>
            <TextField label="Username" autoComplete="username" required value={username} onChange={(event) => setUsername(event.target.value)} />
            <TextField label="Password" type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} />
            {error && <ErrorState message={error} />}
            <Button type="submit">Sign in</Button>
          </form>
        )}
      </section>
    </AppShell>
  );
}
