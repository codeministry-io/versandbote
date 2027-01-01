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
from versandbote.core.targets import leads_elsewhere, target_problem


class DispatchTarget(Document):
	def validate(self) -> None:
		problem = target_problem(self.as_dict(), bool(self.secret))
		if not problem and self.keeps_its_secret() and leads_elsewhere(self.get_doc_before_save(), self):
			problem = "secret_to_enter_again"
		if problem:
			frappe.throw(_(messages.TARGET_PROBLEMS[problem]))

	def keeps_its_secret(self) -> bool:
		"""Whether the secret is the one stored before: Frappe hands a Password field nobody changed over as
		asterisks, from the desk as well as for a request that leaves the field out."""
		return bool(self.get_doc_before_save() and self.secret and self.is_dummy_password(self.secret))
