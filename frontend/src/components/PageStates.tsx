import type { ReactNode } from "react";

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return <p className="page-state" role="status">{label}</p>;
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <section className="page-state" aria-label={title}>
      <h2>{title}</h2>
      {children && <p>{children}</p>}
    </section>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <section className="page-state page-error" role="alert">
      <p>{message}</p>
      {onRetry && <button className="link-button" onClick={onRetry} type="button">Try again</button>}
    </section>
  );
}
