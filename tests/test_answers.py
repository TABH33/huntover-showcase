import pytest
from fastapi.testclient import TestClient

from app.adapters.answer_adapting import AiAnswerAdapter
from app.api.ai_dependencies import provide_ai_service
from app.core.answer_topics import AnswerTopic, classify_question, question_key
from app.core.errors import AnswerNotFoundError
from app.db.models import ProfileData
from app.main import app
from app.modules.answers import (
    AnswerBankService,
    AnswerChange,
    AnswerSource,
    AnswerTools,
    MeaningMatcher,
    NewAnswer,
    ProfileAnswerBook,
    ProfileField,
)
from app.modules.profile import ProfileService
from app.modules.screeners import ScreenerService
from fakes import (
    FakeAnswerAdapter,
    FakeEmbedder,
    FakeTaskAi,
    InMemoryAnswerRepository,
    InMemoryProfileRepository,
)

NOTICE_QUESTION = "What is your notice period?"


def build_service(
    adapter: FakeAnswerAdapter | None = None, matcher: MeaningMatcher | None = None
) -> AnswerBankService:
    profiles = ProfileService(InMemoryProfileRepository())
    profiles.save_profile(
        ProfileData(
            full_name="Ada Example",
            email="ada@example.com",
            has_full_work_rights=True,
            sponsorship_answer="No sponsorship needed",
        )
    )
    book = ProfileAnswerBook(profiles, ScreenerService(profiles))
    tools = AnswerTools(adapter or FakeAnswerAdapter(), matcher)
    return AnswerBankService(InMemoryAnswerRepository(), book, tools)


@pytest.mark.parametrize(
    ("question", "topic"),
    [
        ("What are your salary expectations?", AnswerTopic.SALARY),
        ("What is your notice period?", AnswerTopic.AVAILABILITY),
        ("Why do you want to work for us?", AnswerTopic.MOTIVATION),
        ("How many years of experience do you have with React?", AnswerTopic.EXPERIENCE),
        ("Describe a time you led a team", AnswerTopic.OTHER),
    ],
)
def test_questions_are_sorted_into_topics(question, topic) -> None:
    assert classify_question(question) == topic


def test_question_key_ignores_case_and_punctuation() -> None:
    assert question_key("What's your  Notice-Period?") == question_key("whats your notice period")


def test_work_rights_are_answered_from_the_profile_without_the_bank() -> None:
    suggestion = build_service().suggest("Do you have the right to work in Australia?")

    assert (suggestion.answer, suggestion.source, suggestion.needs_review) == (
        "Yes",
        AnswerSource.PROFILE,
        False,
    )


def test_the_book_lists_profile_answers_before_anything_is_saved() -> None:
    book = build_service().read_book()

    assert [item.answer for item in book.from_profile] == ["Yes", "No", "No sponsorship needed"]
    assert book.saved == []


def test_a_saved_answer_is_reused_for_the_same_question() -> None:
    service = build_service()
    service.save(NewAnswer(question=NOTICE_QUESTION, answer="Two weeks"))

    suggestion = service.suggest("what is your notice period")

    assert (suggestion.answer, suggestion.source, suggestion.needs_review) == (
        "Two weeks",
        AnswerSource.BANK,
        False,
    )


def test_saving_the_same_question_again_replaces_the_answer() -> None:
    service = build_service()
    service.save(NewAnswer(question=NOTICE_QUESTION, answer="Two weeks"))
    service.save(NewAnswer(question=NOTICE_QUESTION, answer="Immediately"))

    assert [item.answer for item in service.read_book().saved] == ["Immediately"]


def test_a_new_question_on_a_known_topic_is_adapted_and_left_for_review() -> None:
    adapter = FakeAnswerAdapter("I can start in two weeks.")
    service = build_service(adapter)
    service.save(NewAnswer(question=NOTICE_QUESTION, answer="Two weeks"))

    suggestion = service.suggest("When could you commence employment?")

    assert (suggestion.source, suggestion.needs_review) == (AnswerSource.ADAPTED, True)
    assert adapter.received[0][1][0].answer == "Two weeks"


def test_a_question_with_no_saved_topic_answer_is_left_empty_without_calling_the_model() -> None:
    adapter = FakeAnswerAdapter("invented")

    suggestion = build_service(adapter).suggest("What are your salary expectations?")

    assert (suggestion.answer, suggestion.source) == ("", AnswerSource.NONE)
    assert adapter.received == []


def test_matching_a_question_never_calls_the_model() -> None:
    adapter = FakeAnswerAdapter("invented")
    service = build_service(adapter)
    service.save(NewAnswer(question=NOTICE_QUESTION, answer="Two weeks"))

    saved = service.match(NOTICE_QUESTION)
    unknown = service.match("When could you commence employment?")

    assert (saved.answer, saved.source) == ("Two weeks", AnswerSource.BANK)
    assert (unknown.answer, unknown.source) == ("", AnswerSource.NONE)
    assert adapter.received == []


SAVED_WHY_AI = "Why AI? / Why are you interested in AI?"


def matching_service(embedder: FakeEmbedder) -> tuple[AnswerBankService, FakeAnswerAdapter]:
    adapter = FakeAnswerAdapter("invented")
    service = build_service(adapter, MeaningMatcher(embedder, threshold=0.8))
    service.save(NewAnswer(question=SAVED_WHY_AI, answer="Because it compounds."))
    return service, adapter


def test_a_question_worded_differently_finds_the_saved_answer_by_meaning() -> None:
    embedder = FakeEmbedder({"Why AI?": [1.0, 0.1, 0.0], SAVED_WHY_AI: [1.0, 0.0, 0.0]})
    service, adapter = matching_service(embedder)

    found = service.match("Why AI?")

    assert (found.answer, found.source) == ("Because it compounds.", AnswerSource.BANK)
    assert adapter.received == []


def test_a_question_about_something_else_does_not_match_a_saved_answer() -> None:
    embedder = FakeEmbedder({"Describe a hard bug": [0.0, 1.0, 0.0], SAVED_WHY_AI: [1.0, 0.0, 0.0]})
    service, _ = matching_service(embedder)

    found = service.match("Describe a hard bug")

    assert (found.answer, found.source) == ("", AnswerSource.NONE)


def test_matching_by_meaning_falls_back_quietly_when_the_embedding_model_is_missing() -> None:
    service, _ = matching_service(FakeEmbedder(available=False))

    found = service.match("Why AI?")

    assert found.source == AnswerSource.NONE


def test_vectors_are_remembered_so_repeat_questions_do_not_call_the_model_again() -> None:
    embedder = FakeEmbedder({"Why AI?": [1.0, 0.0, 0.0], SAVED_WHY_AI: [1.0, 0.0, 0.0]})
    service, _ = matching_service(embedder)

    service.match("Why AI?")
    service.match("Why AI?")

    assert embedder.calls == 1


def test_an_adaptation_the_model_cannot_support_is_dropped() -> None:
    service = build_service(FakeAnswerAdapter(""))
    service.save(NewAnswer(question=NOTICE_QUESTION, answer="Two weeks"))

    suggestion = service.suggest("When could you commence employment?")

    assert (suggestion.source, suggestion.needs_review) == (AnswerSource.NONE, True)


def test_an_unknown_answer_cannot_be_removed() -> None:
    with pytest.raises(AnswerNotFoundError):
        build_service().remove(99)


@pytest.mark.parametrize(
    ("reply", "usable"),
    [
        ("I can start in two weeks.", True),
        ("I can start in 6 weeks.", False),
        ("NO_ANSWER", False),
        ("", False),
        ("word " * 130, False),
    ],
)
def test_the_adapter_rejects_replies_that_add_figures_or_overrun(reply, usable) -> None:
    ai = FakeTaskAi(reply)
    example = type("Saved", (), {"question": NOTICE_QUESTION, "answer": "Two weeks"})()

    adapted = AiAnswerAdapter(ai).adapt("When can you start?", [example])

    assert bool(adapted) is usable


def test_the_answer_bank_api_saves_suggests_and_removes(client: TestClient) -> None:
    client.put("/profile", json={"full_name": "Ada Example", "email": "ada@example.com"})
    app.dependency_overrides[provide_ai_service] = lambda: FakeTaskAi("I can start in two weeks.")

    saved = client.post("/answers", json={"question": NOTICE_QUESTION, "answer": "Two weeks"})
    suggested = client.post("/answers/suggest", json={"question": "When could you start?"})
    removed = client.delete(f"/answers/{saved.json()['id']}")

    assert saved.status_code == 201
    assert suggested.json()["source"] == "adapted"
    assert removed.status_code == 204
    assert client.get("/answers").json()["saved"] == []
    assert client.delete("/answers/99").status_code == 404


def test_common_screener_questions_start_as_unanswered_cards() -> None:
    book = build_service().read_book()

    assert "What are your salary expectations?" in book.unanswered
    assert len(book.unanswered) == 11


def test_saving_a_starter_question_removes_it_from_the_unanswered_cards() -> None:
    service = build_service()

    service.save(NewAnswer(question="What are your salary expectations?", answer="Negotiable"))

    assert "What are your salary expectations?" not in service.read_book().unanswered


def test_an_edited_answer_replaces_the_saved_text() -> None:
    service = build_service()
    saved = service.save(NewAnswer(question=NOTICE_QUESTION, answer="Two weeks"))

    edited = service.edit(saved.id, AnswerChange(answer="Immediately"))

    assert edited.answer == "Immediately"


def test_editing_a_missing_answer_fails() -> None:
    with pytest.raises(AnswerNotFoundError):
        build_service().edit(99, AnswerChange(answer="x"))


def test_reusing_a_saved_answer_records_when_it_was_used() -> None:
    service = build_service()
    saved = service.save(NewAnswer(question=NOTICE_QUESTION, answer="Two weeks"))
    assert saved.last_used_at is None

    service.suggest(NOTICE_QUESTION)

    assert service.read_book().saved[0].last_used_at is not None


def test_a_profile_answer_edit_is_written_back_to_the_profile() -> None:
    service = build_service()

    service.change_profile_answer(ProfileField.CITIZENSHIP, AnswerChange(answer="Yes"))
    service.change_profile_answer(ProfileField.SPONSORSHIP, AnswerChange(answer="Not needed"))

    answers = {item.field: item.answer for item in service.read_book().from_profile}
    assert answers == {
        "has_full_work_rights": "Yes",
        "is_citizen_or_resident": "Yes",
        "sponsorship_answer": "Not needed",
    }
