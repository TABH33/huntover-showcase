import pytest

from app.adapters.application_email_writing import tidy_body
from app.adapters.letter_writing import tidy_paragraphs
from app.core.spelling import to_australian, us_spellings


@pytest.mark.parametrize(
    ("american", "australian"),
    [
        ("the data center", "the data centre"),
        ("Organization and optimization", "Organisation and optimisation"),
        ("We analyze and specialized", "We analyse and specialised"),
        ("a favorite color", "a favourite colour"),
        ("a valid license", "a valid licence"),
        ("CENTERS", "CENTRES"),
        ("fulfill the enrollment", "fulfil the enrolment"),
    ],
)
def test_american_spellings_become_australian(american: str, australian: str) -> None:
    assert to_australian(american) == australian


@pytest.mark.parametrize(
    "text",
    [
        "The size of the prize",
        "resize and downsize it",
        "to seize the day",
        "I program and license it",
    ],
)
def test_words_that_only_look_american_are_left_alone(text: str) -> None:
    assert to_australian(text) == text


def test_a_name_with_center_in_it_is_not_changed() -> None:
    text = "I volunteered at Westfield Medical Center last year."

    assert to_australian(text) == text


def test_a_word_at_a_sentence_start_is_still_converted() -> None:
    assert (
        to_australian("Center staff helped. Their center leads.")
        == "Centre staff helped. Their centre leads."
    )


def test_the_check_lists_the_words_it_would_change() -> None:
    assert us_spellings("Optimize the center, not the size.") == ["Optimize", "center"]


def test_letters_and_emails_are_converted_after_the_model_replies() -> None:
    assert tidy_paragraphs("I organized the data center.") == ["I organised the data centre."]
    assert tidy_body("<email>We analyze the data center.</email>") == "We analyse the data centre."
