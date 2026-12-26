from pydantic import BaseModel


class RoleFamily(BaseModel):
    """A kind of role and how much it counts toward the candidate's target work."""

    name: str
    weight: float
    keywords: list[str]


# First match wins, so the specific families come before the broad ones.
DEFAULT_ROLE_FAMILIES = [
    RoleFamily(
        name="software, AI, data and game development",
        weight=1.0,
        keywords=[
            "software",
            "developer",
            "programmer",
            "ai",
            "ml",
            "machine learning",
            "data engineer",
            "data scientist",
            "full stack",
            "fullstack",
            "frontend",
            "front end",
            "backend",
            "back end",
            "devops",
            "cloud engineer",
            "sre",
            "qa",
            "tester",
            "quality assurance",
            "game programmer",
            "game engineer",
            "unity",
            "unreal",
            "graduate program",
            "graduate programme",
            "graduate engineer",
        ],
    ),  # fmt: skip
    RoleFamily(
        name="customer support",
        weight=0.3,
        keywords=["customer", "client support", "client services"],
    ),
    RoleFamily(
        name="IT support and infrastructure",
        weight=0.6,
        keywords=[
            "it support",
            "ict",
            "service desk",
            "help desk",
            "helpdesk",
            "desktop",
            "euc",
            "end user",
            "sysadmin",
            "systems administrator",
            "system administrator",
            "network",
            "systems engineer",
            "system engineer",
            "infrastructure",
            "support engineer",
            "technical support",
            "support analyst",
            "support officer",
            "support technician",
            "application support",
        ],
    ),  # fmt: skip
]
UNLISTED_ROLE_WEIGHT = 0.6
