"""Versand: the record of one sending of a document. Only Versandbote writes it (dispatching.py), and nobody deletes
it; removing the app drops the table with it."""

import frappe
from frappe import _
from frappe.model.document import Document

from versandbote import messages


class Dispatch(Document):
	def validate(self) -> None:
		if not self.flags.written_by_versandbote:
			frappe.throw(_(messages.DISPATCH_WRITTEN_BY_APP), frappe.PermissionError)

	def on_trash(self) -> None:
		frappe.throw(_(messages.DISPATCH_NOT_DELETED), frappe.PermissionError)
