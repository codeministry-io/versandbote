"""Versandregel: which documents of a type are sent when, through which channel, to whom and with what. The checks
of the form are in core/rules.py; this controller gives them the facts of the site. The condition is a field of its
own permission level, which only a System Manager writes."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html

from versandbote import dispatching, messages
from versandbote.channels import contract, registry
from versandbote.core import rules

RULE_FIELDS = ("name", "title", "document_type", "event", "company", "disabled")


def facts_of(document_type: str, template: str | None = None, language_templates=()) -> rules.Facts:
	meta = frappe.get_meta(document_type)
	channels = registry.channels()
	return rules.Facts(
		fieldtypes={field.fieldname: field.fieldtype for field in meta.fields},
		submittable=bool(meta.is_submittable),
		channels=frozenset(channels),
		template=template_of(template),
		target_channels=frozenset(name for name, channel in channels.items() if channel.uses_target),
		recipientless=frozenset(
			name for name, channel in channels.items() if not contract.uses_recipients(channel)
		),
		targets=dict(frappe.get_all("Dispatch Target", fields=["name", "channel"], as_list=True)),
		language_templates={name: template_of(name) for name in language_templates if name},
	)


def template_of(name: str | None) -> dict | None:
	"""What the rules need to know of an e-mail template: its mode, its document type, its subject and its body."""
	if not name or not frappe.db.exists("Email Template", name):
		return None
	template = frappe.get_doc("Email Template", name)
	return {
		"use_html": bool(template.use_html),
		"reference_doctype": template.reference_doctype,
		"subject": template.subject,
		"body": template.response_html if template.use_html else template.response,
	}


def fields_of(doctype: str) -> dict[str, tuple[str, str | None]]:
	return {field.fieldname: (field.fieldtype, field.options) for field in frappe.get_meta(doctype).fields}


def linked_problems(document_type: str, rows) -> list[str]:
	"""The problems of the linked attachments of a rule, with the fields of the DocTypes they name."""
	document_fields = fields_of(document_type)
	child_fields, linked_fields, found = {}, {}, []
	for row in rows:
		table = document_fields.get(row.table_field or "", ("", None))
		if table[0] == "Table" and table[1] and table[1] not in child_fields:
			child_fields[table[1]] = fields_of(table[1])
		fields = child_fields.get(table[1] or "", {}) if row.table_field else document_fields
		fieldtype, linked = fields.get(row.link_field or "", ("", None))
		if (
			fieldtype == "Link"
			and linked
			and linked not in linked_fields
			and frappe.db.exists("DocType", linked)
		):
			linked_fields[linked] = {name: kind for name, (kind, _options) in fields_of(linked).items()}
		code = rules.linked_problem(row.as_dict(), document_fields, child_fields, linked_fields)
		if code:
			found.append(code)
	return found


def on_request_next_to(rule) -> bool:
	"""Whether an enabled rule on request sends the same documents as a rule: same document type, and of no company
	or of the same one."""
	return any(
		not rule.company or not company or company == rule.company
		for company in frappe.get_all(
			"Dispatch Rule",
			filters={
				"document_type": rule.document_type,
				"event": rules.MANUAL,
				"disabled": 0,
				"name": ("!=", rule.name or ""),
			},
			pluck="company",
		)
	)


class DispatchRule(Document):
	def validate(self) -> None:
		languages = [row.email_template for row in self.get("templates") or []]
		found = rules.problems(self.as_dict(), facts_of(self.document_type, self.email_template, languages))
		found += [
			code
			for code in linked_problems(self.document_type, self.get("linked_attachments") or [])
			if code not in found
		]
		if found:
			frappe.throw("<br>".join(_(messages.RULE_PROBLEMS[code]) for code in found))
		others = frappe.get_all(
			"Dispatch Rule", filters={"document_type": self.document_type}, fields=list(RULE_FIELDS)
		)
		if self.event in rules.SENDING_BY_ITSELF and not self.disabled and on_request_next_to(self):
			frappe.msgprint(_(messages.SUBMIT_NEXT_TO_ON_REQUEST), indicator="orange", alert=True)
		overlapping = rules.overlapping(self.as_dict(), others)
		if overlapping:
			frappe.msgprint(
				_(messages.RULES_OVERLAP).format(", ".join(escape_html(title) for title in overlapping)),
				indicator="orange",
				alert=True,
			)

	def on_update(self) -> None:
		clear_boot()

	def on_trash(self) -> None:
		clear_boot()


def clear_boot() -> None:
	"""Frappe keeps the boot of each user, which names the document types with rules, until it is cleared; the
	document types with a rule on insert are kept too, and forgotten again after the commit, since another request may
	have read them meanwhile."""
	frappe.cache.delete_key("bootinfo")
	dispatching.forget_insert_rules()
	frappe.db.after_commit.add(dispatching.forget_insert_rules)
