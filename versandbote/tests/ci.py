"""Steps of the CI job around the Frappe tests: the parts of the app on the site after a migrate, what the app made
that is still on the site when it is removed, and the site after the app is removed.

bench execute runs only methods of installed apps, so the steps run from the directory sites of the bench as
`../env/bin/python -m versandbote.tests.ci <site> <step>`. A step fails with an AssertionError."""

import sys

import frappe

APP = "versandbote"
MODULE = "Versandbote"
BLOCK = "Über Versandbote"
DOCTYPES = (
	"Dispatch Rule",
	"Dispatch Rule Template",
	"Dispatch Rule Linked Attachment",
	"Dispatch",
	"Dispatch Recipient",
	"Dispatch Attachment",
	"Dispatch Attempt",
	"Dispatch Target",
)
ROLE = "Versandbote Manager"
SWEEP = "versandbote.dispatching.sweep"
# The dispatch target the step before the removal makes with a secret, which Frappe keeps outside the table of the
# DocType and which the removal has to take away with it.
TARGET_TITLE = "Versandbote CI target"


def secrets_of(doctype: str) -> int:
	"""How many encrypted values of password fields of the DocType the site keeps."""
	return frappe.db.sql("select count(*) from `__Auth` where doctype = %s", doctype)[0][0]


def check_the_site_with_the_app():
	"""After install and migrate: each part of the app exists once."""
	assert APP in frappe.get_installed_apps()
	assert frappe.db.exists("Module Def", MODULE)
	assert frappe.db.count("Workspace", {"module": MODULE}) == 1
	assert frappe.db.count("Sidebar", {"module": MODULE}) == 1
	assert frappe.db.count("Dock", {"app": APP}) == 1
	assert frappe.db.count("Custom HTML Block", {"name": BLOCK}) == 1
	assert sorted(frappe.get_all("DocType", filters={"module": MODULE}, pluck="name")) == sorted(DOCTYPES)
	assert frappe.db.count("Role", {"name": ROLE}) == 1
	assert frappe.db.get_value("Scheduled Job Type", {"method": SWEEP}, "cron_format") == "*/5 * * * *"
	unique = frappe.db.sql("show index from `tabDispatch` where Column_name = 'rule_key'", as_dict=True)
	assert [row.Non_unique for row in unique] == [0], unique


def leave_records_on_the_site():
	"""Before the removal: a dispatch of an invoice with a PDF kept for it, and a user with the role of the app, so
	that the removal has to take them away."""
	from versandbote import api
	from versandbote.tests import helpers
	from versandbote.tests.pdfs import minimal_pdf

	helpers.make_data()
	helpers.make_user("versandbote-manager@example.com", [ROLE])
	document = helpers.invoice()
	dispatch = api.send(
		"Sales Invoice",
		document.name,
		channel="email",
		recipients=["a@example.com"],
		subject="x",
		sender_account=helpers.ACCOUNT,
		ignore_permissions=True,
	)
	frappe.get_doc(
		{
			"doctype": "File",
			"file_name": "kept.pdf",
			"content": minimal_pdf("Kept"),
			"is_private": 1,
			"attached_to_doctype": "Dispatch",
			"attached_to_name": dispatch.name,
		}
	).insert(ignore_permissions=True)
	if not frappe.db.exists("Dispatch Target", {"title": TARGET_TITLE}):
		frappe.get_doc(
			{
				"doctype": "Dispatch Target",
				"title": TARGET_TITLE,
				"channel": "example_upload",
				"base_url": "https://archive.example.com",
				"authentication": "Header Secret",
				"header_name": "Authorization",
				"secret": "Token example-ci-0001",
			}
		).insert(ignore_permissions=True)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- a step of its own between two bench commands
	assert secrets_of("Dispatch Target") == 1
	assert frappe.db.exists("Dispatch", dispatch.name)
	assert frappe.db.exists("Has Role", {"role": ROLE})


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
		assert not frappe.db.exists("File", {"attached_to_doctype": doctype}), doctype
		assert not frappe.db.exists("Version", {"ref_doctype": doctype}), doctype
	assert not frappe.db.exists("Role", ROLE)
	assert secrets_of("Dispatch Target") == 0
	assert not frappe.db.exists("Has Role", {"role": ROLE})
	assert not frappe.db.exists("Scheduled Job Type", {"method": ["like", "versandbote.%"]})

	from frappe.desk.doctype.dock.dock import resolve_app_dock

	rail = resolve_app_dock("erpnext")
	assert ("Sidebar", MODULE) not in [(item.get("link_type"), item.get("link_to")) for item in rail]


# The fields of Forderungsbote that the site tests make in its place (tests/helpers.py), by DocType.
STAND_INS = {"Sales Invoice": "sepa_mandate", "Mode of Payment": "sepa_direct_debit"}


def remove_the_stand_ins():
	"""Removes the fields the site tests made in the place of Forderungsbote, with their columns, before the real
	app is installed; a site never has both."""
	for doctype, fieldname in STAND_INS.items():
		name = f"{doctype}-{fieldname}"
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
		if frappe.db.has_column(doctype, fieldname):
			frappe.db.sql_ddl(f"alter table `tab{doctype}` drop column `{fieldname}`")
		frappe.clear_cache(doctype=doctype)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- a step of its own between two bench commands


def main(site: str, step: str):
	frappe.init(site)
	frappe.connect()
	try:
		{
			"check_the_site_with_the_app": check_the_site_with_the_app,
			"leave_records_on_the_site": leave_records_on_the_site,
			"check_the_site_without_the_app": check_the_site_without_the_app,
			"remove_the_stand_ins": remove_the_stand_ins,
		}[step]()
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main(*sys.argv[1:])
