export type ActionKind =
  | "employer_activity"
  | "assessment"
  | "upcoming"
  | "needs_action"
  | "ready_to_apply"
  | "follow_up"
  | "quick_apply"
  | "review";

export interface CopyBlock {
  label: string;
  text: string;
}

export interface ActionDownload {
  label: string;
  url: string;
}

export interface ActionItem {
  key: string;
  kind: ActionKind;
  title: string;
  company: string;
  reason: string;
  url: string;
  job_id: number | null;
  application_id: number | null;
  follow_up_id: number | null;
  review_id: number | null;
  score: number | null;
  due_on: string | null;
  letter_ready: boolean;
  pinned: boolean;
  assist_url: string;
  blocks: CopyBlock[];
  downloads: ActionDownload[];
}

export interface AppliedNote {
  application_id: number;
  summary: string;
  same_role: boolean;
}

export interface Job {
  id: number;
  title: string;
  company: string;
  url: string;
  location: string;
  salary: string;
  source: string;
  description: string;
  fit_score: number | null;
  model_score: number | null;
  thin_ad: boolean;
  pinned: boolean;
  fit_reasons: string[];
  missing_skills: string[];
  careers_url: string;
  ats_kind: string;
  apply_email: string;
  apply_email_source: string;
  apply_email_context: string;
  portal_only: boolean;
  resolver_status: string;
  resolver_checked_at: string | null;
  application: AppliedNote | null;
}

export interface CompanyResearch {
  summary: string;
  product: string;
  tech_stack: string[];
  recent_news: string[];
  hiring_manager: string;
  basis: string;
  website: string;
}

export interface FitDetails {
  score: number;
  reasons: string[];
  missing_skills: string[];
}

export interface Letter {
  id: number;
  version: number;
  text: string;
  word_count: number;
  flags: string[];
  title_based?: boolean;
}

export interface PasteAdResult {
  job: Job;
  fit: FitDetails;
  qualifies: boolean;
  letter: Letter | null;
  problem: string;
}

export type ApplicationStatus =
  | "applied"
  | "waiting"
  | "assessment"
  | "interview"
  | "offer"
  | "rejected"
  | "closed"
  | "needs_action"
  | "withdrawn";

export interface Application {
  id: number;
  job_id: number;
  title: string;
  company: string;
  url: string;
  status: ApplicationStatus;
  next_step: string;
  contact_email: string;
  follow_up_on: string | null;
  applied_at: string | null;
  employer_activity_at: string | null;
  activity_sender: string;
  activity_excerpt: string;
  due_on: string | null;
  action_url: string;
}

export interface StatusEvent {
  from_status: string;
  to_status: string;
  source: string;
  note: string;
  created_at: string;
}

export interface ReplyEvent {
  application_id: number;
  title: string;
  company: string;
  status: string;
  note: string;
  received_at: string;
  due_on?: string | null;
}

export interface Digest {
  generated_at: string;
  new_top_jobs: Job[];
  top_jobs: Job[];
  waiting: { total: number; by_kind: Record<string, number> };
  replies: ReplyEvent[];
  usage: {
    calls_today: number;
    call_cap: number;
    tokens_today: number;
    token_cap: number;
    month_cost_aud: number;
    month_budget_aud: number;
    paused_until: string | null;
    resumes_at: string | null;
  };
  daily_target: { target: number; applied_today: number; min_fit_score: number; eligible_jobs: number };
}

export interface UsageTotals {
  calls: number;
  tokens: number;
  cost_aud: number;
  cache_read_tokens: number;
}

export interface LetterRun {
  started_at: string;
  batch_size: number;
  calls: number;
  tokens: number;
  letters: number;
  tokens_per_letter: number;
}

export interface UsageSummary {
  caps: { premium_calls_per_day: number; premium_tokens_per_day: number; monthly_budget_aud: number };
  today: UsageTotals;
  this_month: UsageTotals;
  paused_until: string | null;
  resumes_at: string | null;
  premium_mode: "none" | "api_key" | "subscription";
}

export interface BankAnswer {
  id: number;
  topic: string;
  question: string;
  answer: string;
  updated_at: string;
  last_used_at: string | null;
}

export interface ProfileAnswer {
  field: string;
  question: string;
  answer: string;
  kind: "choice" | "text";
}

export interface AnswerBook {
  from_profile: ProfileAnswer[];
  saved: BankAnswer[];
  unanswered: string[];
}

export interface AnswerSuggestion {
  question: string;
  topic: string;
  answer: string;
  source: "profile" | "bank" | "adapted" | "none";
  needs_review: boolean;
  reason: string;
}

export type OutboundStatus = "pending_approval" | "queued" | "sent" | "failed" | "bounced" | "cancelled";

export interface OutboundEmail {
  id: number;
  company: string;
  kind: "application" | "speculative";
  to_address: string;
  subject: string;
  body: string;
  flags: string[];
  fit_score: number | null;
  status: OutboundStatus;
  scheduled_for: string | null;
  sent_at: string | null;
  error: string;
  attachments?: string[];
}

export interface OutboxSummary {
  enabled: boolean;
  can_send: boolean;
  pending_approval: number;
  queued: number;
  sent: number;
  bounced: number;
  sent_today: number;
  daily_cap: number;
  preview: boolean;
}

export interface ResolverSummary {
  checked: number;
  full_ads: number;
  emails: number;
  portal_only: number;
  waiting: number;
}

export interface SearchCredits {
  configured: boolean;
  used: number | null;
  limit: number | null;
  searches_today: number;
  daily_cap: number;
}

export interface AutopilotStatus {
  paused: boolean;
  paused_at: string | null;
}

export interface BackgroundTask {
  id: string;
  kind: string;
  label: string;
  state: "running" | "done" | "failed";
  step: string;
  error: string;
  started_at: string;
  finished_at: string | null;
}

export interface DayCount {
  day: string;
  count: number;
  imported?: number;
}

export interface TodayStats {
  applied_today: number;
  daily_target: number;
  applied_this_week: number;
  applied_last_week: number;
  week_change_ready: boolean;
  imported_total: number;
  applied_30_days: number;
  replies_30_days: number;
  response_rate: number | null;
  per_day: DayCount[];
  pipeline: {
    jobs_found: number;
    fit_50_plus: number;
    fit_60_plus: number;
    applied: number;
    replied: number;
    interviews: number;
  };
  next_run: string;
  interviews_and_assessments: number;
  next_due_company: string;
  next_due_on: string | null;
}

export type AnalyticsRange = "7d" | "30d" | "all";

export interface AnalyticsOverview {
  range: AnalyticsRange;
  start: string;
  end: string;
  applications: number;
  per_day: DayCount[];
  replies: number;
  response_rate: number | null;
  median_days_to_reply: number | null;
  hours_saved: number;
  cumulative: { day: string; applied: number; target: number }[];
  channels: { channel: string; label: string; applications: number; replies: number; response_rate: number | null }[];
  fit_histogram: { label: string; count: number; worth_applying: boolean }[];
  sources: { label: string; count: number; share: number; companies: number; title_only: number }[];
  insight: string;
}
