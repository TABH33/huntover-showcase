from app.core.skill_lists import add_listed_skills, split_skill_lists


def test_a_parenthesised_list_becomes_separate_skills() -> None:
    assert split_skill_lists(["Ollama (Llama 3.1, Qwen)"]) == ["Ollama", "Llama 3.1", "Qwen"]


def test_a_single_parenthesised_acronym_stays_with_its_skill() -> None:
    assert split_skill_lists(["Retrieval-Augmented Generation (RAG)"]) == [
        "Retrieval-Augmented Generation (RAG)"
    ]


def test_slash_and_semicolon_lists_are_split() -> None:
    assert split_skill_lists(["Cloud (AWS; Azure / GCP)"]) == ["Cloud", "AWS", "Azure", "GCP"]


def test_duplicates_are_dropped_ignoring_case() -> None:
    assert split_skill_lists(["Python", "python", "Docker (Compose, Swarm)", "docker"]) == [
        "Python",
        "Docker",
        "Compose",
        "Swarm",
    ]


def test_items_of_a_bracketed_list_in_the_cv_are_added_when_only_the_head_was_kept() -> None:
    cv = "Skills: Python, Ollama (Llama 3.1, Qwen), pgvector"

    assert add_listed_skills(["Python", "Ollama"], cv) == ["Python", "Ollama", "Llama 3.1", "Qwen"]


def test_a_bracketed_list_after_an_unknown_head_is_ignored() -> None:
    cv = "Worked on tools (alpha, beta) for a client"

    assert add_listed_skills(["Python"], cv) == ["Python"]


def test_long_bracketed_phrases_are_not_taken_as_skills() -> None:
    cv = "Python (used daily across several projects, and also weekly code reviews)"

    assert add_listed_skills(["Python"], cv) == ["Python"]
