"""Versandziel: an endpoint a channel sends to, with the way the channel authenticates there and its secret, or the one
secret address a mail goes to, which is kept like a secret. It holds for the whole
site, without a company. It is named by hash, so that a new title keeps the name a rule or a dispatch links, and it is
taken out of use by Disabled: a document that links it cannot be deleted. The secret is a Password field, which Frappe
keeps encrypted outside the table and replaces by asterisks in the history; the server reads it back
(api.target_endpoint), and so can a System Manager through Frappe's own methods for passwords. The checks of the form are in core/targets.py."""

import frappe
from frappe import _
from frappe.model.document import Document

from versandbote import messages
from versandbote.core.targets import target_problem


class DispatchTarget(Document):
	def validate(self) -> None:
		problem = target_problem(self.as_dict(), bool(self.secret))
		if problem:
			frappe.throw(_(messages.TARGET_PROBLEMS[problem]))
