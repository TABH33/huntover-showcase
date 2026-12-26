from app.core.config import load_settings

TRAINING_PROGRAM_REASON = "training program"


def is_training_program(title: str = "", company: str = "", sender: str = "") -> bool:
    """Training-program funnels look like jobs but are not; they are never discovered,
    scored or auto-applied to."""
    settings = load_settings()
    domain = sender.rpartition("@")[2].lower()
    from_program_domain = any(
        domain == program or domain.endswith("." + program)
        for program in settings.training_program_sender_domains
    )
    titled_as_program = any(
        phrase.lower() in title.lower() for phrase in settings.training_program_title_phrases
    )
    return from_program_domain or titled_as_program or is_program_company(company)


def is_program_company(company: str) -> bool:
    squashed = "".join(character for character in company.lower() if character.isalnum())
    names = (domain.split(".")[0] for domain in load_settings().training_program_sender_domains)
    return bool(squashed) and any(squashed.startswith(name) for name in names)
