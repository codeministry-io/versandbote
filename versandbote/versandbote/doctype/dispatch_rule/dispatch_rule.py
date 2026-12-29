"""Versandregel: which documents of a type are sent when, through which channel, to whom and with what. The checks
of the form are in core/rules.py; this controller gives them the facts of the site. The condition is a field of its
own permission level, which only a System Manager writes."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html

from versandbote import messages
from versandbote.channels import registry
from versandbote.core import rules

RULE_FIELDS = ("name", "title", "document_type", "event", "company", "disabled")


def facts_of(document_type: str) -> rules.Facts:
	meta = frappe.get_meta(document_type)
	return rules.Facts(
		fieldtypes={field.fieldname: field.fieldtype for field in meta.fields},
		submittable=bool(meta.is_submittable),
		channels=frozenset(registry.channels()),
	)


class DispatchRule(Document):
	def validate(self) -> None:
		found = rules.problems(self.as_dict(), facts_of(self.document_type))
		if found:
			frappe.throw("<br>".join(_(messages.RULE_PROBLEMS[code]) for code in found))
		others = frappe.get_all(
			"Dispatch Rule", filters={"document_type": self.document_type}, fields=list(RULE_FIELDS)
		)
		overlapping = rules.overlapping(self.as_dict(), others)
		if overlapping:
			frappe.msgprint(
				_(messages.RULES_OVERLAP).format(", ".join(escape_html(title) for title in overlapping)),
				indicator="orange",
				alert=True,
			)
