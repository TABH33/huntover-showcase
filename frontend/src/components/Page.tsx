import type { ReactNode } from "react";

import { ErrorNote } from "./ErrorNote";

interface PageProps {
  title: string;
  subtitle?: string;
  error?: string;
  loading?: boolean;
  children: ReactNode;
}

export function Page({ title, subtitle, error = "", loading = false, children }: PageProps) {
  return (
    <section>
      <h1>{title}</h1>
      {subtitle && <p className="subtitle">{subtitle}</p>}
      <ErrorNote message={error} />
      {loading && !error ? <p className="muted">Loading…</p> : children}
    </section>
  );
}
