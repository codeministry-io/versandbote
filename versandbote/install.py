"""What installing, migrating and removing the app do beyond what Frappe does with the module.

Installing and migrating make the role Versandbote Manager when it is missing: who keeps the rules and sends a failed
dispatch again. Removing the app takes away what it made: Frappe drops the tables of its DocTypes and removes the
module with its workspace and sidebar; this module removes the rail entry, the block, the role with every assignment
and permission of it, the history and timeline entries of the app's DocTypes, the encrypted secrets of the dispatch targets, the PDFs rendered for dispatches, and
the scheduled job of the sweep with its log. The e-mail templates the rules name
stay: they are the site's data."""

import os

import frappe

from versandbote import messages
from versandbote.about import BLOCK

APP = "versandbote"
SIDEBAR = "Versandbote"
MANAGER_ROLE = "Versandbote Manager"
ROLES = (MANAGER_ROLE,)
DOCTYPES = (
	"Dispatch Rule",
	"Dispatch Rule Template",
	"Dispatch Rule Field",
	"Dispatch Rule Linked Attachment",
	"Dispatch",
	"Dispatch Recipient",
	"Dispatch Attachment",
	"Dispatch Attempt",
	"Dispatch Target",
)
# The key of the site configuration that allows removing the app while dispatches exist.
REMOVE_DISPATCHES = "versandbote_remove_dispatches"


def after_install():
	ensure_roles()


def after_migrate():
	ensure_roles()


def ensure_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
				ignore_permissions=True
			)


def before_uninstall():
	"""Removing the app is refused while dispatches exist, unless the site configuration says so: a dispatch may be a
	record a company has to keep. The rows of the PDFs rendered for dispatches go in the transaction of the removal and
	their files on the disk only once it is committed, so that a dry run, which commits nothing, deletes nothing."""
	count = frappe.db.count("Dispatch")
	if count and not frappe.conf.get(REMOVE_DISPATCHES):
		frappe.throw(frappe._(messages.UNINSTALL_REFUSED).format(count))
	names = frappe.get_all("File", filters={"attached_to_doctype": ("in", DOCTYPES)}, pluck="name")
	paths = [frappe.get_doc("File", name).get_full_path() for name in names]
	if names:
		frappe.db.delete("File", {"name": ("in", names)})
		frappe.db.after_commit.add(lambda: remove_from_disk(paths))


def remove_from_disk(paths: list[str]) -> None:
	for path in paths:
		if os.path.exists(path):
			os.remove(path)


def after_uninstall():
	"""Frappe deletes the sidebar without its on_trash, which would drop the rows of the rail that lead to it."""
	from frappe.desk.doctype.dock.dock import remove_sidebar_rows

	remove_sidebar_rows(SIDEBAR)
	for dock in frappe.get_all("Dock", filters={"app": APP}, pluck="name"):
		frappe.delete_doc("Dock", dock, ignore_permissions=True, force=True)
	if frappe.db.exists("Custom HTML Block", BLOCK):
		frappe.delete_doc("Custom HTML Block", BLOCK, ignore_permissions=True, force=True)
	for doctype in DOCTYPES:
		frappe.db.delete("Version", {"ref_doctype": doctype})
		frappe.db.delete("Comment", {"reference_doctype": doctype})
		# Frappe keeps the values of password fields in __Auth and drops only the table of the DocType.
		frappe.db.delete("__Auth", {"doctype": doctype})
	for job in frappe.get_all("Scheduled Job Type", filters={"method": ["like", f"{APP}.%"]}, pluck="name"):
		frappe.db.delete("Scheduled Job Log", {"scheduled_job_type": job})
		frappe.delete_doc("Scheduled Job Type", job, ignore_permissions=True, force=True)
	for role in ROLES:
		frappe.db.delete("Has Role", {"role": role})
		frappe.db.delete("Custom DocPerm", {"role": role})
		frappe.db.delete("DocPerm", {"role": role})
		if frappe.db.exists("Role", role):
			frappe.delete_doc("Role", role, ignore_permissions=True, force=True)
	frappe.clear_cache()
