"""The methods the desk calls: the choices of the form of a rule, and sending a dispatch again. Sending again is for a
Versandbote Manager or a System Manager who may e-mail the document; another app calls versandbote.api instead."""

import frappe
from frappe import _

from versandbote import api, messages
from versandbote.channels import registry
from versandbote.core import rules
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
		{"value": name, "label": _(channel.label), "uses_target": channel.uses_target}
		for name, channel in sorted(registry.channels().items())
	]
	if not (document_type and frappe.db.exists("DocType", document_type)):
		return {"channels": channels, "recipient_fields": [], "attachment_fields": []}
	meta = frappe.get_meta(document_type)
	return {
		"channels": channels,
		"recipient_fields": _choices(meta, rules.ADDRESS_FIELDTYPES),
		"attachment_fields": _choices(meta, rules.FILE_FIELDTYPES),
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
