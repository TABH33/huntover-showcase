import json

import pytest

from app.adapters.claude_subscription_provider import (
    AgentAnswer,
    AgentRunner,
    ClaudeSubscriptionProvider,
)
from app.adapters.letter_writing import (
    AiLetterWriter,
    BatchedJob,
    DraftedLetter,
    split_batch_reply,
)
from app.adapters.llm_provider import LLMRequest
from app.adapters.response_archive import FileResponseArchive
from app.core.errors import AiReplyError
from fakes import FakeTaskAi

SENTENCE = "I built a tested support assistant that answers questions from company documents. "


def letter_of(words: int) -> str:
    paragraphs = [SENTENCE * (words // 36)] * 3
    return "\n\n".join(paragraphs)


def batch_reply(**letters: str) -> str:
    return "\n\n".join(f"=== JOB {key} ===\n{text}" for key, text in letters.items())


def test_a_reply_is_split_into_one_letter_per_job_marker() -> None:
    parts = split_batch_reply(batch_reply(**{"15": "First text.", "92": "Second text."}))

    assert parts == {"15": "First text.", "92": "Second text."}


def test_every_acceptable_letter_in_the_reply_is_kept() -> None:
    writer = AiLetterWriter(FakeTaskAi(batch_reply(**{"15": letter_of(300), "92": letter_of(300)})))

    drafts = writer.write_letters("facts", [BatchedJob("15", "ad"), BatchedJob("92", "ad")])

    assert sorted(drafts) == ["15", "92"]


def test_a_letter_that_is_too_short_is_left_out_with_the_reason_logged(caplog) -> None:
    writer = AiLetterWriter(FakeTaskAi(batch_reply(**{"15": letter_of(300), "92": letter_of(150)})))

    drafts = writer.write_letters("facts", [BatchedJob("15", "ad"), BatchedJob("92", "ad")])

    assert list(drafts) == ["15"]
    assert "needs 250-350" in caplog.text


def test_a_job_the_reply_skipped_is_logged_as_missing(caplog) -> None:
    writer = AiLetterWriter(FakeTaskAi(batch_reply(**{"15": letter_of(300)})))

    writer.write_letters("facts", [BatchedJob("15", "ad"), BatchedJob("92", "ad")])

    assert "no letter for ['92']" in caplog.text


def test_the_batch_is_one_premium_call_with_no_retry() -> None:
    ai = FakeTaskAi("nothing useful")

    AiLetterWriter(ai).write_letters("facts", [BatchedJob("15", "ad")])

    assert len(ai.requests) == 1


def test_a_project_that_mentions_the_user_interface_is_not_reasoning() -> None:
    text = "It stayed coherent from the database to the user interface, which taught me a lot."

    assert not DraftedLetter([text], "m").leaks_reasoning


def test_a_letter_that_talks_about_the_user_as_a_subject_is_reasoning() -> None:
    assert DraftedLetter(["The user wants a letter."], "m").leaks_reasoning


def test_the_raw_reply_and_its_stop_reason_are_kept_for_replay(tmp_path) -> None:
    answer = AgentAnswer("=== JOB 1 ===\ntext", 2500, 4000, stop_reason="end_turn")
    runner = AgentRunner("model", ask=lambda model, instructions, prompt: answer)
    provider = ClaudeSubscriptionProvider(runner, FileResponseArchive(tmp_path))

    provider.complete(LLMRequest("write letters", "prompt"))

    saved = json.loads(next(tmp_path.glob("*.json")).read_text(encoding="utf-8"))
    assert (saved["text"], saved["stop_reason"], saved["output_tokens"]) == (
        "=== JOB 1 ===\ntext",
        "end_turn",
        4000,
    )


def test_a_reply_cut_off_at_the_output_limit_is_an_error(tmp_path) -> None:
    answer = AgentAnswer("=== JOB 1 ===\nhalf a le", 2500, 16000, stop_reason="max_tokens")
    runner = AgentRunner("model", ask=lambda model, instructions, prompt: answer)
    provider = ClaudeSubscriptionProvider(runner, FileResponseArchive(tmp_path))

    with pytest.raises(AiReplyError):
        provider.complete(LLMRequest("write letters", "prompt"))
