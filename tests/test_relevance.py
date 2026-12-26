from app.core.relevance import select_relevant, split_blocks, trim_to_budget

CV = """Built a React and Vite dashboard with FastAPI for a support assistant.

Edited 400 videos on a daily schedule for a YouTube channel.

Bachelor of Information Technology, completed with a software engineering major.

Wrote Rust tooling for a game engine."""


def test_a_short_text_is_not_trimmed() -> None:
    assert trim_to_budget("a short ad", 100) == "a short ad"


def test_a_long_text_keeps_its_start_and_ends_on_a_whole_word() -> None:
    trimmed = trim_to_budget("alpha beta gamma delta epsilon", 14)

    assert trimmed == "alpha beta ..."


def test_blocks_matching_the_job_are_kept_and_unrelated_ones_dropped() -> None:
    chosen = select_relevant(CV, "Frontend role using React and FastAPI", budget=2000)

    assert "React" in chosen
    assert "videos" not in chosen


def test_the_degree_is_kept_even_when_the_job_does_not_mention_it() -> None:
    chosen = select_relevant(CV, "Frontend role using React", budget=2000)

    assert "Bachelor" in chosen


def test_selected_blocks_stay_in_their_original_order() -> None:
    chosen = select_relevant(CV, "React FastAPI Rust game", budget=2000)

    assert chosen.index("React") < chosen.index("Bachelor") < chosen.index("Rust")


def test_the_budget_limits_how_much_is_kept() -> None:
    chosen = select_relevant(CV, "React FastAPI Rust game engine", budget=120)

    assert len(chosen) <= 120


def test_a_long_block_without_blank_lines_is_split_into_smaller_blocks() -> None:
    long_text = "\n".join(f"line {number} about React components" for number in range(60))

    assert all(len(block) <= 700 for block in split_blocks(long_text))
