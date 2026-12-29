"""Steps of the CI job around the Frappe tests: the parts of the app on the site after a migrate, what the app made
that is still on the site when it is removed, and the site after the app is removed.

bench execute runs only methods of installed apps, so the steps run from the directory sites of the bench as
`../env/bin/python -m versandbote.tests.ci <site> <step>`. A step fails with an AssertionError."""

import sys

import frappe

APP = "versandbote"
MODULE = "Versandbote"
BLOCK = "Über Versandbote"
DOCTYPES = ()


def check_the_site_with_the_app():
	"""After install and migrate: each part of the app exists once."""
	assert APP in frappe.get_installed_apps()
	assert frappe.db.exists("Module Def", MODULE)
	assert frappe.db.count("Workspace", {"module": MODULE}) == 1
	assert frappe.db.count("Sidebar", {"module": MODULE}) == 1
	assert frappe.db.count("Dock", {"app": APP}) == 1
	assert frappe.db.count("Custom HTML Block", {"name": BLOCK}) == 1
	assert sorted(frappe.get_all("DocType", filters={"module": MODULE}, pluck="name")) == sorted(DOCTYPES)


def leave_records_on_the_site():
	"""Before the removal: what the app made and the removal has to take away."""
	assert frappe.db.exists("Custom HTML Block", BLOCK)


def check_the_site_without_the_app():
	"""After bench uninstall-app versandbote: the module and what hangs on it are gone, the rest works."""
	assert APP not in frappe.get_installed_apps()
	assert not frappe.db.exists("Module Def", MODULE)
	assert not frappe.db.exists("Workspace", MODULE)
	assert not frappe.db.exists("Sidebar", MODULE)
	assert not frappe.db.exists("Custom HTML Block", BLOCK)
	assert not frappe.db.exists("Dock Item", {"link_type": "Sidebar", "link_to": MODULE})
	assert not frappe.db.exists("Dock", {"app": APP})
	for doctype in DOCTYPES:
		assert not frappe.db.exists("DocType", doctype), doctype
		assert not frappe.db.table_exists(doctype), doctype

	from frappe.desk.doctype.dock.dock import resolve_app_dock

	rail = resolve_app_dock("erpnext")
	assert ("Sidebar", MODULE) not in [(item.get("link_type"), item.get("link_to")) for item in rail]


def main(site: str, step: str):
	frappe.init(site)
	frappe.connect()
	try:
		{
			"check_the_site_with_the_app": check_the_site_with_the_app,
			"leave_records_on_the_site": leave_records_on_the_site,
			"check_the_site_without_the_app": check_the_site_without_the_app,
		}[step]()
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main(*sys.argv[1:])
