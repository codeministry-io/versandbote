"""Versandregel: which documents of a type are sent when, through which channel, to whom and with what. The checks
of the form are in core/rules.py; this controller gives them the facts of the site."""

import frappe
from frappe import _
from frappe.model.document import Document

from versandbote import messages
from versandbote.channels import registry
from versandbote.core import rules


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
