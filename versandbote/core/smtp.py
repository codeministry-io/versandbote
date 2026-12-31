"""One mail over SMTP to one address, without Frappe and without its e-mail queue, which would keep the address in clear
text in the entry, its recipients and the Communication, and which hands an entry it lost sight of while sending over
again.

The connection is encrypted and the certificate of the server checked, because the address itself is the secret. The
conversation is led step by step, so that its ending says whether the mail went out: a refusal, at whatever point, and
a connection that ends before the text of the mail are Failed, and one that ends after the text began is Unknown. The
words of the server are never kept, since a refusal usually repeats the address; its reply code is."""

import smtplib
import ssl
from collections.abc import Callable, Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass
from email.headerregistry import Address
from email.message import EmailMessage
from email.policy import SMTP

from versandbote.core import filetypes
from versandbote.core.http import FAILED, SENT, UNKNOWN, NotHandedOver

SSL_PORT, SUBMISSION_PORT = 465, 587
# Seconds the server may take for each answer.
TIMEOUT = 60
CODES = (
	"mail_not_encrypted",
	"mail_no_connection",
	"mail_login_refused",
	"mail_refused",
	"mail_broke_off",
	"mail_no_answer",
	"mail_file_changed",
	"mail_muted",
	"mail_account_unsuitable",
)


@dataclass(frozen=True)
class Answer:
	"""How a mail ended: Sent, Failed or Unknown, the code of the reason and the reply code of the server."""

	status: str
	code: str | None
	reply: int | None = None


def connect(settings: Mapping, login: Callable[[smtplib.SMTP], object]) -> smtplib.SMTP:
	"""An encrypted connection to the server of an account, with its certificate checked and `login` done."""
	if not (settings.get("use_ssl") or settings.get("use_tls")):
		raise NotHandedOver("mail_not_encrypted")
	context = ssl.create_default_context()
	session = None
	try:
		if settings.get("use_ssl"):
			port = settings.get("port") or SSL_PORT
			session = smtplib.SMTP_SSL(settings["server"], port, timeout=TIMEOUT, context=context)
		else:
			port = settings.get("port") or SUBMISSION_PORT
			session = smtplib.SMTP(settings["server"], port, timeout=TIMEOUT)
			session.starttls(context=context)
		login(session)
	except Exception as error:
		if session is not None:
			session.close()
		refused = isinstance(error, smtplib.SMTPAuthenticationError)
		raise NotHandedOver("mail_login_refused" if refused else "mail_no_connection") from None
	return session


def deliver(session: smtplib.SMTP, sender: str, recipient: str, content: bytes) -> Answer:
	"""Hands one mail over in an open conversation and says how it ended; it never raises."""
	begun = False
	try:
		session.ehlo_or_helo_if_needed()
		for step, address in ((session.mail, sender), (session.rcpt, recipient)):
			reply = step(address)[0]
			if reply not in (250, 251):
				return Answer(FAILED, "mail_refused", reply)
		begun = True
		reply = session.data(content)[0]
	except smtplib.SMTPDataError as error:
		return Answer(FAILED, "mail_refused", error.smtp_code)
	except Exception:
		return Answer(UNKNOWN, "mail_no_answer") if begun else Answer(FAILED, "mail_broke_off")
	return Answer(SENT, None, reply) if reply == 250 else Answer(FAILED, "mail_refused", reply)


def close(session: smtplib.SMTP) -> None:
	"""Ends a conversation; what goes wrong now says nothing about the mail."""
	with suppress(Exception):
		session.quit()


def compose(
	*,
	sender: tuple[str, str],
	recipient: str,
	subject: str,
	text: str,
	html: str,
	files: Iterable[tuple[str, bytes]],
	message_id: str,
	date: str,
) -> bytes:
	"""The mail as it goes over the wire, in plain ASCII with the line ends of SMTP."""
	mail = EmailMessage(policy=SMTP.clone(cte_type="7bit"))
	mail["From"] = Address(display_name=sender[0], addr_spec=sender[1])
	mail["To"] = recipient
	mail["Subject"] = subject
	mail["Date"] = date
	mail["Message-ID"] = message_id
	mail.set_content(text)
	mail.add_alternative(html, subtype="html")
	for name, content in files:
		kind, subtype = filetypes.media_type(content).split("/")
		mail.add_attachment(content, maintype=kind, subtype=subtype, filename=name)
	return mail.as_bytes()
