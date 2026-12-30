"""Who may read a dispatch on a real ERPNext site: whoever may read its document, and nobody else. The list, the API of
lists and the child tables leave out every document type a person reads only with a restriction, such as a user
permission on a company or a role that reads only its own documents; such dispatches stay open through their
documents, one by one."""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from versandbote import api
from versandbote.tests import helpers
from versandbote.tests.helpers import ACCOUNT, as_user, invoice, make_user

setUpModule, tearDownModule = helpers.site_guard()

ACCOUNTS = "versandbote-accounts-user@example.com"
PROJECTS = "versandbote-projects-user@example.com"
OWNER_ROLE = "Versandbote Own Invoices"
OWNER = "versandbote-own-invoices@example.com"
SELECT_ROLE = "Versandbote Select Invoices"
SELECTOR = "versandbote-select-invoices@example.com"


def send(document):
	return api.send(
		document.doctype, document.name, channel="email", subject="x", message="", sender_account=ACCOUNT
	)


class DispatchPermissionTest(IntegrationTestCase):
	def setUp(self):
		patcher = mock.patch("frappe.enqueue")
		patcher.start()
		self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		for user in (ACCOUNTS, PROJECTS, OWNER, SELECTOR):
			frappe.clear_cache(user=user)
		frappe.clear_cache(doctype="Sales Invoice")
		super().tearDown()

	def listed(self, user: str) -> tuple[list, list]:
		with as_user(user):
			return (
				frappe.get_list("Dispatch", pluck="name"),
				frappe.get_list("Dispatch Recipient", parent_doctype="Dispatch", pluck="address"),
			)

	def test_a_dispatch_is_read_only_by_who_may_read_its_document(self):
		make_user(ACCOUNTS, ["Accounts User"])
		make_user(PROJECTS, ["Projects User"])
		document = invoice()
		dispatch = send(document)
		self.assertTrue(frappe.has_permission("Dispatch", "read", dispatch.name, user=ACCOUNTS))
		self.assertFalse(frappe.has_permission("Dispatch", "read", dispatch.name, user=PROJECTS))
		self.assertFalse(frappe.has_permission("Dispatch", "write", dispatch.name, user=ACCOUNTS))
		names, addresses = self.listed(ACCOUNTS)
		self.assertIn(dispatch.name, names)
		self.assertIn(helpers.CONTACT, addresses)
		names, addresses = self.listed(PROJECTS)
		self.assertNotIn(dispatch.name, names)
		self.assertEqual(addresses, [])
		with as_user(PROJECTS), self.assertRaises(frappe.PermissionError):
			frappe.get_doc("Dispatch", dispatch.name).check_permission("read")

	def test_a_user_permission_on_a_company_leaves_the_type_out_of_the_list(self):
		make_user(ACCOUNTS, ["Accounts User"])
		own = send(invoice())
		other = send(invoice(company=helpers.OTHER_COMPANY, contact="other-company@example.com"))
		frappe.get_doc(
			{"doctype": "User Permission", "user": ACCOUNTS, "allow": "Company", "for_value": helpers.COMPANY}
		).insert(ignore_permissions=True)
		frappe.clear_cache(user=ACCOUNTS)
		names, addresses = self.listed(ACCOUNTS)
		self.assertEqual([name for name in names if name in (own.name, other.name)], [])
		self.assertNotIn("other-company@example.com", addresses)
		self.assertTrue(frappe.has_permission("Dispatch", "read", own.name, user=ACCOUNTS))
		self.assertFalse(frappe.has_permission("Dispatch", "read", other.name, user=ACCOUNTS))

	def test_a_role_that_may_only_select_the_type_leaves_it_out_of_the_list(self):
		if not frappe.db.exists("Role", SELECT_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": SELECT_ROLE, "desk_access": 1}).insert(
				ignore_permissions=True
			)
		make_user(SELECTOR, [SELECT_ROLE])
		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parent": "Sales Invoice",
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": SELECT_ROLE,
				"permlevel": 0,
				"read": 0,
				"select": 1,
			}
		).insert(ignore_permissions=True)
		frappe.clear_cache(doctype="Sales Invoice")
		dispatch = send(invoice())
		names, addresses = self.listed(SELECTOR)
		self.assertNotIn(dispatch.name, names)
		self.assertEqual(addresses, [])

	def test_a_permission_query_server_script_on_the_type_leaves_it_out_of_the_list(self):
		make_user(ACCOUNTS, ["Accounts User"])
		dispatch = send(invoice())
		self.assertIn(dispatch.name, self.listed(ACCOUNTS)[0])
		with mock.patch(
			"frappe.core.doctype.server_script.server_script_utils.get_server_script_map",
			return_value={"permission_query": {"Sales Invoice": "Versandbote Example Script"}},
		):
			names, addresses = self.listed(ACCOUNTS)
		self.assertNotIn(dispatch.name, names)
		self.assertEqual(addresses, [])
		self.assertTrue(frappe.has_permission("Dispatch", "read", dispatch.name, user=ACCOUNTS))

	def test_a_role_that_reads_only_its_own_documents_leaves_the_type_out_of_the_list(self):
		if not frappe.db.exists("Role", OWNER_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": OWNER_ROLE, "desk_access": 1}).insert(
				ignore_permissions=True
			)
		make_user(OWNER, [OWNER_ROLE])
		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parent": "Sales Invoice",
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": OWNER_ROLE,
				"permlevel": 0,
				"read": 1,
				"if_owner": 1,
			}
		).insert(ignore_permissions=True)
		frappe.clear_cache(doctype="Sales Invoice")
		dispatch = send(invoice())
		names, addresses = self.listed(OWNER)
		self.assertNotIn(dispatch.name, names)
		self.assertEqual(addresses, [])
		self.assertFalse(frappe.has_permission("Dispatch", "read", dispatch.name, user=OWNER))
