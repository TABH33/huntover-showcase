from datetime import date
from pathlib import Path

import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.adapters.cover_letter_file import CoverLetter, DocxCoverLetterFile, build_file_name
from app.adapters.letter_writing import AiLetterWriter
from app.core.company_brief import CompanyBrief
from app.core.errors import (
    AiReplyError,
    JobAdTooThinError,
    JobNotFoundError,
    LetterNotFoundError,
)
from app.core.job_text import short_title
from app.db.models import ProfileData
from app.modules.documents import DocumentService, DocumentTools, LetterRunRecord
from app.modules.documents.schemas import PremiumTotals
from app.modules.documents.service import with_work_rights
from app.modules.inbox import FitDetails, InboxService, JobResolution, NewJob
from app.modules.profile import ProfileService
from fakes import (
    FakeCompanyBriefing,
    FakeCoverLetterFile,
    FakeFullAdSource,
    FakeLetterWriter,
    FakeTaskAi,
    InMemoryJobRepository,
    InMemoryLetterRepository,
    InMemoryProfileRepository,
)


def words(count: int) -> str:
    return " ".join(["word"] * count)


FULL_AD = words(120)


def build_document_service(
    directory: Path,
    brief: CompanyBrief | None = None,
    profile_fields: dict | None = None,
    **tool_overrides: object,
):
    profiles = ProfileService(InMemoryProfileRepository())
    fields = {"has_full_work_rights": True, **(profile_fields or {})}
    profiles.save_profile(
        ProfileData(
            full_name="Ada Lovelace Example",
            email="ada@example.com",
            phone="0400 000 000",
            linkedin="in/ada",
            **fields,
        )
    )
    inbox = InboxService(InMemoryJobRepository())
    files, letters = FakeCoverLetterFile(directory), InMemoryLetterRepository()
    tools = DocumentTools(
        **{
            "writer": FakeLetterWriter(),
            "files": files,
            "letters": letters,
            "briefing": FakeCompanyBriefing(brief),
            "ads": FakeFullAdSource(FULL_AD),
            **tool_overrides,
        }
    )
    return DocumentService(profiles, inbox, tools), inbox, files, letters


def test_a_drafted_letter_is_stored_with_its_job_version_and_provider(tmp_path: Path) -> None:
    service, inbox, _, letters = build_document_service(tmp_path)
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))

    first = service.draft_cover_letter(job.id)
    second = service.draft_cover_letter(job.id)

    assert (first.version, second.version, first.provider) == (1, 2, "fake-model")
    assert first.text == (
        "First paragraph.\n\nSecond paragraph. I have full working rights in Australia."
    )
    assert letters.letters[0].job_id == job.id


def test_a_stub_ad_is_replaced_by_the_fetched_full_ad_before_writing(tmp_path: Path) -> None:
    service, inbox, _, _ = build_document_service(tmp_path)
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio", description="stub"))

    service.draft_cover_letter(job.id)

    stored = inbox.get_job(job.id)
    assert (stored.description, stored.thin_ad) == (FULL_AD, False)


def test_a_job_with_a_full_ad_is_not_fetched_again(tmp_path: Path) -> None:
    ads = FakeFullAdSource(FULL_AD)
    service, inbox, _, _ = build_document_service(tmp_path, ads=ads)
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio", description=FULL_AD))

    service.draft_cover_letter(job.id)

    assert ads.asked == []


def test_a_stub_ad_that_cannot_be_fetched_flags_the_job_and_writes_no_letter(
    tmp_path: Path,
) -> None:
    service, inbox, _, letters = build_document_service(tmp_path, ads=FakeFullAdSource(""))
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio", description="stub"))

    with pytest.raises(JobAdTooThinError):
        service.draft_cover_letter(job.id)

    assert inbox.get_job(job.id).thin_ad
    assert letters.letters == []


def test_a_fetched_ad_that_is_still_a_stub_does_not_count(tmp_path: Path) -> None:
    service, inbox, _, _ = build_document_service(tmp_path, ads=FakeFullAdSource("too short"))
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))

    with pytest.raises(JobAdTooThinError):
        service.draft_cover_letter(job.id)


def test_the_word_file_is_built_from_the_stored_text_and_named_for_the_person_and_company(
    tmp_path: Path,
) -> None:
    service, inbox, files, _ = build_document_service(tmp_path)
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))
    service.draft_cover_letter(job.id)

    path = service.create_cover_letter_file(job.id)

    assert path.name == "Ada_Lovelace_Example_Example_Studio_Cover_Letter.docx"
    letter, _ = files.saved[0]
    assert (letter.company, letter.job_title) == ("Example Studio", "Programmer")
    assert letter.signature_line == "Ada Lovelace Example | 0400 000 000 | ada@example.com | in/ada"
    assert letter.greeting == "Dear Hiring Team,"
    assert letter.paragraphs == [
        "First paragraph.",
        "Second paragraph. I have full working rights in Australia.",
    ]


def test_a_file_can_be_rebuilt_from_the_database_at_any_time(tmp_path: Path) -> None:
    service, inbox, _, _ = build_document_service(tmp_path)
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))
    service.draft_cover_letter(job.id)
    path = service.create_cover_letter_file(job.id)
    path.unlink()

    assert service.create_cover_letter_file(job.id).exists()


def test_a_file_needs_a_drafted_letter(tmp_path: Path) -> None:
    service, inbox, _, _ = build_document_service(tmp_path)
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))

    with pytest.raises(LetterNotFoundError):
        service.create_cover_letter_file(job.id)


def test_cover_letter_for_unknown_job_is_reported(tmp_path: Path) -> None:
    service, _, _, _ = build_document_service(tmp_path)

    with pytest.raises(JobNotFoundError):
        service.draft_cover_letter(99)


def test_file_name_survives_symbols_and_accents() -> None:
    assert build_file_name("José de Almeida", "R&T / Games!") == (
        "José_de_Almeida_R_T_Games_Cover_Letter.docx"
    )


def test_docx_is_a4_calibri_justified_and_plain(tmp_path: Path) -> None:
    letter = CoverLetter(
        signature_line="Ada Example | ada@example.com",
        company="Example Studio",
        job_title="Programmer",
        written_on=date(2026, 12, 21),
        paragraphs=["Body paragraph one."],
    )

    path = DocxCoverLetterFile(tmp_path).save(letter, "letter.docx")

    document = Document(path)
    section = document.sections[0]
    body = next(p for p in document.paragraphs if p.text == "Body paragraph one.")
    assert document.styles["Normal"].font.name == "Calibri"
    assert body.alignment == WD_ALIGN_PARAGRAPH.JUSTIFY
    assert round(section.page_width.cm, 1) == 21.0
    assert round(section.page_height.cm, 1) == 29.7
    assert not document.tables and len(document.inline_shapes) == 0
    assert not section.header.paragraphs[0].text and not section.footer.paragraphs[0].text
    texts = [p.text for p in document.paragraphs]
    assert texts[-2:] == ["Kind regards,", "Ada Example | ada@example.com"]
    assert "Dear Hiring Team," in texts
    assert "21 December 2026" in texts
    assert "Hiring Team\nExample Studio" in texts
    assert "Application for Programmer" in texts


def test_ai_letter_writer_splits_the_reply_and_names_the_provider() -> None:
    reply = f"{words(150)}\n\n{words(150)}\n\n"

    drafted = AiLetterWriter(FakeTaskAi(reply)).write_letter("profile", "job")

    assert (len(drafted.paragraphs), drafted.word_count, drafted.provider) == (2, 300, "fake-model")


def test_a_letter_outside_250_to_400_words_is_redrafted() -> None:
    client = FakeTaskAi([words(100), words(300)])

    drafted = AiLetterWriter(client).write_letter("profile", "job")

    assert drafted.word_count == 300
    assert "100 words" in client.prompts[1]


def test_a_model_that_keeps_missing_the_length_is_an_error() -> None:
    with pytest.raises(AiReplyError):
        AiLetterWriter(FakeTaskAi(words(500))).write_letter("profile", "job")


def test_an_overlong_letter_is_shortened_by_dropping_closing_sentences() -> None:
    sentence = " ".join(["word"] * 49) + "."
    paragraph = " ".join([sentence] * 4)  # 196 words
    reply = f"{paragraph}\n\n{paragraph}\n\n{paragraph}"

    drafted = AiLetterWriter(FakeTaskAi(reply)).write_letter("profile", "job")

    assert 250 <= drafted.word_count <= 400
    assert drafted.paragraphs[0] == paragraph


def test_ai_letter_writer_rejects_an_empty_reply() -> None:
    with pytest.raises(AiReplyError):
        AiLetterWriter(FakeTaskAi("  \n\n ")).write_letter("profile", "job")


def test_a_letter_containing_model_reasoning_is_rejected():
    words = " ".join(["word"] * 100)
    reasoning = "Okay, the user wants a letter. " + words
    ai = FakeTaskAi([f"{reasoning}\n\n{words}\n\n{words}"] * 3)

    with pytest.raises(AiReplyError):
        AiLetterWriter(ai).write_letter("profile", "job")


def test_only_the_text_between_letter_tags_is_kept():
    words = " ".join(["word"] * 100)
    reply = f"Okay, the user wants a letter.\n\n<letter>{words}\n\n{words}\n\n{words}</letter>"

    draft = AiLetterWriter(FakeTaskAi(reply)).write_letter("profile", "job")

    assert draft.word_count == 300
    assert not draft.leaks_reasoning


def test_greeting_sign_off_and_stray_tags_are_removed_from_the_draft():
    words = " ".join(["word"] * 110)
    reply = (
        f"<letter>Dear Hiring Manager,\n\n{words}\n\n{words}\n\n{words}\n\n"
        "Sincerely,\nJordan Fictional\n</letter>"
    )

    draft = AiLetterWriter(FakeTaskAi(reply)).write_letter("profile", "job")

    assert len(draft.paragraphs) == 3
    assert all("<" not in paragraph for paragraph in draft.paragraphs)


def test_a_named_contact_from_research_becomes_the_greeting(tmp_path: Path) -> None:
    service, inbox, files, _ = build_document_service(
        tmp_path, CompanyBrief(notes="Makes games.", contact_name="Sam Rivera")
    )
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))
    service.draft_cover_letter(job.id)

    service.create_cover_letter_file(job.id)

    assert files.saved[0][0].greeting == "Dear Sam Rivera,"


def test_a_profile_without_work_rights_gets_no_work_rights_sentence(tmp_path: Path) -> None:
    service, inbox, _, _ = build_document_service(
        tmp_path, profile_fields={"has_full_work_rights": False}
    )
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))

    letter = service.draft_cover_letter(job.id)

    assert "working rights" not in letter.text


def test_a_stock_application_opening_is_asked_to_be_rewritten() -> None:
    words = " ".join(["word"] * 100)
    stock = f"I am excited to apply for this role. {words}"
    hooked = f"Acme ships maps for farms. {words}"
    ai = FakeTaskAi(
        [
            f"<letter>{stock}\n\n{words}\n\n{words}</letter>",
            f"<letter>{hooked}\n\n{words}\n\n{words}</letter>",
        ]
    )

    draft = AiLetterWriter(ai).write_letter("profile", "job")

    assert draft.paragraphs[0].startswith("Acme ships")


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        (
            "Frontend Software Engineer Graduate (Example Foundation) - 2027 Start (BS/MS)",
            "Frontend Software Engineer Graduate",
        ),
        ("Staff Software Engineer - Export", "Staff Software Engineer - Export"),
        ("Graduate AI Engineer", "Graduate AI Engineer"),
    ],
)
def test_bracketed_notes_and_intake_tails_are_dropped_from_the_title(title, expected) -> None:
    assert short_title(title) == expected


def test_work_rights_are_merged_into_the_closing_sentence(tmp_path: Path) -> None:
    profile = ProfileData(full_name="A B", email="a@example.com", has_full_work_rights=True)

    merged = with_work_rights(
        ["Opening.", "Middle. I would welcome the chance to discuss the team."], profile
    )

    assert merged[-1] == (
        "Middle. I have full working rights in Australia and would welcome the chance to "
        "discuss the team."
    )


def test_a_draft_that_volunteers_a_gap_is_asked_to_be_rewritten() -> None:
    words = " ".join(["word"] * 100)
    gap = f"Acme ships maps. I have not yet written Rust. {words}"
    clean = f"Acme ships maps. {words}"
    rest = f"\n\n{words}\n\n{words}</letter>"
    ai = FakeTaskAi([f"<letter>{gap}{rest}", f"<letter>{clean}{rest}"])

    draft = AiLetterWriter(ai).write_letter("profile", "job")

    assert "Rust" not in draft.paragraphs[0]


class RecordingWriter(FakeLetterWriter):
    def __init__(self) -> None:
        super().__init__()
        self.job_texts: list[str] = []

    def write_letter(self, profile_text: str, job_text: str):
        self.job_texts.append(job_text)
        return super().write_letter(profile_text, job_text)


def mark_resolved(inbox: InboxService, job_id: int):
    inbox.record_resolution(job_id, JobResolution(status="careers_only"))
    return inbox.get_job(job_id)


def test_a_title_based_letter_is_labelled_and_written_without_inventing_an_ad(tmp_path) -> None:
    writer = RecordingWriter()
    service, inbox, _, _ = build_document_service(tmp_path, writer=writer)
    job = inbox.add_job(NewJob(title="Junior Developer", company="Example Studio", description="x"))

    letter = service.draft_title_based_letter(job.id)

    assert letter.title_based
    assert "full ad is not available" in writer.job_texts[0]
    assert "Junior Developer" in writer.job_texts[0]


def test_title_based_letters_are_written_only_for_resolved_stub_jobs_without_a_letter(
    tmp_path,
) -> None:
    service, inbox, _, letters = build_document_service(tmp_path)
    unresolved = inbox.add_job(NewJob(title="Dev A", company="Studio A", description="x"))
    resolved = inbox.add_job(NewJob(title="Dev B", company="Studio B", description="x"))
    full = inbox.add_job(NewJob(title="Dev C", company="Studio C", description=FULL_AD))
    jobs = [unresolved, mark_resolved(inbox, resolved.id), full]

    report = service.write_title_based_letters(jobs, limit=5)

    assert report.written == 1
    assert [letter.job_id for letter in letters.letters] == [resolved.id]


def test_title_based_letters_respect_the_per_run_limit(tmp_path) -> None:
    service, inbox, _, _ = build_document_service(tmp_path)
    jobs = [
        mark_resolved(inbox, inbox.add_job(NewJob(title=f"Dev {n}", company=f"Studio {n}")).id)
        for n in range(3)
    ]

    assert service.write_title_based_letters(jobs, limit=2).written == 2


def three_resolved_jobs(inbox: InboxService, count: int) -> list:
    return [
        mark_resolved(inbox, inbox.add_job(NewJob(title=f"Dev {n}", company=f"Studio {n}")).id)
        for n in range(count)
    ]


def test_title_based_letters_are_written_several_to_a_call(tmp_path) -> None:
    writer = FakeLetterWriter()
    service, inbox, _, letters = build_document_service(tmp_path, writer=writer, batch_size=4)
    jobs = three_resolved_jobs(inbox, 5)

    report = service.write_title_based_letters(jobs, limit=10)

    assert [len(batch) for batch in writer.batches] == [4, 1]
    assert report.written == 5 and len(letters.letters) == 5 and writer.singles == 0
    assert all(letter.title_based for letter in letters.letters)


def test_a_letter_missing_from_the_batch_is_written_alone(tmp_path) -> None:
    writer = FakeLetterWriter()
    service, inbox, _, letters = build_document_service(tmp_path, writer=writer, batch_size=4)
    jobs = three_resolved_jobs(inbox, 3)
    writer._skip_in_batch = (str(jobs[1].id),)

    report = service.write_title_based_letters(jobs, limit=10)

    assert report.written == 3 and writer.singles == 1 and len(writer.batches) == 1


def test_the_batch_never_goes_beyond_the_run_limit(tmp_path) -> None:
    writer = FakeLetterWriter()
    service, inbox, _, _ = build_document_service(tmp_path, writer=writer, batch_size=4)
    jobs = three_resolved_jobs(inbox, 6)

    service.write_title_based_letters(jobs, limit=5)

    assert [len(batch) for batch in writer.batches] == [4, 1]


def test_letters_are_written_one_per_call_unless_batching_is_switched_on(tmp_path) -> None:
    writer = FakeLetterWriter()
    service, inbox, _, _ = build_document_service(tmp_path, writer=writer)

    service.write_title_based_letters(three_resolved_jobs(inbox, 3), limit=10)

    assert writer.batches == [] and writer.singles == 3


def test_the_highest_scoring_job_gets_its_letter_first(tmp_path) -> None:
    writer = RecordingWriter()
    service, inbox, _, _ = build_document_service(tmp_path, writer=writer)
    jobs = three_resolved_jobs(inbox, 3)
    for job, score in zip(jobs, (70, 95, 80), strict=True):
        inbox.record_fit(job.id, FitDetails(score=score, reasons=[], missing_skills=[]))

    service.write_title_based_letters([inbox.get_job(job.id) for job in jobs], limit=1)

    assert writer.job_texts[0].startswith(f"Title: {jobs[1].title}")


class StepMeter:
    def __init__(self) -> None:
        self.calls = 0

    def totals(self) -> PremiumTotals:
        self.calls += 1
        return PremiumTotals(calls=self.calls * 3, tokens=self.calls * 9000)


class MemoryRunLog:
    def __init__(self) -> None:
        self.runs: list[LetterRunRecord] = []

    def record(self, run: LetterRunRecord) -> None:
        self.runs.append(run)

    def last(self) -> LetterRunRecord | None:
        return self.runs[-1] if self.runs else None


def test_a_letter_run_records_calls_tokens_and_tokens_per_letter(tmp_path) -> None:
    log = MemoryRunLog()
    service, inbox, _, _ = build_document_service(tmp_path, meter=StepMeter(), run_log=log)

    service.write_title_based_letters(three_resolved_jobs(inbox, 3), limit=10)

    run = log.last()
    assert (run.calls, run.tokens, run.letters, run.tokens_per_letter) == (3, 9000, 3, 3000)


def test_the_letter_is_told_which_ad_terms_the_candidate_really_has(tmp_path: Path) -> None:
    writer = RecordingWriter()
    ad = "We use Docker and PostgreSQL, plus Kotlin. " * 30
    service, inbox, _, _ = build_document_service(
        tmp_path,
        profile_fields={"skills": ["Docker", "AWS (EC2, RDS)", "Python"]},
        writer=writer,
        ads=FakeFullAdSource(ad),
    )
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio", description=ad))

    service.draft_cover_letter(job.id)

    assert "AD TERMS THE CANDIDATE HAS: Docker\n" in writer.job_texts[0]
    assert "Kotlin" not in writer.job_texts[0].split("AD TERMS")[1].split("\n")[0]


def test_without_a_shared_term_the_letter_gets_no_terms_line(tmp_path: Path) -> None:
    writer = RecordingWriter()
    service, inbox, _, _ = build_document_service(
        tmp_path, profile_fields={"skills": ["Flutter"]}, writer=writer
    )
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio", description=FULL_AD))

    service.draft_cover_letter(job.id)

    assert "AD TERMS" not in writer.job_texts[0]
