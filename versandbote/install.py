"""What removing the app does beyond what Frappe does with the module.

Frappe drops the tables of the app's DocTypes and removes the module with its workspace and sidebar; this module
removes the rail entry and the block, which have no module."""

import frappe

from versandbote.about import BLOCK

APP = "versandbote"
SIDEBAR = "Versandbote"


def after_uninstall():
	"""Frappe deletes the sidebar without its on_trash, which would drop the rows of the rail that lead to it."""
	from frappe.desk.doctype.dock.dock import remove_sidebar_rows

	remove_sidebar_rows(SIDEBAR)
	for dock in frappe.get_all("Dock", filters={"app": APP}, pluck="name"):
		frappe.delete_doc("Dock", dock, ignore_permissions=True, force=True)
	if frappe.db.exists("Custom HTML Block", BLOCK):
		frappe.delete_doc("Custom HTML Block", BLOCK, ignore_permissions=True, force=True)
	frappe.clear_cache()
