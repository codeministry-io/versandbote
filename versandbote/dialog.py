"""The e-mail dialog of the desk sends the stored file of a document instead of a new print, where a rule says so.

Frappe offers no stable way to preselect an attachment in its e-mail dialog: the dialog keeps its selection in
internal state that a minor release may change. The app therefore changes what the dialog sends, not what it shows:
the hook override_whitelisted_methods wraps the dialog's server method, which keeps its documented arguments. The wrap

- runs Frappe's own check of the right to e-mail the document before anything else,
- replaces a requested print by the stored file of an enabled rule of the document's type that has "Send the Stored
  File from the E-Mail Dialog" and holds for the document, when the document is submitted or of a type that cannot be
  submitted, and refuses while that file is not attached or when it is not the one the first dispatch of the document
  sent, so that a fresh print without the embedded e-invoice never goes out in its place; the print of a draft goes
  out as Frappe makes it,
- hands everything on to the method an app installed before Versandbote put in place of Frappe's, or else to
  Frappe's own, and accepts the same HTTP methods,
- and records a Dispatch for every sending such a rule governs, which a person can send again as it was written,
  to the same recipients.

It covers the e-mail dialog of the desk and every other caller of the method over HTTP. Frappe's Notification, Auto
Repeat and Python code that calls Frappe's functions directly do not pass through it."""

import json

import frappe
from frappe import _
from frappe.core.doctype.communication import email

from versandbote import messages
from versandbote.channels import registry
from versandbote.core import fingerprint, rules
from versandbote.core import status as dispatch_status
from versandbote.core.addresses import split
from versandbote.dispatching import (
	RULE,
	NotReady,
	file_content,
	new_record,
	recipients_of,
	rule_holds,
	stored_file_allowed,
	stored_files,
	write,
)

ORIGINAL = "frappe.core.doctype.communication.email.make"
OWN = "versandbote.dialog.make"
DIALOG_ORIGIN = "E-Mail Dialog"


def previous_method():
	"""The method this wrap hands on to: the override of an app listed before Versandbote, or Frappe's own."""
	overrides = list(frappe.get_hooks("override_whitelisted_methods", {}).get(ORIGINAL, []))
	before = overrides[: overrides.index(OWN)] if OWN in overrides else overrides
	return frappe.get_attr(before[-1]) if before else email.make


def carries_stored_file(found, arguments) -> bool:
	"""Whether a sending attaches the file stored in the rule's field of the document."""
	rule, document = found
	url = document.get(rule.attachment_field)
	if not url:
		return False
	stored = set(frappe.get_all("File", filters={"file_url": url}, pluck="name"))
	return bool(stored & set(_names(arguments.get("attachments"))))


def is_draft(document) -> bool:
	return bool(document.meta.is_submittable and document.docstatus == 0)


def dialog_rule(doctype: str | None, name: str | None, drafts: bool = False):
	"""The rule whose stored file the dialog sends for a document, with the document, or None; with drafts, also
	the rule that covers a draft, which is not sent."""
	if not (doctype and name) or not frappe.db.exists(doctype, name):
		return None
	document = frappe.get_doc(doctype, name)
	if document.docstatus == 2 or (is_draft(document) and not drafts):
		return None
	found = frappe.get_all(
		RULE,
		filters={
			"document_type": doctype,
			"disabled": 0,
			"use_in_email_dialog": 1,
			"attachment_source": rules.STORED_FILE,
		},
		fields=["name", "company", "title"],
	)
	# The rule naming the document's company before a rule for every company, then by title, then by name.
	for row in sorted(found, key=lambda row: (not row.company, row.title or "", row.name)):
		rule = frappe.get_doc(RULE, row.name)
		if rule_holds(rule, document):
			return rule, document
	return None


def _names(attachments) -> list:
	if isinstance(attachments, str):
		attachments = json.loads(attachments) if attachments.strip() else []
	return list(attachments or [])


def record(rule, document, communication: str, email_template: str | None = None, files: tuple = ()) -> None:
	"""The Dispatch of a sending from the dialog that a rule governs, from the Communication and its queue entry."""
	queue = frappe.db.get_value("Email Queue", {"communication": communication}, "name")
	if not queue:
		return
	sent = frappe.get_doc("Communication", communication)
	queued = frappe.get_doc("Email Queue", queue)
	dispatch = new_record(
		document,
		rules.EMAIL,
		origin=DIALOG_ORIGIN,
		rule=rule.name,
		from_record=1,
		email_template=email_template or None,
		status=dispatch_status.QUEUED,
		subject=sent.subject,
		message=sent.content,
		communication=communication,
		sender_account=queued.email_account or None,
		queued_on=frappe.utils.now_datetime(),
	)
	for kind, value in (("To", sent.recipients), ("CC", sent.cc), ("BCC", sent.bcc)):
		for address in split(value):
			dispatch.append(
				"recipients", {"kind": kind, "address": address, "status": dispatch_status.QUEUED}
			)
	digests = []
	for entry in queued.attachments_list:
		if not entry.get("fid"):
			continue
		file = frappe.get_doc("File", entry["fid"])
		content = file_content(file)
		digests.append(fingerprint.digest(content))
		dispatch.append(
			"attachments",
			{"file": file.name, "file_name": file.file_name, "sha256": digests[-1], "size": len(content)},
		)
	stored = frappe.get_doc("File", files[0]) if files else None
	if stored:
		dispatch.stored_field, dispatch.stored_file = rule.attachment_field, stored.name
		dispatch.stored_sha256 = fingerprint.digest(file_content(stored))
	dispatch.content_hash = fingerprint.content_hash(dispatch.subject or "", dispatch.message or "", digests)
	dispatch.append(
		"attempts",
		{
			"attempted_on": dispatch.queued_on,
			"status": dispatch_status.QUEUED,
			"reference_type": "Email Queue",
			"reference_name": queue,
			"content_hash": dispatch.content_hash,
		},
	)
	write(dispatch)


# The same HTTP methods as Frappe's own method, which is whitelisted without a restriction.
@frappe.whitelist()
def make(**arguments):
	"""Frappe's frappe.core.doctype.communication.email.make, with the stored file in place of a print."""
	doctype, name = arguments.get("doctype"), arguments.get("name")
	if doctype and name:
		frappe.has_permission(doctype, doc=name, ptype="email", throw=True)
	wants_print = arguments.get("print_format") or arguments.get("print_html")
	covering = dialog_rule(doctype, name, drafts=True) if doctype and name else None
	if covering and is_draft(covering[1]) and (wants_print or carries_stored_file(covering, arguments)):
		frappe.throw(_(messages.DIALOG_DRAFT))
	found = covering if wants_print else None
	stored_names: tuple = ()
	if found:
		rule, document = found
		try:
			files = stored_files(rule, document)
		except NotReady:
			frappe.throw(_(messages.SEND_PROBLEMS["stored_file_missing"]))
		digest = fingerprint.digest(file_content(files[0]))
		if not stored_file_allowed(document, rule.attachment_field, digest):
			frappe.throw(_(messages.SEND_PROBLEMS["stored_file_changed"]))
		names = _names(arguments.get("attachments"))
		names += [file.name for file in files if file.name not in names]
		stored_names = tuple(file.name for file in files)
		arguments.update({"attachments": names, "print_format": None, "print_html": None})
	result = previous_method()(**arguments)
	if found and frappe.utils.cint(arguments.get("send_email")) and result and result.get("name"):
		record(found[0], found[1], result["name"], arguments.get("email_template"), stored_names)
	return result


def dialog_state(doctype: str, name: str) -> dict:
	"""What the desk needs before it opens the e-mail dialog of a document: whether a rule with Send the Stored File
	from the E-Mail Dialog covers it, and then either why the dialog does not open, with a message, or the stored
	file to attach and the recipients to prefill: the rule's, else the contact of the document."""
	found = dialog_rule(doctype, name, drafts=True)
	if not found:
		return {"governed": False}
	rule, document = found
	if is_draft(document):
		return {"governed": True, "state": "draft", "message": _(messages.DIALOG_DRAFT)}
	try:
		(file,) = stored_files(rule, document)
	except NotReady:
		label = _(document.meta.get_label(rule.attachment_field))
		return {
			"governed": True,
			"state": "stored_file_missing",
			"message": _(messages.DIALOG_STORED_FILE_MISSING).format(label),
		}
	if not stored_file_allowed(document, rule.attachment_field, fingerprint.digest(file_content(file))):
		return {
			"governed": True,
			"state": "stored_file_changed",
			"message": _(messages.SEND_PROBLEMS["stored_file_changed"]),
		}
	if rule.channel not in registry.channels():
		return {
			"governed": True,
			"state": "channel_unknown",
			"message": _(messages.SEND_PROBLEMS["channel_unknown"]),
		}
	channel = registry.channel(rule.channel)
	recipients = list(recipients_of(rule, document, channel)) or list(split(document.get("contact_email")))
	return {
		"governed": True,
		"state": "ready",
		"file": file.name,
		"file_name": file.file_name,
		"recipients": recipients,
	}
