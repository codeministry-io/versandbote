"""Test data and the guard of the site for the Frappe tests.

Every module of site tests leaves the site as it found it (`site_guard`): Frappe rolls back what a test class made
when the class ends, and a module fails when rows of the watched DocTypes are left behind or gone."""

import json
from contextlib import contextmanager

import frappe


@contextmanager
def as_user(email: str):
	before = frappe.session.user
	frappe.set_user(email)
	try:
		yield
	finally:
		frappe.set_user(before)


@contextmanager
def in_german():
	before = frappe.local.lang
	frappe.local.lang = "de"
	try:
		yield
	finally:
		frappe.local.lang = before


def make_user(email: str, roles: list[str]) -> str:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Versandbote",
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert(ignore_permissions=True)
	return email


def make_data() -> None:
	"""The data every site test stands on; committed, so that the guard does not count it as left behind."""
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the guard compares against a committed state


# The DocTypes whose rows a module of site tests leaves as it found them.
WATCHED = ("Comment", "Version", "Error Log", "Custom Field", "Property Setter", "Deleted Document")


def _site_rows() -> dict[str, list]:
	return {doctype: frappe.get_all(doctype, pluck="name") for doctype in WATCHED}


def site_guard():
	"""`setUpModule` and `tearDownModule` of a module of site tests: the module fails when it leaves the site with
	rows of the watched DocTypes that were not there before it, or without rows that were."""
	before: dict[str, set] = {}

	def set_up() -> None:
		make_data()
		before.update({doctype: set(names) for doctype, names in _site_rows().items()})

	def tear_down() -> None:
		# What is still open counts too: the first commit of the next module would keep it.
		after = _site_rows()
		frappe.db.rollback()
		changed = {}
		for doctype, names in after.items():
			added, removed = sorted(set(names) - before[doctype]), sorted(before[doctype] - set(names))
			if added or removed:
				changed[doctype] = {"added": added, "removed": removed}
		if changed:
			raise AssertionError(f"The module leaves the site changed: {json.dumps(changed, indent=1)}")

	return set_up, tear_down
