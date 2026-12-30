"""A levelled Dunning of the receivables app Forderungsbote sent by the preset dunning by e-mail: the CI installs that
app, pinned to a commit of its main, in a step of its own and runs this module there with VERSANDBOTE_WITH_FORDERUNGSBOTE
set; without that app the module is skipped, and with the variable set it fails instead of skipping."""

import os
import unittest
from datetime import date
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import formatdate

from versandbote import api, presets
from versandbote.tests import helpers
from versandbote.tests.helpers import COMPANY, invoice

setUpModule, tearDownModule = helpers.site_guard()

WANTED = bool(os.environ.get("VERSANDBOTE_WITH_FORDERUNGSBOTE"))
DAY = date(2026, 6, 1)


def installed() -> bool:
	return "forderungsbote" in frappe.get_installed_apps()


class ReceivablesTest(IntegrationTestCase):
	def setUp(self):
		if not installed():
			if WANTED:
				self.fail("Forderungsbote is not installed although the step installs it.")
			raise unittest.SkipTest("Forderungsbote is not installed.")
		for patcher in (
			mock.patch("frappe.enqueue"),
			mock.patch("frappe.attach_print", side_effect=helpers.rendered_print),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_a_levelled_dunning_goes_out_with_its_payment_deadline(self):
		receivables = frappe.get_attr("forderungsbote.api.due_reminders")
		make_dunning = frappe.get_attr("forderungsbote.api.make_dunning")
		dunning_actions = frappe.get_attr("forderungsbote.api.dunning_actions")
		income_account = frappe.get_cached_value("Company", COMPANY, "default_income_account")
		frappe.get_attr("forderungsbote.dunning_levels.load_german_presets")(COMPANY, income_account)
		rule = presets.load("dunning_email", "de", COMPANY, helpers.ACCOUNT)["rule"]
		bill = invoice()
		(case,) = [found for found in receivables(COMPANY, DAY) if found["sales_invoice"] == bill.name]
		name = make_dunning(
			bill.name, case["payment_schedules"], case["dunning_type"], posting_date=DAY, submit=True
		)
		dunning = frappe.get_doc("Dunning", name)
		self.assertTrue(dunning.payment_deadline)
		(offered,) = frappe.get_hooks("forderungsbote_dispatch_rules")
		self.assertIn(rule, frappe.get_attr(offered)(dunning.dunning_type))
		self.assertIsNone(api.check_rule(rule, "Dunning", name))
		actions = dunning_actions(name)
		print_format = next(
			(action["print_format"] for action in actions if action.get("print_format")), None
		)
		sent = api.send("Dunning", name, rule=rule, print_format=print_format)
		self.assertEqual(sent.status, "Queued")
		self.assertIn(formatdate(dunning.payment_deadline), sent.message)
		self.assertIn(bill.name, sent.message)
		self.assertEqual(api.send("Dunning", name, rule=rule, print_format=print_format).name, sent.name)
