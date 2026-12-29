"""The methods the desk calls: the choices of the form of a rule, and sending a failed dispatch again."""

import frappe
from frappe import _

from versandbote import api, messages
from versandbote.channels import registry
from versandbote.core import rules
from versandbote.core import status as dispatch_status


@frappe.whitelist()
def rule_choices(document_type: str) -> dict:
	"""The channels of the site, and the fields of a document type that may hold a recipient or a stored file."""
	frappe.has_permission("Dispatch Rule", "write", throw=True)
	choices = [
		{"value": name, "label": _(channel.label)} for name, channel in sorted(registry.channels().items())
	]
	fields = []
	if document_type and frappe.db.exists("DocType", document_type):
		fields = [(field.fieldname, field.fieldtype) for field in frappe.get_meta(document_type).fields]
	return {
		"channels": choices,
		"recipient_fields": rules.fields_of(fields, rules.ADDRESS_FIELDTYPES),
		"attachment_fields": rules.fields_of(fields, rules.FILE_FIELDTYPES),
	}


@frappe.whitelist(methods=["POST"])
def retry(dispatch: str) -> str:
	frappe.has_permission("Dispatch", "read", dispatch, throw=True)
	if frappe.db.get_value("Dispatch", dispatch, "status") != dispatch_status.FAILED:
		frappe.throw(_(messages.RETRY_ONLY_FAILED))
	return api.retry(dispatch).status
