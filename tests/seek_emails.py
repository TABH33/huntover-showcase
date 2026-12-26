"""Fictional emails laid out like the plain-text part of SEEK and Indeed messages."""

from datetime import UTC, datetime

from app.adapters.mailbox import MailMessage

RECEIVED = datetime(2026, 12, 16, tzinfo=UTC)
SEEK_APPLICATIONS = "noreply@s.seek.com.au"
SEEK_ALERTS = "jobmail@s.seek.com.au"
INDEED_MATCH = "donotreply@match.indeed.com"

SUBMITTED = """Hi Sam, your application for {role} was
successfully submitted to {company}
%%str_to_replace_open_tracking%%

seek

Hi Sam,
Your application for {role} was successfully
submitted to {company}.

{role}
{company}

Applied on 1 6 D e c

[https://au.seek.com/job/90000001?tracking=TMC-AppConfirmed]
"""

NOT_PROGRESSING = """Hi Sam, it appears your application for {role} advertised by
{company} is unlikely to progress further
%%str_to_replace_open_tracking%%

seek

Hi Sam,
Thank you for your interest in the {role} job at {company}.
Unfortunately, the employer has indicated on SEEK that your application is
unlikely to progress further.

[https://au.seek.com/job/90000002?tracking=TMC-AppNotSuitable]
"""

EXPIRED = """Hi Sam, the {role} job you applied for at
{company} has expired and is no longer taking applications
%%str_to_replace_open_tracking%%

seek

Hi Sam,
The {role}  job you applied for at {company} has now expired on SEEK.

[https://au.seek.com/expiredjob/90000003?tracking=TMC-AppAdExpired]
"""

ALERT = """Acme Pty Ltd, Globex Ltd and other companies have new roles for you.
%%str_to_replace_open_tracking%%

seek

Hi Sam,
Based on your saved search for support in Sydney, we've found 3 new jobs.

Support Analyst
Acme Pty Ltd

Sydney NSW
$80,000 per year

[https://au.seek.com/job/90000011?savedSearchID=abc]

logo
[https://bx-branding-gateway.cloud.seek.com.au/x]

Service Desk Lead
Globex Ltd

Parramatta, Sydney NSW

[https://au.seek.com/job/90000012?savedSearchID=abc]
Field Technician
Initech

Sydney NSW

[https://au.seek.com/job/90000013?savedSearchID=abc]
"""

INDEED_SUGGESTION = """Olá, Sam,

Com base no seu currículo, acreditamos que você seja uma ótima opção para a vaga de Web Developer.

Web Developer
Hooli Digital
Sydney NSW

Ver vaga: <https://cts.indeed.com/v3/AAAA>
Candidatar-se agora: <https://cts.indeed.com/v3/BBBB>

Quer receber mais vagas como esta?
"""


def build_message(sender: str, subject: str, body: str) -> MailMessage:
    return MailMessage("m1", sender, subject, body[:80], RECEIVED, body=body)


SENT_NOTICE = "{name} from Acme Recruit has sent you a message."
EMPLOYER_RESPONDED = (
    SENT_NOTICE.format(name="Jordan Vale")
    + "\n\nseek\n\n"
    + SENT_NOTICE.format(name="Jordan Vale")
    + " You can respond to the message by replying to this email."
    + "\n\nHi Sam,\n\nJust wanted to check if you are able to work on site?\n\n"
    + "Kind Regards,\nJordan Vale\nAcme Recruit\n\n"
    + "You're receiving this because you applied for this role on SEEK.\n"
)
