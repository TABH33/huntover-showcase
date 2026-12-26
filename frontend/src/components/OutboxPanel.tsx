import { api } from "../api/client";
import type { OutboxSummary, ResolverSummary } from "../api/types";
import { useResource } from "../hooks/useResource";

export function ResolverPanel() {
  const summary = useResource(() => api.get<ResolverSummary>("/resolver/summary"));
  const data = summary.data;
  if (!data) return null;
  return (
    <div className="card tile stack">
      <p className="muted small">Employer sites checked</p>
      <p className="figure">{data.checked}</p>
      <p className="muted small">
        {data.full_ads} full ads · {data.emails} application emails · {data.portal_only} portal only
      </p>
    </div>
  );
}

export function OutboxPanel() {
  const summary = useResource(() => api.get<OutboxSummary>("/outbox/summary"));
  const data = summary.data;
  if (!data) return null;
  const state = !data.enabled
    ? "Sending is off"
    : !data.can_send
      ? "Reconnect Gmail to allow sending"
      : data.preview
        ? "First week: you approve each email"
        : "Autopilot";
  return (
    <div className="card tile stack">
      <p className="muted small">Application emails</p>
      <p className="figure">
        {data.sent_today} / {data.daily_cap} today
      </p>
      <p className="muted small">
        {data.pending_approval} to approve · {data.queued} queued · {data.sent} sent · {data.bounced} bounced
      </p>
      <p className="muted small">{state}</p>
    </div>
  );
}
