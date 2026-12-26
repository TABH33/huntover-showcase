import { api } from "../api/client";
import type { LetterRun, SearchCredits, UsageSummary } from "../api/types";
import { formatDateTime } from "../components/format";
import { Page } from "../components/Page";
import { UsageBar } from "../components/UsageBar";
import { useResource } from "../hooks/useResource";

const SUBSCRIPTION_SPEND_LABEL = "API-equivalent cost (estimate, not billed on your subscription)";

export function UsagePage() {
  const usage = useResource(() => api.get<UsageSummary>("/usage"));
  const credits = useResource(() => api.get<SearchCredits>("/usage/search"));
  const letterRun = useResource(() => api.get<LetterRun | null>("/usage/letters"));
  const data = usage.data;
  const pausedUntil = data ? (data.paused_until ?? data.resumes_at) : null;

  return (
    <Page title="Usage" subtitle="Premium AI against your caps" error={usage.error} loading={usage.loading}>
      {data && (
        <div className="card stack">
          {pausedUntil && (
            <p className="error over-note" role="alert">
              Premium paused until {formatDateTime(pausedUntil)}, using local
            </p>
          )}
          <UsageBar label="Calls in the last 24 hours" used={data.today.calls} cap={data.caps.premium_calls_per_day} />
          <UsageBar label="Tokens in the last 24 hours" used={data.today.tokens} cap={data.caps.premium_tokens_per_day} />
          <SpendRow data={data} />
          <p className="muted small">
            Cache reads (not counted against the cap): {data.today.cache_read_tokens.toLocaleString()} tokens today.
          </p>
        </div>
      )}
      {letterRun.data && (
        <div className="card stack">
          <h3>Last letter run</h3>
          <p>
            {formatDateTime(letterRun.data.started_at)}: {letterRun.data.calls} calls, {letterRun.data.tokens.toLocaleString()} tokens,{" "}
            {letterRun.data.letters} letters, <strong>{letterRun.data.tokens_per_letter.toLocaleString()} tokens per letter</strong>
          </p>
          <p className="muted small">
            {letterRun.data.batch_size > 1 ? `${letterRun.data.batch_size} letters per call` : "One letter per call"}
          </p>
        </div>
      )}
      {credits.data?.configured && (
        <div className="card stack">
          <h3>Website search (Tavily)</h3>
          {credits.data.used !== null && credits.data.limit !== null && (
            <UsageBar label="Credits this month" used={credits.data.used} cap={credits.data.limit} />
          )}
          <UsageBar label="Searches today" used={credits.data.searches_today} cap={credits.data.daily_cap} />
          <p className="muted small">Used to find company websites and job pages. Results are cached for 30 days.</p>
        </div>
      )}
    </Page>
  );
}

function SpendRow({ data }: { data: UsageSummary }) {
  const spent = Math.round(data.this_month.cost_aud * 100) / 100;
  if (data.premium_mode === "subscription") {
    return (
      <p className="muted small">
        {SUBSCRIPTION_SPEND_LABEL}: {spent.toLocaleString()} AUD this month
      </p>
    );
  }
  return <UsageBar label="Spend this month (AUD)" used={spent} cap={data.caps.monthly_budget_aud} unit="AUD" />;
}
