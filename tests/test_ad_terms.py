from app.adapters.letter_writing import INSTRUCTIONS
from app.core.ad_terms import ad_terms_candidate_has, candidate_phrases

SKILLS = ["Python", "C#", "Amazon Web Services (IAM, VPC, EC2)", "UX/UI", "Docker Compose"]


def test_skills_are_split_into_the_phrases_an_ad_might_use() -> None:
    assert candidate_phrases(SKILLS) == [
        "Python",
        "C#",
        "Amazon Web Services",
        "IAM",
        "VPC",
        "EC2",
        "UX",
        "UI",
        "Docker Compose",
    ]


def test_only_terms_named_in_the_ad_are_returned_in_the_ads_wording() -> None:
    ad = "You know python, C# and ec2. Nothing about Go or Kotlin."

    assert ad_terms_candidate_has(ad, SKILLS) == ["Python", "C#", "EC2"]


def test_a_term_inside_a_longer_word_does_not_count() -> None:
    assert ad_terms_candidate_has("We use Pythonic idioms and IAMBIC verse.", SKILLS) == []


def test_the_letter_rules_ask_for_ad_keywords_the_candidate_really_has() -> None:
    assert "AD TERMS THE CANDIDATE HAS" in INSTRUCTIONS
    assert "never name a technology from the ad that CANDIDATE lacks" in INSTRUCTIONS
