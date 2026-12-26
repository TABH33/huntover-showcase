from datetime import date

from app.adapters.mail_sender import OutgoingMail
from app.modules.reports.schemas import ReportFacts
from app.modules.rescore import ScoreMove

TOP_JOBS_SHOWN = 3
REPORT_DATE_FORMAT = "%d %b %Y"


def compose_report(facts: ReportFacts, today: date, dashboard_url: str) -> tuple[str, str]:
    subject = f"Hunt\u00d8ver daily report \u2013 {today.strftime(REPORT_DATE_FORMAT)}"
    sections = [
        describe_progress(facts),
        describe_new_jobs(facts),
        *describe_rescore(facts),
        describe_replies(facts),
        describe_usage(facts),
        describe_failures(facts),
        f"Dashboard: {dashboard_url}",
    ]
    return subject, "\n\n".join(sections)


def build_report_mail(to_address: str, content: tuple[str, str], from_name: str) -> OutgoingMail:
    subject, body = content
    return OutgoingMail(to_address=to_address, subject=subject, body=body, from_name=from_name)


def describe_progress(facts: ReportFacts) -> str:
    target = facts.digest.daily_target
    by_kind = facts.digest.waiting.by_kind
    return "\n".join(
        [
            f"Applications today: {target.applied_today} of {target.target}",
            f"Ready to apply: {by_kind.get('ready_to_apply', 0)}",
            f"Quick apply: {by_kind.get('quick_apply', 0)}",
            f"Emails waiting for your approval: {facts.emails_waiting}",
        ]
    )


def describe_new_jobs(facts: ReportFacts) -> str:
    jobs = facts.digest.new_top_jobs[:TOP_JOBS_SHOWN]
    if not jobs:
        return "New matches: none since yesterday."
    lines = [f"  {job.fit_score}  {job.title}, {job.company}" for job in jobs]
    return "\n".join(["New matches (top 3 by score):", *lines])


def describe_rescore(facts: ReportFacts) -> list[str]:
    summary = facts.rescore
    if summary is None:
        return []
    header = (
        f"Full re-score finished: {summary.rescored} open jobs scored again by the local model."
    )
    if summary.failed:
        header += f" {summary.failed} could not be scored and kept their old score."
    sections = [
        header,
        describe_movers("Biggest rises", summary.risers),
        describe_movers("Biggest falls", summary.fallers),
        "\n".join(
            [
                "New top 10:",
                *(f"  {job.score}  {job.title}, {job.company}" for job in summary.top_jobs),
            ]
        ),
    ]
    return ["\n\n".join(section for section in sections if section)]


def describe_movers(heading: str, moves: list[ScoreMove]) -> str:
    if not moves:
        return f"{heading}: none."
    lines = [
        f"  {move.before} to {move.after} ({move.change:+d})  {move.title}, {move.company}"
        for move in moves
    ]
    return "\n".join([f"{heading}:", *lines])


def describe_replies(facts: ReportFacts) -> str:
    replies = facts.digest.replies
    if not replies:
        return "Replies, interviews and assessments: none since yesterday."
    lines = []
    for reply in replies:
        due = f" (due {reply.due_on.strftime('%d %b')})" if reply.due_on else ""
        note = f": {reply.note}" if reply.note else ""
        lines.append(
            f"  {reply.status.replace('_', ' ')} - {reply.title}, {reply.company}{due}{note}"
        )
    return "\n".join(["Replies, interviews and assessments:", *lines])


def describe_usage(facts: ReportFacts) -> str:
    usage = facts.digest.usage
    line = (
        f"Premium use today: {usage.calls_today} of {usage.call_cap} calls, "
        f"{usage.tokens_today:,} of {usage.token_cap:,} tokens. "
        f"This month: A${usage.month_cost_aud:.2f} of A${usage.month_budget_aud:.2f}."
    )
    if usage.paused_until:
        line += f" Premium is paused until {usage.paused_until:%d %b %H:%M} UTC."
    return line


def describe_failures(facts: ReportFacts) -> str:
    if not facts.failures:
        return "Problems: nothing failed."
    return "\n".join(["Problems:", *(f"  - {failure}" for failure in facts.failures)])
