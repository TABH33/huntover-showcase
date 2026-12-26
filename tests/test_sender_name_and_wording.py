from datetime import timedelta

from app.adapters.application_email_writing import SPECULATIVE_INSTRUCTIONS, describe_problem
from app.adapters.mail_sender import OutgoingMail, build_mime
from app.core.names import display_name
from app.db.models import ProfileData
from app.modules.emailing import OutboundStatus
from app.modules.emailing.service import speculative_subject
from test_emailing import MONDAY_MORNING, Rig

FOUR_SENTENCES = "One here. Two here. Three here. Four here."


def test_the_from_header_carries_the_profile_name_and_the_account_address() -> None:
    mail = OutgoingMail("hr@example.com", "Hi", "Body", from_name="Ada Example")

    message = build_mime(mail, sender_address="ada@example.com")

    assert str(message["From"]) == "Ada Example <ada@example.com>"


def test_a_non_ascii_name_is_encoded_in_the_from_header() -> None:
    mail = OutgoingMail("hr@example.com", "Hi", "Body", from_name="Ada \u00d8verby")

    message = build_mime(mail, sender_address="ada@example.com")

    assert message["From"].addresses[0].display_name == "Ada \u00d8verby"
    assert b"=?utf-8?" in message.as_bytes().lower()


def test_without_a_name_or_an_address_gmail_fills_the_header() -> None:
    assert build_mime(OutgoingMail("hr@example.com", "Hi", "Body")).get("From") is None
    named = OutgoingMail("hr@example.com", "Hi", "Body", from_name="Ada Example")
    assert build_mime(named).get("From") is None


def test_the_display_name_is_first_and_last_name() -> None:
    assert display_name("Ada Augusta Lovelace") == "Ada Lovelace"
    assert display_name("Ada") == "Ada"


def test_the_speculative_subject_uses_the_same_display_name() -> None:
    profile = ProfileData(
        full_name="Ada Augusta Lovelace", email="a@example.com", target_roles=["Junior Developer"]
    )

    assert speculative_subject(profile).endswith("- Ada Lovelace")


def test_sent_application_mail_names_the_sender_from_the_profile() -> None:
    rig = Rig()
    outcome = rig.service.prepare(rig.job())
    rig.service.approve(outcome.outbound_id)
    rig.clock.moment = MONDAY_MORNING + timedelta(hours=2)

    sent = rig.service.dispatch_due()

    assert sent is not None and sent.status == OutboundStatus.SENT
    assert rig.mail.sent[0][1].from_name == "Ada Example"


def test_the_speculative_prompt_asks_for_the_no_open_roles_wording() -> None:
    assert "although there are no open roles listed right now" in SPECULATIVE_INSTRUCTIONS


def test_an_email_claiming_the_candidate_knows_nothing_is_open_is_rejected() -> None:
    body = f"Hello, even though I know nothing is open on your page. {FOUR_SENTENCES}"

    assert "no open roles" in describe_problem(body)


def test_the_polite_wording_passes() -> None:
    body = f"Hello, although there are no open roles listed right now. {FOUR_SENTENCES}"

    assert describe_problem(body) == ""
