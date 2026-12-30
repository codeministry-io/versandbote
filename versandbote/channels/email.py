"""The built-in e-mail channel: it records the e-mail as a Communication on the timeline of the document, as Frappe's
Notification does, hands it to Frappe's own e-mail queue with the chosen outgoing account and that Communication, so
that a reply is filed to the document, and follows the status of the entry of the queue and of each of its
recipients. Frappe sends the entry, retries it and applies the site's settings of footer, signature, tracking and
unsubscribing; the channel adds nothing of its own to the e-mail. A recipient the queue leaves out, because the address
unsubscribed from e-mails of the document or of the site, is reported as failed. The "always BCC" address of an
e-mail account receives the mail without being a recipient of the dispatch."""

from email.utils import formataddr

import frappe
from frappe import _

from versandbote import messages
from versandbote.core import status as dispatch_status
from versandbote.core.addresses import split

QUEUE = "Email Queue"


def communication(message: dict, sender: str | None) -> str:
	from frappe.core.doctype.communication.email import _make

	return _make(
		doctype=message["document_type"],
		name=message["document_name"],
		content=message["message"],
		subject=message["subject"],
		sender=sender,
		recipients=list(message["recipients"]),
		cc=list(message["cc"]),
		bcc=list(message["bcc"]),
		communication_medium="Email",
		send_email=False,
		communication_type="Automated Message",
	).get("name")


class EmailChannel:
	name = "email"
	label = messages.EMAIL_LABEL
	uses_target = False

	def send(self, message: dict) -> dict:
		sender = None
		if message.get("sender_account"):
			account = frappe.get_doc("Email Account", message["sender_account"])
			if not account.enable_outgoing:
				raise frappe.ValidationError(_(messages.SEND_PROBLEMS["sender_account_disabled"]))
			sender = formataddr((message.get("sender_name") or account.name, account.email_id))
		record = communication(message, sender)
		queued = frappe.sendmail(
			recipients=list(message["recipients"]),
			cc=list(message["cc"]),
			bcc=list(message["bcc"]),
			sender=sender,
			subject=message["subject"],
			message=message["message"],
			attachments=[{"fid": attachment["file"]} for attachment in message["attachments"]],
			reference_doctype=message["document_type"],
			reference_name=message["document_name"],
			communication=record,
			add_unsubscribe_link=0,
			expose_recipients="header",
			delayed=True,
		)
		if not queued:
			raise frappe.ValidationError(_(messages.SEND_PROBLEMS["nothing_queued"]))
		taken = {(row.recipient or "").lower() for row in queued.recipients}
		intended = [*message["recipients"], *message["cc"], *message["bcc"]]
		return {
			"recipients": {address.lower(): "Failed" for address in intended if address.lower() not in taken},
			"status": "Queued",
			"reference_type": QUEUE,
			"reference_name": queued.name,
			"sender_account": queued.email_account or None,
			"communication": record,
		}

	def status(self, reference_type: str, reference_name: str) -> dict | None:
		if reference_type != QUEUE:
			return None
		row = frappe.db.get_value(QUEUE, reference_name, ["status", "error"], as_dict=True)
		recipients = dict(
			frappe.get_all(
				"Email Queue Recipient",
				filters={"parent": reference_name, "parenttype": QUEUE},
				fields=["recipient", "status"],
				as_list=True,
			)
		)
		found = dispatch_status.from_email_queue(
			row.status if row else None, row.error if row else None, recipients
		)
		return None if found["status"] == dispatch_status.QUEUED else found

	def contact(self, document) -> list[str]:
		"""The contact e-mail of the document, as ERPNext fills it from its contact person, or else the e-mail of
		that contact person, both at the time of the sending. A Dunning reads its contact person first: ERPNext copies
		the contact e-mail of the invoice into it, but sets its contact person anew to the customer's primary contact on
		every save, and that person is the one its letter addresses."""
		order = (
			CONTACT_PERSON_FIRST if document.doctype in CONTACT_PERSON_FIRST_TYPES else CONTACT_EMAIL_FIRST
		)
		for source in order:
			found = source(document)
			if found:
				return found
		return []


def _contact_email(document) -> list[str]:
	if document.meta.has_field("contact_email") and document.get("contact_email"):
		return list(split(document.get("contact_email")))
	return []


def _contact_person(document) -> list[str]:
	if document.meta.has_field("contact_person") and document.get("contact_person"):
		email = frappe.db.get_value("Contact", document.get("contact_person"), "email_id")
		return [email] if email else []
	return []


CONTACT_EMAIL_FIRST = (_contact_email, _contact_person)
CONTACT_PERSON_FIRST = (_contact_person, _contact_email)
CONTACT_PERSON_FIRST_TYPES = frozenset({"Dunning"})

CHANNEL = EmailChannel()
