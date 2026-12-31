"""Test data and the guard of the site for the Frappe tests.

An invented company with its ledger, a customer, an item, two outgoing e-mail accounts, an e-mail template and the
attach field invoice_pdf on Sales Invoice that holds the stored PDF; every name is looked up before it is made, so a
second run finds it. The e-mail queue is never sent.

Every module of site tests leaves the site as it found it (`site_guard`): Frappe rolls back what a test class made
when the class ends, and a module fails when rows of the watched DocTypes are left behind or gone."""

import json
from contextlib import contextmanager

import frappe

from versandbote import presets
from versandbote.tests.pdfs import minimal_pdf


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


COMPANY = "Versandbote Muster GmbH"
ABBR = "VBM"
OTHER_COMPANY = "Versandbote Zweite GmbH"
OTHER_ABBR = "VBZ"
CUSTOMER = "Muster Kunde AG"
ITEM = "VERSANDBOTE-SERVICE"
PRICE_LIST = "Versandbote Selling"
SENDER = "billing@example.com"
ACCOUNT = "Versandbote Billing"
OTHER_SENDER = "office@example.com"
OTHER_ACCOUNT = "Versandbote Office"
TEMPLATE = "Versandbote Test Invoice"
SUBJECT = "Invoice {{ doc.name }}"
MESSAGE = "<p>Dear {{ doc.customer_name }}, please find invoice {{ doc.name }} of {{ formatted.grand_total }} attached.</p>"
PRINT_FORMAT = "Versandbote Invoice Print"
DUNNING_PRINT_FORMAT = "Versandbote Dunning Print"
LEVEL_PRINT_FORMAT = "Versandbote Level Print"
CONTACT = "accounts-payable@example.com"
STORED_FIELD = "invoice_pdf"
DIRECT_DEBIT = "Muster Lastschrift"
TRANSFER = "Muster Überweisung"
POSTING_DATE = "2026-03-02"
DUE_DATE = "2026-03-16"
PDF = minimal_pdf("An invented hybrid invoice with its embedded e-invoice")


def make(doctype: str, name: str, values: dict) -> str:
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)
	return name


def leaf(doctype: str) -> str:
	"""A group of the tree that is no group itself, as a party or an item needs one."""
	from frappe.utils.nestedset import get_root_of

	found = frappe.db.get_value(doctype, {"is_group": 0}, "name", order_by="name")
	if found:
		return found
	field = frappe.scrub(doctype)
	return (
		frappe.get_doc(
			{"doctype": doctype, f"{field}_name": "Versandbote", f"parent_{field}": get_root_of(doctype)}
		)
		.insert(ignore_permissions=True)
		.name
	)


def make_company(name: str, abbr: str) -> str:
	if not frappe.db.exists("Company", name):
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": name,
				"abbr": abbr,
				"default_currency": "EUR",
				"country": "Germany",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": "Standard",
			}
		).insert(ignore_permissions=True)
	return name


def make_email_account(name: str, email: str) -> str:
	if not frappe.db.exists("Email Account", name):
		account = frappe.get_doc(
			{
				"doctype": "Email Account",
				"email_account_name": name,
				"email_id": email,
				"enable_outgoing": 1,
				"smtp_server": "smtp.example.com",
				"smtp_port": 587,
				"awaiting_password": 1,
			}
		)
		account.flags.ignore_validate = True
		account.insert(ignore_permissions=True)
	return name


# The fields of Forderungsbote that the site tests read, by DocType. Where neither Forderungsbote nor another app
# (the print app ships the mandate too) brought them, the tests make them, marked in their description, and remove
# at the end of each module exactly what they made; a field or column that was there before is never touched. A
# marked field a killed run left behind is removed before a run makes its own; a field without the mark never is.
STAND_IN_MARK = "Made by the site tests of Versandbote in place of Forderungsbote and removed after them."
# The description adds whether the column was there before the field, so that a leftover is removed as it was made.
COLUMN_MADE = " The column is theirs."
COLUMN_KEPT = " The column was there before."
STAND_INS = {
	"Sales Invoice": {
		"fieldname": "sepa_mandate",
		"label": "SEPA Mandate",
		"fieldtype": "Data",
		"insert_after": "customer",
	},
	"Mode of Payment": {"fieldname": "sepa_direct_debit", "label": "SEPA Direct Debit", "fieldtype": "Check"},
}
# What this test run made: (DocType, fieldname) with whether the column was there before.
MADE_STAND_INS: dict[tuple[str, str], bool] = {}


def remove_marked_leftovers() -> None:
	"""Removes the marked fields a run left behind that this run did not make, with their columns where the mark
	says the tests made those."""
	for doctype, field in STAND_INS.items():
		fieldname = field["fieldname"]
		if (doctype, fieldname) in MADE_STAND_INS:
			continue
		name = f"{doctype}-{fieldname}"
		description = frappe.db.get_value("Custom Field", name, "description") or ""
		if not description.startswith(STAND_IN_MARK):
			continue
		# Without a Deleted Document, which the guard of the module would count as a change.
		frappe.db.delete("Custom Field", {"name": name})
		if description.endswith(COLUMN_MADE) and frappe.db.has_column(doctype, fieldname):
			frappe.db.sql_ddl(f"alter table `tab{doctype}` drop column `{fieldname}`")
		frappe.clear_cache(doctype=doctype)


def make_stand_ins() -> None:
	from frappe.custom.doctype.custom_field.custom_field import create_custom_field

	remove_marked_leftovers()
	for doctype, field in STAND_INS.items():
		fieldname = field["fieldname"]
		if frappe.get_meta(doctype).has_field(fieldname) or frappe.db.exists(
			"Custom Field", f"{doctype}-{fieldname}"
		):
			continue
		column_existed = frappe.db.has_column(doctype, fieldname)
		description = STAND_IN_MARK + (COLUMN_KEPT if column_existed else COLUMN_MADE)
		create_custom_field(doctype, {**field, "description": description})
		MADE_STAND_INS[(doctype, fieldname)] = column_existed


def remove_stand_ins() -> None:
	"""Removes the fields this test run made, and their columns where it made those too."""
	if not MADE_STAND_INS:
		return
	for (doctype, fieldname), column_existed in list(MADE_STAND_INS.items()):
		name = f"{doctype}-{fieldname}"
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
		if not column_existed and frappe.db.has_column(doctype, fieldname):
			frappe.db.sql_ddl(f"alter table `tab{doctype}` drop column `{fieldname}`")
		frappe.clear_cache(doctype=doctype)
		del MADE_STAND_INS[(doctype, fieldname)]
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the next module starts from the site as it was


def make_direct_debit_declaration() -> None:
	"""The check Forderungsbote adds to Mode of Payment and the mandate it adds to Sales Invoice, made here where no
	app brought them, and a mode of payment of each kind with its check set."""
	make_stand_ins()
	for mode, collected in ((DIRECT_DEBIT, 1), (TRANSFER, 0)):
		make("Mode of Payment", mode, {"mode_of_payment": mode, "type": "Bank"})
		# The column may be new since the mode was made, when the previous module removed the stand-in.
		frappe.db.set_value("Mode of Payment", mode, "sepa_direct_debit", collected)


def make_data() -> None:
	"""The data every site test stands on; committed, so that the guard does not count it as left behind."""
	if not frappe.db.exists("Company", COMPANY):
		from erpnext.setup.setup_wizard.operations.install_fixtures import install
		from frappe.desk.page.setup_wizard.install_fixtures import update_genders

		update_genders()
		install("Germany")
		make(
			"Fiscal Year",
			"Versandbote 2026",
			{"year": "Versandbote 2026", "year_start_date": "2026-01-01", "year_end_date": "2026-12-31"},
		)
	make_company(COMPANY, ABBR)
	make_company(OTHER_COMPANY, OTHER_ABBR)
	make(
		"Customer",
		CUSTOMER,
		{"customer_name": CUSTOMER, "customer_group": leaf("Customer Group"), "territory": leaf("Territory")},
	)
	make(
		"Item",
		ITEM,
		{"item_code": ITEM, "item_group": leaf("Item Group"), "stock_uom": "Nos", "is_stock_item": 0},
	)
	make(
		"Price List",
		PRICE_LIST,
		{"price_list_name": PRICE_LIST, "currency": "EUR", "selling": 1, "buying": 0, "enabled": 1},
	)
	make_email_account(ACCOUNT, SENDER)
	make_email_account(OTHER_ACCOUNT, OTHER_SENDER)
	make(
		"Print Format",
		PRINT_FORMAT,
		{
			"name": PRINT_FORMAT,
			"doc_type": "Sales Invoice",
			"module": "Accounts",
			"standard": "No",
			"custom_format": 1,
			"print_format_type": "Jinja",
			"html": "<p>{{ doc.name }}</p>",
		},
	)
	for name in (DUNNING_PRINT_FORMAT, LEVEL_PRINT_FORMAT):
		make(
			"Print Format",
			name,
			{
				"name": name,
				"doc_type": "Dunning",
				"module": "Accounts",
				"standard": "No",
				"custom_format": 1,
				"print_format_type": "Jinja",
				"html": "<p>{{ doc.name }}</p>",
			},
		)
	# The Dunning of the tests prints in a plain format of its own, as a site sets its default print format.
	if frappe.get_meta("Dunning").default_print_format != DUNNING_PRINT_FORMAT:
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		make_property_setter(
			"Dunning", None, "default_print_format", DUNNING_PRINT_FORMAT, "Data", for_doctype=True
		)
	template(TEMPLATE)
	presets.make_stored_field()
	make_direct_debit_declaration()
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the guard compares against a committed state


def invoice(
	company: str = COMPANY,
	contact: str | None = CONTACT,
	*,
	submit: bool = True,
	rate: float = 1190.0,
	mode: str | None = None,
	mandate: str | None = None,
):
	"""A Sales Invoice of the customer, submitted unless asked otherwise."""
	document = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"company": company,
			"customer": CUSTOMER,
			"posting_date": POSTING_DATE,
			"set_posting_time": 1,
			"due_date": DUE_DATE,
			"currency": "EUR",
			"conversion_rate": 1,
			"selling_price_list": PRICE_LIST,
			"plc_conversion_rate": 1,
			"ignore_pricing_rule": 1,
			"contact_email": contact,
			"language": "de",
			"items": [{"item_code": ITEM, "qty": 1, "rate": rate}],
			"payment_schedule": [
				{
					"due_date": DUE_DATE,
					"invoice_portion": 100,
					"payment_amount": rate,
					"mode_of_payment": mode,
				}
			],
			"sepa_mandate": mandate,
		}
	).insert(ignore_permissions=True)
	if submit:
		document.submit()
	return document


DUNNING_DATE = "2026-04-01"


def rendered_print(doctype: str, name: str, **arguments) -> dict:
	"""What frappe.attach_print returns, in place of a PDF renderer, which the bench of the tests has no print styles
	for: a small PDF per document and print format, under the name Frappe gives it."""
	text = f"{doctype} {name} {arguments.get('print_format')}"
	return {"fname": f"{name}.pdf".replace(" ", "").replace("/", "-"), "fcontent": minimal_pdf(text)}


def dunning(document, *, submit: bool = True):
	"""A Dunning of a submitted invoice, made by ERPNext's own create_dunning, dated after the due date."""
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

	made = create_dunning(document.name, ignore_permissions=True)
	made.posting_date = DUNNING_DATE
	made.insert(ignore_permissions=True)
	if submit:
		made.submit()
	return made


def store_pdf(document, content: bytes = PDF, file_name: str | None = None):
	"""The PDF stored on a submitted invoice in its attach field, as a file of the invoice."""
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name or f"{document.name}.pdf",
			"content": content,
			"is_private": 1,
			"attached_to_doctype": document.doctype,
			"attached_to_name": document.name,
			"attached_to_field": STORED_FIELD,
		}
	).insert(ignore_permissions=True)
	frappe.db.set_value(document.doctype, document.name, STORED_FIELD, file.file_url)
	return file


def template(name: str, subject: str = SUBJECT, html: str = MESSAGE, **values) -> str:
	"""An e-mail template in HTML mode."""
	return make(
		"Email Template",
		name,
		{"name": name, "subject": subject, "use_html": 1, "response_html": html, **values},
	)


def rule(title: str = "Invoice by e-mail", subject: str | None = None, message: str | None = None, **values):
	"""A rule that sends a submitted Sales Invoice with its stored PDF to the contact of the invoice; with a subject or
	a text of its own, it gets an e-mail template of its own."""
	if subject is not None or message is not None:
		values.setdefault(
			"email_template", template(f"Versandbote {title}", subject or SUBJECT, message or MESSAGE)
		)
	return frappe.get_doc(
		{
			"doctype": "Dispatch Rule",
			"title": title,
			"document_type": "Sales Invoice",
			"event": "Submit",
			"company": COMPANY,
			"channel": "email",
			"recipient_source": "Contact of the Document",
			"bcc": "archive@example.com",
			"sender_account": ACCOUNT,
			"email_template": TEMPLATE,
			"attachment_source": "Stored File from Field",
			"attachment_field": STORED_FIELD,
			**values,
		}
	).insert(ignore_permissions=True)


# The DocTypes whose rows a module of site tests leaves as it found them.
WATCHED = (
	"Dispatch",
	"Email Template",
	"Dispatch Target",
	"Communication",
	"Note",
	"Dispatch Rule",
	"Email Queue",
	"File",
	"Sales Invoice",
	"Dunning",
	"Contact",
	"Comment",
	"Version",
	"Error Log",
	"Custom Field",
	"Property Setter",
	"Deleted Document",
)


def _site_rows() -> dict[str, list]:
	return {doctype: frappe.get_all(doctype, pluck="name") for doctype in WATCHED}


def site_guard():
	"""`setUpModule` and `tearDownModule` of a module of site tests: the module fails when it leaves the site with
	rows of the watched DocTypes that were not there before it, or without rows that were."""
	before: dict[str, set] = {}

	def set_up() -> None:
		try:
			make_data()
		except Exception:
			# tearDownModule does not run when setUpModule fails, so what was made goes here.
			frappe.db.rollback()
			remove_stand_ins()
			raise
		before.update({doctype: set(names) for doctype, names in _site_rows().items()})

	def tear_down() -> None:
		# What is still open counts too: the first commit of the next module would keep it.
		after = _site_rows()
		logged = [
			f"{row.method}: {(row.error or '').strip().splitlines()[-1:]}"
			for row in frappe.get_all(
				"Error Log",
				filters={"name": ("not in", list(before["Error Log"]) or [""])},
				fields=["method", "error"],
			)
		]
		frappe.db.rollback()
		remove_stand_ins()
		changed = {}
		for doctype, names in after.items():
			added, removed = sorted(set(names) - before[doctype]), sorted(before[doctype] - set(names))
			if added or removed:
				changed[doctype] = {"added": added, "removed": removed}
		if changed:
			raise AssertionError(
				f"The module leaves the site changed: {json.dumps(changed, indent=1)}; errors logged: {logged}"
			)

	return set_up, tear_down
