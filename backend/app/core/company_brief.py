from dataclasses import dataclass


@dataclass(frozen=True)
class CompanyBrief:
    notes: str = ""
    contact_name: str = ""
