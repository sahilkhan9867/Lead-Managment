import { useEffect, useState } from "react";
import { ApiError, apiRequest } from "../api/client";
import { Button } from "./Button";
import { ErrorState, LoadingState } from "./PageStates";

type Notification = {
  id: number;
  kind: "assignment" | "follow_up" | "overdue";
  summary: string;
  lead_id: number | null;
  follow_up_id: number | null;
  created_at: string;
  read_at: string | null;
};
type InboxResponse = { unread_count: number; results: Notification[] };

export function NotificationInbox() {
  const [inbox, setInbox] = useState<InboxResponse | null>(null);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setError("");
    try {
      setInbox(await apiRequest<InboxResponse>("/api/notifications/"));
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not load notifications.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);

  async function markRead(item: Notification) {
    if (item.read_at) return;
    try {
      const updated = await apiRequest<Notification>(`/api/notifications/${item.id}/read/`, { method: "POST" });
      setInbox((current) => current ? {
        unread_count: Math.max(0, current.unread_count - 1),
        results: current.results.map((notice) => notice.id === updated.id ? updated : notice),
      } : current);
    } catch (requestError: unknown) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not update the notification.");
    }
  }

  return (
    <div className="notification-inbox">
      <Button type="button" variant="secondary" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
        Notifications{inbox?.unread_count ? ` (${inbox.unread_count})` : ""}
      </Button>
      {open && <section className="notification-list" aria-label="Your notifications">
        <div className="notification-list-heading"><h2>Notifications</h2><Button type="button" variant="secondary" onClick={() => void load()}>Refresh</Button></div>
        {error && <ErrorState message={error} onRetry={() => void load()} />}
        {loading ? <LoadingState label="Loading notifications…" /> : inbox?.results.length ? <ol>
          {inbox.results.map((item) => <li className={item.read_at ? "is-read" : "is-unread"} key={item.id}>
            <p>{item.summary}</p>
            <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
            <div className="notification-actions">
              {!item.read_at && <Button type="button" variant="secondary" onClick={() => void markRead(item)}>Mark read</Button>}
              {item.lead_id && <a href={`/?lead=${item.lead_id}`}>Open lead</a>}
            </div>
          </li>)}
        </ol> : <p className="page-state">You have no notifications.</p>}
      </section>}
    </div>
  );
}
