"""Loading a preset into a site (the texts and values are in core/presets.py). Loading is idempotent: the field, the
e-mail template and the rule of a company that exist are left as they are, so a second load changes nothing, also not
what a person changed since. The notes say what else the preset needs on this site."""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_field

from versandbote import messages
from versandbote.core import presets
from versandbote.dispatching import RULE, direct_debit_check

PDF_SETTINGS = "PDF on Submit Settings"


def make_stored_field() -> None:
	if not frappe.db.exists("Custom Field", f"Sales Invoice-{presets.STORED_FIELD}"):
		create_custom_field("Sales Invoice", dict(presets.STORED_FIELD_DEFINITION))


def make_template(language: str) -> str:
	"""The e-mail template of the preset in a language, made when it does not exist and never overwritten."""
	name = presets.template_name(language)
	if not frappe.db.exists("Email Template", name):
		frappe.get_doc(presets.invoice_email_template(language)).insert(ignore_permissions=True)
	return name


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
	if direct_debit_check() is None:
		found.append(messages.PRESET_NOTES["no_direct_debit"])
	return [_(note) for note in found]


def make_dunning_template(language: str) -> str:
	"""The e-mail template of the preset dunning by e-mail in a language, made when it does not exist and never
	overwritten."""
	name = presets.dunning_template_name(language)
	if not frappe.db.exists("Email Template", name):
		frappe.get_doc(presets.dunning_email_template(language)).insert(ignore_permissions=True)
	return name


def load(preset: str, language: str, company: str, sender_account: str, bcc: str | None = None) -> dict:
	"""Loads a preset for a company and returns the rule and the notes."""
	if preset not in presets.PRESETS or language not in presets.LANGUAGES:
		frappe.throw(_(messages.PRESET_UNKNOWN))
	if preset == presets.DUNNING_EMAIL:
		for other in presets.LANGUAGES:
			make_dunning_template(other)
		template, found_notes = presets.dunning_template_name(language), list
		stored = frappe.get_meta("Sales Invoice").has_field(presets.STORED_FIELD)
		values = presets.dunning_email_rule(language, company, sender_account, bcc or "", stored)
	else:
		make_stored_field()
		for other in presets.LANGUAGES:
			make_template(other)
		template, found_notes = presets.template_name(language), notes
		values = presets.invoice_email_rule(language, company, sender_account, bcc or "")
	rule = frappe.db.get_value(RULE, {"preset": preset, "company": company})
	if not rule:
		rule = frappe.get_doc(values).insert().name
	return {"rule": rule, "template": template, "notes": found_notes()}
