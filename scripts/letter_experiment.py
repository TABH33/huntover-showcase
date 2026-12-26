"""Measures premium tokens per letter. Run inside the api container (see docs/DECISIONS.md).

single: two letters written one per call, not stored, to compare PREMIUM_EFFORT settings.
batch:  the top jobs written for real with LETTER_BATCH_SIZE, using the daily pipeline code path.
"""

import sys
from pathlib import Path

from sqlmodel import Session

from app.db.session import engine
from app.jobs import build_pipeline
from app.modules.documents.service import describe_title_only

USER_ID = 1
OUTPUT = Path("data/tmp/letter_experiments")


def waiting_jobs(pipeline):
    steps = pipeline._steps  # noqa: SLF001 - one-off measuring script
    qualified = steps.scoring.qualified_jobs(pipeline._rules.scoring.threshold)  # noqa: SLF001
    ranked = sorted(steps.applied.recommendable(qualified), key=lambda j: j.fit_score or 0)
    return steps, list(reversed(ranked))


def run_single(label: str, count: int) -> None:
    with Session(engine) as session:
        pipeline = build_pipeline(session, USER_ID)
        steps, jobs = waiting_jobs(pipeline)
        letters = steps.letters
        tools = letters._tools  # noqa: SLF001
        profile = letters._profiles.get_profile()  # noqa: SLF001
        OUTPUT.mkdir(parents=True, exist_ok=True)
        for job in jobs[:count]:
            before = tools.meter.totals()
            text = describe_title_only(job)
            facts = f"{text}\nTITLE TO USE IN THE LETTER: {job.title}"
            notes = tools.briefing.brief_for(job.id).notes
            from app.core.descriptions import describe_letter_facts  # noqa: PLC0415

            drafted = tools.writer.write_letter(describe_letter_facts(profile, notes, text), facts)
            after = tools.meter.totals()
            (OUTPUT / f"{label}-{job.id}.txt").write_text(
                "\n\n".join(drafted.paragraphs), encoding="utf-8"
            )
            print(
                f"{label} job {job.id} score {job.fit_score}: calls {after.calls - before.calls}, "
                f"tokens {after.tokens - before.tokens}, words {drafted.word_count}, "
                f"flags {drafted.flags}"
            )


def run_batch(limit: int) -> None:
    with Session(engine) as session:
        pipeline = build_pipeline(session, USER_ID)
        steps, jobs = waiting_jobs(pipeline)
        report = steps.letters.write_title_based_letters(jobs, limit)
        print(report.model_dump_json())
        print(steps.letters._tools.run_log.last())  # noqa: SLF001


if __name__ == "__main__":
    if sys.argv[1] == "single":
        run_single(sys.argv[2], int(sys.argv[3]))
    else:
        run_batch(int(sys.argv[2]))
