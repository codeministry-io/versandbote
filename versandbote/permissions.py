"""Who may read a Dispatch: whoever may read the document it records, and nobody else. A dispatch holds the
recipients and the whole text of a sending, so it is no more open than its document.

Opening a dispatch checks its document with all of Frappe's rules. The list, the link search, the API of lists and
the child tables of a dispatch show only the dispatches of document types the person reads without restriction
(core/access.py): a type under a user permission of the person, read only as owner, or narrowed by another app or a server script is left
out of the list, and its dispatches stay reachable through their documents."""

import frappe

from versandbote.core import access

DISPATCH = "Dispatch"
READING = {None, "read", "report", "print", "export", "select", "email", "share"}


def has_dispatch_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if user == "Administrator" or ptype not in READING:
		return True
	return bool(frappe.has_permission(doc.document_type, "read", doc.document_name, user=user))


def narrowed(doctype: str, user: str) -> bool:
	"""Whether a hook of an app, or a server script of the type Permission Query, narrows the list of a type for the
	person; such a script counts whatever condition it returns."""
	from frappe.core.doctype.server_script.server_script_utils import get_server_script_map

	if get_server_script_map().get("permission_query", {}).get(doctype):
		return True
	hooks = frappe.get_hooks("permission_query_conditions", {})
	methods = hooks.get(doctype, []) + hooks.get("*", [])
	# The methods are the hooks the installed apps declare, called as Frappe's own list query calls them.
	return any(
		frappe.call(frappe.get_attr(method), user, doctype=doctype)  # nosemgrep: frappe-codeinjection-eval
		for method in methods
	)


def reads_every_document_of(doctype: str, user: str) -> bool:
	meta = frappe.get_meta(doctype)
	linked = {field.options for field in meta.get_link_fields() if not field.get("ignore_user_permissions")}
	return access.unrestricted(
		doctype,
		frappe.permissions.get_role_permissions(meta, user=user),
		linked,
		frappe.permissions.get_user_permissions(user),
		narrowed(doctype, user),
	)


def dispatch_query(user=None, doctype=None) -> str:
	user = user or frappe.session.user
	if user == "Administrator":
		return ""
	# The document types come from the index on document_type, not from the rows.
	types = [row[0] for row in frappe.db.sql("select distinct document_type from `tabDispatch`")]
	readable = [name for name in types if name and reads_every_document_of(name, user)]
	if not readable:
		return "1=0"
	return "`tabDispatch`.`document_type` in ({})".format(
		", ".join(frappe.db.escape(name) for name in readable)
	)
