"""Loading a preset into a site (the texts and values are in core/presets.py). Loading is idempotent: the field and the
rule of a company that exist are left as they are, so a second load changes nothing, also not what a person changed
since. The notes say what else the preset needs on this site."""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_field

from versandbote import messages
from versandbote.core import presets
from versandbote.dispatching import RULE, direct_debit_modes

PDF_SETTINGS = "PDF on Submit Settings"


def make_stored_field() -> None:
	if not frappe.db.exists("Custom Field", f"Sales Invoice-{presets.STORED_FIELD}"):
		create_custom_field("Sales Invoice", dict(presets.STORED_FIELD_DEFINITION))


def notes() -> list[str]:
	"""What the preset invoice by e-mail on submit still needs on this site, as sentences for the manager."""
	found = []
	if not frappe.db.exists("DocType", PDF_SETTINGS):
		found.append(messages.PRESET_NOTES["no_pdf_app"])
	else:
		rows = frappe.get_single(PDF_SETTINGS).get("enabled_for") or []
		if not any(
			row.get("document_type") == "Sales Invoice" and row.get("attach_to_field") == presets.STORED_FIELD
			for row in rows
		):
			found.append(messages.PRESET_NOTES["pdf_row_missing"])
	if direct_debit_modes() is None:
		found.append(messages.PRESET_NOTES["no_direct_debit"])
	return [_(note) for note in found]


def load(preset: str, language: str, company: str, sender_account: str, bcc: str | None = None) -> dict:
	"""Loads a preset for a company and returns the rule and the notes."""
	if preset not in presets.PRESETS or language not in presets.LANGUAGES:
		frappe.throw(_(messages.PRESET_UNKNOWN))
	make_stored_field()
	rule = frappe.db.get_value(RULE, {"preset": preset, "company": company})
	if not rule:
		values = presets.invoice_email_rule(language, company, sender_account, bcc or "")
		rule = frappe.get_doc(values).insert().name
	return {"rule": rule, "notes": notes()}
