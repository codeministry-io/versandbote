"""The methods the desk calls: the choices of the form of a rule, sending a dispatch again, the rules of a document
with the button Send by Rule, loading a preset, and the document types the desk asks about. Sending again is for a
Versandbote Manager or a System Manager who may e-mail the document; another app calls versandbote.api instead."""

import frappe
from frappe import _

from versandbote import api, dialog, dispatching, messages, presets
from versandbote.channels import contract, registry
from versandbote.core import fingerprint, rules
from versandbote.core import status as dispatch_status

MANAGERS = ("Versandbote Manager", "System Manager")


def check_manager() -> None:
	if not set(MANAGERS) & set(frappe.get_roles()):
		raise frappe.PermissionError(_(messages.MANAGERS_ONLY))


def _choices(meta, fieldtypes: frozenset[str]) -> list[dict]:
	labels = {field.fieldname: field.label for field in meta.fields}
	fields = [(field.fieldname, field.fieldtype) for field in meta.fields]
	return [
		{"value": name, "label": f"{_(labels.get(name) or name)} ({name})"}
		for name in rules.fields_of(fields, fieldtypes)
	]


@frappe.whitelist()
def rule_choices(document_type: str) -> dict:
	"""The channels of the site, and the fields of a document type that may hold a recipient or a stored file."""
	frappe.has_permission("Dispatch Rule", "write", throw=True)
	channels = [
		{
			"value": name,
			"label": _(channel.label),
			"uses_target": channel.uses_target,
			"uses_recipients": contract.uses_recipients(channel),
		}
		for name, channel in sorted(registry.channels().items())
	]
	if not (document_type and frappe.db.exists("DocType", document_type)):
		return {"channels": channels, "recipient_fields": [], "attachment_fields": [], "date_fields": []}
	meta = frappe.get_meta(document_type)
	return {
		"channels": channels,
		"recipient_fields": _choices(meta, rules.ADDRESS_FIELDTYPES),
		"attachment_fields": _choices(meta, rules.FILE_FIELDTYPES),
		"date_fields": [
			*_choices(meta, rules.DATE_FIELDTYPES),
			{"value": rules.CREATION, "label": _(messages.CREATION_LABEL)},
		],
	}


@frappe.whitelist(methods=["POST"])
def retry(dispatch: str) -> str:
	check_manager()
	frappe.has_permission("Dispatch", "read", dispatch, throw=True)
	if frappe.db.get_value("Dispatch", dispatch, "status") != dispatch_status.FAILED:
		frappe.throw(_(messages.RETRY_ONLY_FAILED))
	return api.retry(dispatch).status


@frappe.whitelist(methods=["POST"])
def send_again(dispatch: str, reason: str) -> dict:
	check_manager()
	frappe.has_permission("Dispatch", "read", dispatch, throw=True)
	again = api.send_again(dispatch, reason)
	return {"name": again.name, "status": again.status}


@frappe.whitelist(methods=["POST"])
def accept_stored_file(dispatch: str, reason: str) -> str:
	check_manager()
	frappe.has_permission("Dispatch", "read", dispatch, throw=True)
	dispatching.accept_stored_file(frappe.get_doc("Dispatch", dispatch), reason)
	return api.retry(dispatch).status


@frappe.whitelist(methods=["POST"])
def mark_as_sent(rule: str, name: str, reason: str) -> list[str]:
	"""Records that a document of the rule's type was sent by other means, so that the rule does not send it."""
	check_manager()
	doctype = frappe.get_doc("Dispatch Rule", rule).document_type
	return api.mark_as_sent(rule, doctype, name, reason)


@frappe.whitelist()
def dialog_state(doctype: str, name: str) -> dict:
	"""Asked by the desk before it opens the e-mail dialog of a document (dialog.dialog_state)."""
	frappe.has_permission(doctype, "email", name, throw=True)
	return dialog.dialog_state(doctype, name)


BROKEN_CHANNEL_LOGGED = "versandbote:broken_channel_logged"


def boot(bootinfo) -> None:
	"""The document types that have an enabled rule, so that the desk asks for the rules of a form only there, and the
	translated label of each channel, which the desk shows in place of its name."""
	bootinfo.versandbote_doctypes = sorted(
		set(frappe.get_all("Dispatch Rule", filters={"disabled": 0}, pluck="document_type"))
	)
	bootinfo.versandbote_dialog_doctypes = sorted(
		set(
			frappe.get_all(
				"Dispatch Rule", filters={"disabled": 0, "use_in_email_dialog": 1}, pluck="document_type"
			)
		)
	)
	try:
		labels = {name: _(channel.label) for name, channel in registry.channels().items()}
	except Exception:
		# A channel of any app that breaks the contract must not stop the desk of every user from loading; it is
		# logged once an hour, not on every boot of every user.
		if not frappe.cache.get_value(BROKEN_CHANNEL_LOGGED):
			frappe.log_error(title="Versandbote")
			frappe.cache.set_value(BROKEN_CHANNEL_LOGGED, 1, expires_in_sec=3600)
		labels = {}
	bootinfo.versandbote_channel_labels = labels


@frappe.whitelist()
def rules_for(doctype: str, name: str) -> list[dict]:
	"""The enabled rules of a submitted or unsubmittable document that hold for it, each with the dispatch it made;
	none for a cancelled document or a draft."""
	document = frappe.get_doc(doctype, name)
	document.check_permission("read")
	if dispatching.end_reason(document, None):
		return []
	may_send_again = False
	if set(MANAGERS) & set(frappe.get_roles()) and frappe.has_permission(doctype, "email", name):
		may_send_again = True
	found = []
	for rule_name in frappe.get_all(
		"Dispatch Rule", filters={"document_type": doctype, "disabled": 0}, pluck="name", order_by="title asc"
	):
		rule = frappe.get_doc("Dispatch Rule", rule_name)
		if not dispatching.rule_sends(rule, document):
			continue
		for title, dispatch in dispatches_of(rule, document) or [(rule.title, None)]:
			found.append(
				{
					"rule": rule.name,
					"title": title,
					"use_in_email_dialog": bool(rule.use_in_email_dialog),
					"dispatch": dispatch.name if dispatch else None,
					"status": dispatch.status if dispatch else None,
					"may_send_again": may_send_again,
				}
			)
	return found


def dispatches_of(rule, document) -> list[tuple]:
	"""What a rule made for a document, each with the title the form shows it under: the one dispatch, or, for a rule
	with one dispatch per attachment, one for each file with the name of the file."""
	if not rule.split_attachments:
		key = fingerprint.rule_key(rule.name, document.doctype, document.name)
		dispatch = frappe.db.get_value("Dispatch", {"rule_key": key}, ["name", "status"], as_dict=True)
		return [(rule.title, dispatch)] if dispatch else []
	rows = frappe.get_all(
		"Dispatch",
		filters={
			"rule": rule.name,
			"document_type": document.doctype,
			"document_name": document.name,
			"rule_key": ("is", "set"),
		},
		fields=["name", "status", "file"],
		order_by="creation asc, name asc",
	)
	names = dict(
		frappe.get_all(
			"File",
			filters={"name": ("in", [row.file for row in rows if row.file] or [""])},
			fields=["name", "file_name"],
			as_list=True,
		)
	)
	return [(f"{rule.title}: {names[row.file]}" if row.file in names else rule.title, row) for row in rows]


# How often Send by Rule starts anew after another request sent the same document by the same rule at the same moment.
CONCURRENT_TRIES = 3


@frappe.whitelist(methods=["POST"])
def send_by_rule(doctype: str, name: str, rule: str) -> dict:
	"""Sends a document by a rule; two people who click at once both get the one dispatch, the second after its request
	started its transaction anew."""
	for remaining in range(CONCURRENT_TRIES, 0, -1):
		try:
			dispatch = api.send(doctype, name, rule=rule)
			break
		except frappe.QueryDeadlockError:
			if remaining == 1:
				raise
			frappe.db.rollback()
	return {"name": dispatch.name, "status": dispatch.status}


@frappe.whitelist(methods=["POST"])
def load_preset(
	preset: str, language: str, company: str, sender_account: str, bcc: str | None = None
) -> dict:
	frappe.has_permission("Dispatch Rule", "create", throw=True)
	return presets.load(preset, language, company, sender_account, bcc)
