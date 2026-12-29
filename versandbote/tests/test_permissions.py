"""Who may read a dispatch on a real ERPNext site: whoever may read its document, and nobody else, in the list and on
the form; a manager of Versandbote reads every dispatch of a document he may read."""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from versandbote import api
from versandbote.tests import helpers
from versandbote.tests.helpers import ACCOUNT, as_user, invoice, make_user

setUpModule, tearDownModule = helpers.site_guard()

ACCOUNTS = "versandbote-accounts-user@example.com"
PROJECTS = "versandbote-projects-user@example.com"


class DispatchPermissionTest(IntegrationTestCase):
	def setUp(self):
		patcher = mock.patch("frappe.enqueue")
		patcher.start()
		self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_a_dispatch_is_read_only_by_who_may_read_its_document(self):
		make_user(ACCOUNTS, ["Accounts User"])
		make_user(PROJECTS, ["Projects User"])
		document = invoice()
		dispatch = api.send(
			"Sales Invoice", document.name, channel="email", subject="x", message="", sender_account=ACCOUNT
		)
		self.assertTrue(frappe.has_permission("Sales Invoice", "read", document.name, user=ACCOUNTS))
		self.assertFalse(frappe.has_permission("Sales Invoice", "read", document.name, user=PROJECTS))

		self.assertTrue(frappe.has_permission("Dispatch", "read", dispatch.name, user=ACCOUNTS))
		self.assertFalse(frappe.has_permission("Dispatch", "read", dispatch.name, user=PROJECTS))
		self.assertFalse(frappe.has_permission("Dispatch", "write", dispatch.name, user=ACCOUNTS))
		with as_user(ACCOUNTS):
			self.assertIn(dispatch.name, frappe.get_list("Dispatch", pluck="name"))
		with as_user(PROJECTS):
			self.assertNotIn(dispatch.name, frappe.get_list("Dispatch", pluck="name"))
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc("Dispatch", dispatch.name).check_permission("read")
