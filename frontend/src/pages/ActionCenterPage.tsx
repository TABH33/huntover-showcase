import { api } from "../api/client";
import type { ActionItem, ActionKind, OutboundEmail } from "../api/types";
import { useActionCount } from "../components/ActionCount";
import { StageAction } from "../components/actions/StageAction";
import { ApplicationAction } from "../components/actions/ApplicationAction";
import { FollowUpAction } from "../components/actions/FollowUpAction";
import { ReadyAction } from "../components/actions/ReadyAction";
import { ReviewAction } from "../components/actions/ReviewAction";
import { EmailApproval } from "../components/EmailApproval";
import { Page } from "../components/Page";
import { UndoProvider } from "../components/UndoApplied";
import { useResource } from "../hooks/useResource";

const SECTIONS: { kind: ActionKind; title: string }[] = [
  { kind: "employer_activity", title: "Employer activity" },
  { kind: "assessment", title: "Assessments" },
  { kind: "upcoming", title: "Coming up" },
  { kind: "needs_action", title: "Needs your action" },
  { kind: "ready_to_apply", title: "Ready to apply" },
  { kind: "follow_up", title: "Follow-up due" },
  { kind: "quick_apply", title: "Quick apply (title-based)" },
  { kind: "review", title: "Review" },
];

type Handler = (props: { item: ActionItem; onChanged: () => void }) => JSX.Element;

const HANDLERS: Record<ActionKind, Handler> = {
  employer_activity: ApplicationAction,
  assessment: StageAction,
  upcoming: StageAction,
  needs_action: ApplicationAction,
  ready_to_apply: ReadyAction,
  follow_up: FollowUpAction,
  quick_apply: ReadyAction,
  review: ReviewAction,
};

export function ActionCenterPage() {
  const items = useResource(() => api.get<ActionItem[]>("/action-center"));
  const emails = useResource(() => api.get<OutboundEmail[]>("/outbox"));
  const { refresh } = useActionCount();

  function changed() {
    items.reload();
    emails.reload();
    refresh();
  }

  const all = items.data ?? [];
  const approvals = (emails.data ?? []).filter((email) => email.status === "pending_approval");
  return (
    <UndoProvider onUndone={changed}>
    <Page
      title="Action Center"
      subtitle={`${all.length + approvals.length} waiting for you`}
      error={items.error}
      loading={items.loading && items.data === null}
    >
      {all.length + approvals.length === 0 && <p className="muted">Nothing is waiting. New work lands here after the next run.</p>}
      {approvals.length > 0 && (
        <div>
          <h2>Emails to approve ({approvals.length})</h2>
          <div className="stack">
            {approvals.map((email) => (
              <EmailApproval key={email.id} email={email} onChanged={changed} />
            ))}
          </div>
        </div>
      )}
      {SECTIONS.map((section) => {
        const inSection = all.filter((item) => item.kind === section.kind);
        if (inSection.length === 0) return null;
        const Handle = HANDLERS[section.kind];
        return (
          <div key={section.kind}>
            <h2>
              {section.title} ({inSection.length})
            </h2>
            <div className="stack">
              {inSection.map((item) => (
                <Handle key={item.key} item={item} onChanged={changed} />
              ))}
            </div>
          </div>
        );
      })}
    </Page>
    </UndoProvider>
  );
}
