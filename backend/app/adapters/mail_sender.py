import base64
from dataclasses import dataclass
from email.headerregistry import Address
from email.message import EmailMessage
from typing import Protocol


@dataclass(frozen=True)
class Attachment:
    file_name: str
    content: bytes
    media_type: str = "application/pdf"


@dataclass(frozen=True)
class OutgoingMail:
    to_address: str
    subject: str
    body: str
    attachments: tuple[Attachment, ...] = ()
    from_name: str = ""
    thread_id: str = ""
    reply_to_message_id: str = ""


@dataclass(frozen=True)
class SentMail:
    message_id: str
    thread_id: str = ""
    rfc_message_id: str = ""


@dataclass(frozen=True)
class SendResult:
    sent: SentMail
    token: str


class MailSender(Protocol):
    def can_send(self, token: str) -> bool: ...

    def send(self, token: str, mail: OutgoingMail) -> SendResult: ...


def build_mime(mail: OutgoingMail, sender_address: str = "") -> EmailMessage:
    message = EmailMessage()
    if mail.from_name and sender_address:
        message["From"] = Address(display_name=mail.from_name, addr_spec=sender_address)
    message["To"] = mail.to_address
    message["Subject"] = mail.subject
    if mail.reply_to_message_id:
        message["In-Reply-To"] = mail.reply_to_message_id
        message["References"] = mail.reply_to_message_id
    message.set_content(mail.body)
    for attachment in mail.attachments:
        maintype, _, subtype = attachment.media_type.partition("/")
        message.add_attachment(
            attachment.content, maintype=maintype, subtype=subtype, filename=attachment.file_name
        )
    return message


def encode_for_gmail(mail: OutgoingMail, sender_address: str = "") -> str:
    return base64.urlsafe_b64encode(build_mime(mail, sender_address).as_bytes()).decode("ascii")


def gmail_send_body(mail: OutgoingMail, sender_address: str = "") -> dict:
    body = {"raw": encode_for_gmail(mail, sender_address)}
    if mail.thread_id:
        body["threadId"] = mail.thread_id
    return body
