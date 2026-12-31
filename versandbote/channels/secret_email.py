"""The built-in channel E-Mail to a Secret Address: it sends the mail of a rule to the one address a Dispatch Target
keeps encrypted, such as the inbox of a service that takes documents from whoever knows its address.

Frappe's e-mail queue cannot carry such an address: it stands in clear text in the entry of the queue, in the
recipients of the entry, in the Communication and in every error of the server. The channel therefore speaks to the
mail server of the chosen e-mail account itself (core/smtp.py) and leaves no entry and no Communication; the record is
the Dispatch, which names the target by its title. What Frappe's queue adds, the footer and the signature of the
account, its "always BCC" and the copy in the sent folder, is not added here, since each could carry the address
elsewhere. A site that sends no e-mails, because they are muted or its queue is suspended, sends none here either.

The mail has left the site once the server took it, so the channel hands over only once
(contract.hands_over_once)."""

from email.utils import formatdate

import frappe
from frappe import _
from frappe.core.utils import html_to_plain_text
from frappe.utils import cint, strip_html
from frappe.utils.password import get_decrypted_password

from versandbote import messages
from versandbote.channels.http import failed, file_content
from versandbote.core import fingerprint, smtp
from versandbote.core.http import NotHandedOver


def account_of(name: str | None):
	account = frappe.get_doc("Email Account", name)
	if not account.enable_outgoing:
		raise frappe.ValidationError(_(messages.SEND_PROBLEMS["sender_account_disabled"]))
	if account.service == "Frappe Mail":
		raise NotHandedOver("mail_account_unsuitable")
	return account


def login_with(settings: dict):
	"""The login of an account: by token where it uses OAuth, by password, or none for a server that asks for none."""

	def login(session) -> None:
		if settings.get("use_oauth"):
			from frappe.email.oauth import Oauth

			Oauth(session, settings["email_account"], settings["login"], settings["access_token"]).connect()
		elif settings.get("password"):
			session.login(settings["login"], settings["password"])

	return login


def files_of(message: dict) -> list[tuple[str, bytes]]:
	"""The attachments of a message, each still the file the dispatch recorded."""
	files = []
	for attachment in message["attachments"]:
		content = file_content(attachment["file"])
		if fingerprint.digest(content) != attachment["sha256"]:
			raise NotHandedOver("mail_file_changed")
		files.append((attachment["file_name"], content))
	return files


class SecretEmailChannel:
	name = "secret_email"
	label = messages.HIDDEN_EMAIL_LABEL
	uses_target = True
	uses_recipients = False
	hands_over_once = True

	def send(self, message: dict) -> dict:
		try:
			session, sender, recipient, content = self.prepared(message)
		except NotHandedOver as error:
			return failed(_(messages.MAIL_PROBLEMS[error.code]))
		except Exception as error:
			return failed(strip_html(str(error)) or type(error).__name__)
		try:
			answer = smtp.deliver(session, sender, recipient, content)
		finally:
			smtp.close(session)
		found = {"status": answer.status}
		if answer.code:
			found["error"] = _(messages.MAIL_PROBLEMS[answer.code]).format(answer.reply)
		if answer.reply:
			found["response"] = f"SMTP {answer.reply}"
		return found

	def prepared(self, message: dict) -> tuple:
		"""The open conversation, the two addresses and the mail, complete before anything of it leaves the site."""
		if frappe.are_emails_muted() or cint(frappe.db.get_default("suspend_email_queue")):
			raise NotHandedOver("mail_muted")
		account = account_of(message["sender_account"])
		recipient = get_decrypted_password("Dispatch Target", message["target"], "secret_address")
		content = smtp.compose(
			sender=(message.get("sender_name") or account.name, account.email_id),
			recipient=recipient,
			subject=message["subject"],
			text=html_to_plain_text(message["message"]),
			html=message["message"],
			files=files_of(message),
			message_id=f"<{message['key']}@{account.email_id.split('@')[1]}>",
			date=formatdate(localtime=True),
		)
		settings = account.sendmail_config()
		return smtp.connect(settings, login_with(settings)), account.email_id, recipient, content

	def status(self, reference_type: str, reference_name: str) -> dict | None:
		return None

	def contact(self, document) -> list[str]:
		return []


CHANNEL = SecretEmailChannel()
