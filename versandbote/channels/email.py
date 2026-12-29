"""The built-in e-mail channel: it hands a message to Frappe's own e-mail queue with the chosen outgoing account, and
follows the status of the entry of the queue. Frappe sends the entry, retries it and applies the site's settings of
footer, tracking and unsubscribing; the channel adds nothing of its own to the e-mail."""

import frappe
from frappe import _

from versandbote import messages
from versandbote.core import status as dispatch_status
from versandbote.core.addresses import split

QUEUE = "Email Queue"


class EmailChannel:
	name = "email"
	label = messages.EMAIL_LABEL
	uses_target = False

	def send(self, message: dict) -> dict:
		arguments = {
			"recipients": list(message["recipients"]),
			"bcc": list(message["bcc"]),
			"subject": message["subject"],
			"message": message["message"],
			"attachments": [{"fid": attachment["file"]} for attachment in message["attachments"]],
			"reference_doctype": message["document_type"],
			"reference_name": message["document_name"],
			"add_unsubscribe_link": 0,
			"expose_recipients": "header",
			"delayed": True,
		}
		if message.get("sender_account"):
			account = frappe.get_doc("Email Account", message["sender_account"])
			if not account.enable_outgoing:
				raise frappe.ValidationError(_(messages.SEND_PROBLEMS["sender_account_disabled"]))
			arguments["sender"] = account.default_sender
		queued = frappe.sendmail(**arguments)
		if not queued:
			raise frappe.ValidationError(_(messages.SEND_PROBLEMS["nothing_queued"]))
		return {
			"status": "Queued",
			"reference_type": QUEUE,
			"reference_name": queued.name,
			"sender_account": queued.email_account or None,
		}

	def status(self, reference_type: str, reference_name: str) -> dict | None:
		if reference_type != QUEUE:
			return None
		row = frappe.db.get_value(QUEUE, reference_name, ["status", "error"], as_dict=True)
		found = dispatch_status.from_email_queue(row.status if row else None, row.error if row else None)
		return None if found["status"] == dispatch_status.QUEUED else found

	def contact(self, document) -> list[str]:
		"""The contact e-mail of the document, as ERPNext fills it from its contact person, or else the e-mail of
		that contact person."""
		if document.meta.has_field("contact_email") and document.get("contact_email"):
			return list(split(document.get("contact_email")))
		if document.meta.has_field("contact_person") and document.get("contact_person"):
			email = frappe.db.get_value("Contact", document.get("contact_person"), "email_id")
			return [email] if email else []
		return []


CHANNEL = EmailChannel()
