"""Who may read a Dispatch: whoever may read the document it records, and nobody else. A dispatch holds the
recipients and the whole text of a sending, so it is no more open than its document. The list shows the dispatches of
the document types a person may read; opening one checks the document itself."""

import frappe

DISPATCH = "Dispatch"
READING = {None, "read", "report", "print", "export", "select", "email", "share"}


def has_dispatch_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if user == "Administrator" or ptype not in READING:
		return True
	return bool(frappe.has_permission(doc.document_type, "read", doc.document_name, user=user))


def dispatch_query(user=None, doctype=None) -> str:
	user = user or frappe.session.user
	if user == "Administrator":
		return ""
	types = [row[0] for row in frappe.db.sql("select distinct document_type from `tabDispatch`")]
	readable = [doctype for doctype in types if frappe.has_permission(doctype, "read", user=user)]
	if not readable:
		return "1=0"
	return "`tabDispatch`.`document_type` in ({})".format(
		", ".join(frappe.db.escape(name) for name in readable)
	)
