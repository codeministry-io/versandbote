"""Dunning letters on a real ERPNext site with ERPNext's own Dunning: the preset makes one rule and its e-mail
templates once; the rule sends a submitted Dunning only when asked, with its print, to its contact, once per rule;
the caller may pass a print format; check_rule gives the refusal a sending would meet without sending; the rules for
Dunning are offered to the receivables app; and the form of the Dunning shows its dispatch. The receivables app is
not installed here (test_dunning_receivables.py)."""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from versandbote import api, desk, presets
from versandbote.tests import helpers
from versandbote.tests.helpers import COMPANY, OTHER_COMPANY, dunning, invoice, store_pdf
from versandbote.tests.pdfs import hybrid_pdf, plain_pdf

setUpModule, tearDownModule = helpers.site_guard()

RULE_GERMAN = "Mahnung per E-Mail (Versandbote Muster GmbH)"


class DunningTest(IntegrationTestCase):
	def setUp(self):
		for patcher in (
			mock.patch("frappe.enqueue"),
			mock.patch("frappe.attach_print", side_effect=helpers.rendered_print),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def load(self, language: str = "de") -> str:
		return presets.load("dunning_email", language, COMPANY, helpers.ACCOUNT)["rule"]

	def test_the_preset_makes_one_rule_on_request_and_its_templates_once(self):
		rule = self.load()
		self.assertEqual(self.load("en"), rule)
		found = frappe.get_doc("Dispatch Rule", rule)
		self.assertEqual(
			(found.document_type, found.event, found.attachment_source, found.print_format, found.title),
			("Dunning", "Manual", "Print Format", None, RULE_GERMAN),
		)
		for name in ("Versandbote: Mahnung per E-Mail", "Versandbote: Dunning by E-Mail"):
			template = frappe.get_doc("Email Template", name)
			self.assertEqual((template.use_html, template.reference_doctype), (1, "Dunning"))
		frappe.db.set_value(
			"Email Template", "Versandbote: Mahnung per E-Mail", "subject", "Geändert {{ name }}"
		)
		self.load()
		self.assertEqual(
			frappe.db.get_value("Email Template", "Versandbote: Mahnung per E-Mail", "subject"),
			"Geändert {{ name }}",
		)

	def test_a_submitted_dunning_is_not_sent_by_itself(self):
		self.load()
		document = dunning(invoice())
		self.assertFalse(frappe.db.exists("Dispatch", {"document_name": document.name}))

	def test_a_dunning_is_sent_once_per_rule_with_its_print_to_its_contact(self):
		rule = self.load()
		bill = invoice()
		document = dunning(bill)
		first = api.send("Dunning", document.name, rule=rule)
		self.assertEqual(first.status, "Queued")
		self.assertEqual(first.subject, f"Offene Rechnungen: {document.name}")
		self.assertIn(bill.name, first.message)
		self.assertEqual([row.address for row in first.recipients if row.kind == "To"], [helpers.CONTACT])
		(attachment,) = first.attachments
		self.assertTrue(attachment.file_name.endswith(".pdf"))
		self.assertEqual(frappe.get_meta("Dunning").default_print_format, helpers.DUNNING_PRINT_FORMAT)
		again = api.send("Dunning", document.name, rule=rule)
		self.assertEqual(again.name, first.name)
		self.assertEqual(frappe.db.count("Dispatch", {"document_name": document.name}), 1)
		self.assertEqual(frappe.db.count("Email Queue", {"reference_name": document.name}), 1)

	def test_the_caller_may_pass_the_print_format_of_the_level(self):
		rule = self.load()
		document = dunning(invoice())
		sent = api.send("Dunning", document.name, rule=rule, print_format=helpers.LEVEL_PRINT_FORMAT)
		self.assertEqual((sent.status, sent.print_format), ("Queued", helpers.LEVEL_PRINT_FORMAT))
		with self.assertRaises(frappe.ValidationError):
			api.send("Dunning", document.name, rule=rule, subject="x")

	def test_the_contact_person_of_a_dunning_comes_before_the_copied_contact_e_mail(self):
		rule = self.load()
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Erika",
				"last_name": "Musterfrau",
				"is_primary_contact": 1,
				"email_ids": [{"email_id": "receivables@example.com", "is_primary": 1}],
				"links": [{"link_doctype": "Customer", "link_name": helpers.CUSTOMER}],
			}
		).insert(ignore_permissions=True)
		document = dunning(invoice())
		self.assertEqual((document.contact_person, document.contact_email), (contact.name, helpers.CONTACT))
		sent = api.send("Dunning", document.name, rule=rule)
		self.assertEqual(
			[row.address for row in sent.recipients if row.kind == "To"], ["receivables@example.com"]
		)

	def test_check_rule_gives_the_refusal_a_sending_would_meet_and_sends_nothing(self):
		rule = self.load()
		document = dunning(invoice())
		draft = dunning(invoice(), submit=False)
		self.assertIsNone(api.check_rule(rule, "Dunning"))
		self.assertIsNone(api.check_rule(rule, "Dunning", document.name))
		self.assertEqual(api.check_rule(rule, "Sales Invoice"), "rule_other_doctype")
		self.assertEqual(api.check_rule(rule, "Dunning", draft.name), "document_draft")
		without_contact = dunning(invoice(contact=None))
		self.assertEqual(api.check_rule(rule, "Dunning", without_contact.name), "no_recipient")
		frappe.db.set_value("Email Template", "Versandbote: Mahnung per E-Mail", "use_html", 0)
		self.assertEqual(api.check_rule(rule, "Dunning", document.name), "template_not_html")
		frappe.db.set_value("Dispatch Rule", rule, "disabled", 1)
		self.assertEqual(api.check_rule(rule, "Dunning"), "rule_disabled")
		self.assertFalse(frappe.db.exists("Dispatch", {"document_type": "Dunning"}))

	def test_check_rule_reports_a_stored_file_that_is_missing_and_a_rule_that_does_not_hold(self):
		stored = helpers.rule()
		bill = invoice()
		self.assertEqual(api.check_rule(stored.name, "Sales Invoice", bill.name), "stored_file_missing")
		other = invoice(company=OTHER_COMPANY)
		self.assertEqual(api.check_rule(stored.name, "Sales Invoice", other.name), "rule_does_not_apply")
		self.assertFalse(frappe.db.exists("Dispatch", {"document_name": other.name}))

	def test_check_rule_answers_with_a_code_where_it_cannot_judge(self):
		rule = self.load()
		document = dunning(invoice())
		self.assertEqual(api.check_rule("no-such-rule", "Dunning", document.name), "rule_unknown")
		self.assertEqual(api.check_rule(None, "Dunning"), "rule_unknown")
		frappe.db.set_value("Dispatch Rule", rule, "condition", "doc.grand_total > 'x'")
		self.assertEqual(api.check_rule(rule, "Dunning", document.name), "condition_error")
		frappe.db.set_value("Dispatch Rule", rule, {"condition": None, "channel": "fax"})
		self.assertEqual(api.check_rule(rule, "Dunning", document.name), "channel_unknown")

	def test_check_rule_answers_for_documents_it_cannot_find_or_may_not_send(self):
		rule = self.load()
		document = dunning(invoice())
		self.assertEqual(api.check_rule(rule, "No Such DocType", document.name), "document_unknown")
		self.assertEqual(api.check_rule(rule, None, document.name), "document_unknown")
		self.assertEqual(api.check_rule(rule, "Sales Invoice", document.name), "document_unknown")
		self.assertEqual(api.check_rule(rule, "Dunning", "MAHN-DOES-NOT-EXIST"), "document_unknown")
		stranger = helpers.make_user("versandbote-check-stranger@example.com", ["Projects User"])
		with helpers.as_user(stranger):
			self.assertEqual(api.check_rule(rule, "Dunning", document.name), "not_permitted")
			self.assertIsNone(api.check_rule(rule, "Dunning", document.name, ignore_permissions=True))

	def test_check_rule_reads_the_stored_file_as_the_sending_does(self):
		stored = helpers.rule(event="Manual", require_einvoice=1)
		bill = invoice()
		store_pdf(bill, plain_pdf())
		self.assertEqual(api.check_rule(stored.name, "Sales Invoice", bill.name), "einvoice_missing")
		store_pdf(bill, hybrid_pdf("An invented invoice"))
		self.assertIsNone(api.check_rule(stored.name, "Sales Invoice", bill.name))
		self.assertEqual(api.send("Sales Invoice", bill.name, rule=stored.name).status, "Queued")
		store_pdf(bill, hybrid_pdf("Another invented invoice"))
		self.assertEqual(api.check_rule(stored.name, "Sales Invoice", bill.name), "stored_file_changed")

	def test_check_rule_and_send_refuse_the_same_documents(self):
		rule = self.load()
		draft = dunning(invoice(), submit=False)
		code = api.check_rule(rule, "Dunning", draft.name)
		with self.assertRaises(frappe.ValidationError) as raised:
			api.send("Dunning", draft.name, rule=rule)
		self.assertEqual(raised.exception.code, code)

	def test_the_rules_for_dunning_are_offered_to_the_receivables_app(self):
		rule = self.load()
		self.assertEqual(api.dunning_rules(), [rule])
		own = frappe.get_doc(
			{"doctype": "Dunning Type", "dunning_type": "Versandbote Reminder", "company": COMPANY}
		).insert(ignore_permissions=True)
		other = frappe.get_doc(
			{
				"doctype": "Dunning Type",
				"dunning_type": "Versandbote Second Reminder",
				"company": OTHER_COMPANY,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(api.dunning_rules(own.name), [rule])
		self.assertEqual(api.dunning_rules(other.name), [])
		frappe.db.set_value("Dispatch Rule", rule, "disabled", 1)
		self.assertEqual(api.dunning_rules(), [])
		self.assertEqual(frappe.get_hooks("forderungsbote_dispatch_channels"), ["email"])

	def test_the_form_of_the_dunning_offers_the_rule_and_shows_its_dispatch(self):
		rule = self.load()
		document = dunning(invoice())
		(entry,) = desk.rules_for("Dunning", document.name)
		self.assertEqual((entry["rule"], entry["dispatch"]), (rule, None))
		sent = desk.send_by_rule("Dunning", document.name, rule)
		(entry,) = desk.rules_for("Dunning", document.name)
		self.assertEqual((entry["dispatch"], entry["status"]), (sent["name"], "Queued"))

	def test_describe_names_the_interface_and_its_functions(self):
		described = api.describe()
		self.assertEqual((described["app"], described["interface"]), ("versandbote", 1))
		self.assertIn("check_rule", described["functions"])
