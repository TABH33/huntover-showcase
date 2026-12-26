from app.adapters.letter_fact_check import (
    MODEL_CHECK_INCOMPLETE,
    AiFactChecker,
    CheckedLetterWriter,
    ClaimReport,
    ClaimVerdict,
    unseen_terms,
)
from app.adapters.letter_writing import AiLetterWriter, BatchedJob, DraftedLetter
from fakes import FakeTaskAi

FACTS = "Skills: Python, FastAPI. Delivered 600 automated tests. Bachelor of IT, Oct 2026."


class ScriptedWriter:
    def __init__(self, drafts: list[str]) -> None:
        self._drafts = drafts
        self.job_texts: list[str] = []

    def write_letter(self, profile_text: str, job_text: str) -> DraftedLetter:
        self.job_texts.append(job_text)
        return DraftedLetter([self._drafts.pop(0)], "fake-model")


class ScriptedChecker:
    def __init__(self, results: list[list[str]]) -> None:
        self._results = results

    def unsupported_claims(self, letter: str, facts: str, context: str) -> list[str]:
        return self._results.pop(0)


def test_a_letter_with_only_supported_claims_is_returned_unflagged() -> None:
    writer = ScriptedWriter(["I use Python."])

    draft = CheckedLetterWriter(writer, ScriptedChecker([[]])).write_letter(FACTS, "job")

    assert draft.flags == []


def test_unsupported_claims_trigger_one_rewrite_that_names_them() -> None:
    writer = ScriptedWriter(["I hold an AWS certificate.", "I use Python."])
    checker = ScriptedChecker([["AWS certificate"], []])

    draft = CheckedLetterWriter(writer, checker).write_letter(FACTS, "job")

    assert draft.paragraphs == ["I use Python."]
    assert "AWS certificate" in writer.job_texts[1]


def test_claims_that_survive_the_rewrite_are_flagged_for_review() -> None:
    writer = ScriptedWriter(["I hold an AWS certificate.", "I am AWS certified."])
    checker = ScriptedChecker([["AWS certificate"], ["AWS certified"]])

    draft = CheckedLetterWriter(writer, checker).write_letter(FACTS, "job")

    assert draft.flags == ["AWS certified"]


def test_numbers_and_tool_names_missing_from_the_sources_are_found() -> None:
    letter = "I have 5 years with Kubernetes and wrote 600 tests in FastAPI."

    assert unseen_terms(letter, FACTS, []) == ["5", "Kubernetes"]


def test_the_model_check_reports_unsupported_claims_and_the_backstop_adds_unseen_terms() -> None:
    report = ClaimReport(
        claims=[ClaimVerdict(claim="led 50 engineers", supported=False)]
    ).model_dump_json()
    checker = AiFactChecker(FakeTaskAi(report))

    found = checker.unsupported_claims("I know Terraform.", FACTS, "role text")

    assert found == ["led 50 engineers", "Terraform"]


def test_a_spelled_out_month_is_not_reported_as_an_unseen_term() -> None:
    assert unseen_terms("It is valid until 15 March.", "valid until 15 Mar", []) == []


def test_an_incomplete_model_check_flags_the_letter_without_a_rewrite() -> None:
    writer = ScriptedWriter(["I use Python."])
    checker = ScriptedChecker([[MODEL_CHECK_INCOMPLETE]])

    draft = CheckedLetterWriter(writer, checker).write_letter(FACTS, "job")

    assert draft.flags == [MODEL_CHECK_INCOMPLETE]
    assert len(writer.job_texts) == 1


def test_a_failed_model_reply_becomes_the_incomplete_flag() -> None:
    checker = AiFactChecker(FakeTaskAi("not json at all"))

    assert MODEL_CHECK_INCOMPLETE in checker.unsupported_claims("I use Python.", FACTS, "role")


PARAGRAPH = " ".join(["word"] * 100)


def batch_reply(*ids: str) -> str:
    body = f"Acme ships maps. {PARAGRAPH}\n\n{PARAGRAPH}\n\n{PARAGRAPH}"
    return "\n\n".join(f"=== JOB {key} ===\n{body}" for key in ids)


def test_one_call_returns_a_letter_for_each_job() -> None:
    ai = FakeTaskAi(batch_reply("1", "2", "3"))

    drafts = AiLetterWriter(ai).write_letters(
        "profile", [BatchedJob("1", "a"), BatchedJob("2", "b"), BatchedJob("3", "c")]
    )

    assert sorted(drafts) == ["1", "2", "3"] and len(ai.requests) == 1


def test_a_batched_letter_that_breaks_the_rules_is_left_out() -> None:
    reply = "=== JOB 1 ===\nFar too short."

    drafts = AiLetterWriter(FakeTaskAi(reply)).write_letters("profile", [BatchedJob("1", "a")])

    assert drafts == {}


def test_each_batched_letter_is_fact_checked_on_its_own() -> None:
    class Inner(ScriptedWriter):
        def write_letters(self, profile_text, jobs):
            return {job.key: DraftedLetter([f"Letter {job.key}."], "fake-model") for job in jobs}

    checker = ScriptedChecker([[], ["AWS certificate"], ["AWS certificate"]])
    writer = Inner(["Rewritten."])

    drafts = CheckedLetterWriter(writer, checker).write_letters(
        FACTS, [BatchedJob("1", "a"), BatchedJob("2", "b")]
    )

    assert drafts["1"].flags == []
    assert drafts["2"].paragraphs == ["Rewritten."] and drafts["2"].flags == ["AWS certificate"]


def test_the_checker_flags_a_company_figure_that_has_no_source_even_when_the_model_does_not() -> (
    None
):
    ai = FakeTaskAi(ClaimReport(claims=[]).model_dump_json())
    notes = "COMPANY NOTES\n- Has 31 offices. (source: https://x.example)"
    context = "We serve 4,000 customers.\nTITLE TO USE IN THE LETTER: Engineer"

    flags = AiFactChecker(ai).unsupported_claims(
        "Your 4,000 customers and 31 offices matter.", f"{FACTS}\n{notes}", context
    )

    assert flags == ["figure with no source: 4,000"]


def test_the_checker_asks_the_model_to_treat_unsourced_company_claims_as_unsupported() -> None:
    ai = FakeTaskAi(ClaimReport(claims=[]).model_dump_json())

    AiFactChecker(ai).unsupported_claims("Hello.", FACTS, "job")

    assert "ends with its source" in ai.requests[0].instructions
