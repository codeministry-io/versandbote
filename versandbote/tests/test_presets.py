"""The preset "invoice by e-mail on submit" on a real ERPNext site: loading it twice makes one field and one rule per
company; the rule sends a submitted invoice with its stored hybrid PDF and refuses one without an embedded e-invoice;
its text names the outstanding amount and takes the wording of direct debit (with a mandate), of transfer, the neutral
one without a mandate or without the declaration of direct debit, and the one for an invoice with nothing outstanding;
a return is not sent; and a dispatch that waits too long for its stored file fails and can be sent again.

The site of the tests has the check and the mandate of Forderungsbote, made by the helpers in its place; the neutral
case hides the check."""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from versandbote import api, dispatching, presets
from versandbote.tests import helpers
from versandbote.tests.helpers import COMPANY, invoice, store_pdf
from versandbote.tests.pdfs import hybrid_pdf, plain_pdf

setUpModule, tearDownModule = helpers.site_guard()


class PresetTest(IntegrationTestCase):
	def setUp(self):
		patcher = mock.patch("frappe.enqueue")
		self.enqueue = patcher.start()
		self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def load(self, language: str = "de") -> dict:
		return presets.load("invoice_email", language, COMPANY, helpers.ACCOUNT, "archive@example.com")

	def dispatch_of(self, document):
		return frappe.get_doc("Dispatch", frappe.db.get_value("Dispatch", {"document_name": document.name}))

	def send(self, content: bytes | None = None, **values):
		document = invoice(**values)
		store_pdf(document, content or hybrid_pdf())
		for name in frappe.get_all("Dispatch", filters={"document_name": document.name}, pluck="name"):
			dispatching.process(name)
		return self.dispatch_of(document)

	def test_loading_twice_makes_one_rule_per_company(self):
		first = self.load()
		self.assertEqual(self.load()["rule"], first["rule"])
		self.assertEqual(self.load("en")["rule"], first["rule"])
		self.assertEqual(frappe.db.count("Dispatch Rule", {"preset": "invoice_email", "company": COMPANY}), 1)
		rule = frappe.get_doc("Dispatch Rule", first["rule"])
		self.assertEqual(
			(rule.event, rule.condition, rule.include_returns, rule.attachment_field, rule.require_einvoice),
			("Submit", None, 0, "invoice_pdf", 1),
		)
		self.assertEqual(
			(rule.use_in_email_dialog, rule.bcc, rule.email_template),
			(1, "archive@example.com", "Versandbote: Rechnung per E-Mail"),
		)
		template = frappe.get_doc("Email Template", "Versandbote: Rechnung per E-Mail")
		self.assertEqual((template.use_html, template.reference_doctype), (1, "Sales Invoice"))
		self.assertTrue(frappe.db.exists("Email Template", "Versandbote: Invoice by E-Mail"))
		field = frappe.get_doc("Custom Field", "Sales Invoice-invoice_pdf")
		self.assertEqual((field.fieldtype, field.allow_on_submit, field.module), ("Attach", 0, None))

	def test_an_edited_template_is_never_overwritten(self):
		self.load()
		frappe.db.set_value(
			"Email Template", "Versandbote: Rechnung per E-Mail", "subject", "Ihre Rechnung {{ doc.name }}"
		)
		self.load()
		self.assertEqual(
			frappe.db.get_value("Email Template", "Versandbote: Rechnung per E-Mail", "subject"),
			"Ihre Rechnung {{ doc.name }}",
		)

	def test_the_stored_file_of_an_invoice_is_never_swapped_for_another_one(self):
		self.load()
		document = invoice()
		store_pdf(document, hybrid_pdf())
		(name,) = frappe.get_all("Dispatch", filters={"document_name": document.name}, pluck="name")
		dispatching.process(name)
		first = frappe.get_doc("Dispatch", name)
		self.assertEqual(first.status, "Queued")
		self.assertTrue(first.stored_sha256)
		frappe.db.set_value("Dispatch", name, "status", "Sent")
		store_pdf(document, hybrid_pdf("Another invented invoice"))
		again = api.send_again(name, "The customer asks for the invoice again.")
		self.assertEqual(again.status, "Failed")
		self.assertIn("not the one its first dispatch sent", again.error)

	def test_a_hand_over_that_never_finishes_fails_the_dispatch_after_three_starts(self):
		self.load()
		document = invoice()
		store_pdf(document, hybrid_pdf())
		(name,) = frappe.get_all("Dispatch", filters={"document_name": document.name}, pluck="name")
		with mock.patch.object(dispatching, "hand_over", side_effect=[None]):
			dispatching.process(name)
		self.assertEqual(frappe.db.get_value("Dispatch", name, "handovers_started"), 0)
		frappe.db.set_value("Dispatch", name, "handovers_started", dispatching.INTERRUPTED_HANDOVERS)
		dispatching.process(name)
		self.assertEqual(
			frappe.db.get_value("Dispatch", name, ["status", "error"]),
			(
				"Failed",
				"The hand-over was started 3 times without finishing, for example because the stored PDF stopped the reader.",
			),
		)
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": document.name}))

	def test_with_forderungsbote_its_own_function_decides_direct_debit(self):
		self.load()
		asked = []

		def collected(mode):
			asked.append(mode)
			return True

		get_attr = frappe.get_attr
		with (
			mock.patch.object(dispatching, "forderungsbote_installed", return_value=True),
			mock.patch.object(
				dispatching.frappe,
				"get_attr",
				side_effect=lambda path: (
					collected if path == dispatching.DIRECT_DEBIT_FUNCTION else get_attr(path)
				),
			),
		):
			debit = self.send(mode=helpers.TRANSFER, mandate="MANDATE-0003")
		self.assertIn("SEPA-Lastschrift", debit.message)
		self.assertEqual(asked, [helpers.TRANSFER])

	def test_the_notes_say_what_the_site_still_needs(self):
		notes = self.load()["notes"]
		self.assertEqual(len(notes), 1)
		self.assertTrue(notes[0].startswith("No installed app stores the PDF of an invoice at submit"))

	def test_the_wordings_of_payment(self):
		self.load()
		debit = self.send(mode=helpers.DIRECT_DEBIT, mandate="MANDATE-0001")
		self.assertIn("SEPA-Lastschrift", debit.message)
		without_mandate = self.send(mode=helpers.DIRECT_DEBIT)
		self.assertIn("ist am", without_mandate.message)
		self.assertNotIn("Lastschrift", without_mandate.message)
		transfer = self.send(mode=helpers.TRANSFER)
		self.assertIn("Bitte überweisen Sie den Betrag", transfer.message)
		with mock.patch.object(dispatching, "DIRECT_DEBIT_FIELD", "no_such_field"):
			neutral = self.send(mode=helpers.DIRECT_DEBIT, mandate="MANDATE-0002")
			self.assertIn("No mode of payment declares SEPA direct debit", " ".join(self.load()["notes"]))
		self.assertIn("ist am", neutral.message)
		self.assertNotIn("Lastschrift", neutral.message)
		for dispatch in (debit, without_mandate, transfer, neutral):
			with self.subTest(dispatch=dispatch.name):
				self.assertEqual((dispatch.status, len(dispatch.attachments)), ("Queued", 1))
				self.assertTrue(dispatch.subject.startswith("Rechnung "))

	def test_an_invoice_with_nothing_outstanding_says_so(self):
		self.load()
		document = invoice(mode=helpers.TRANSFER)
		frappe.db.set_value("Sales Invoice", document.name, "outstanding_amount", 0)
		store_pdf(document, hybrid_pdf())
		dispatching.process(frappe.db.get_value("Dispatch", {"document_name": document.name}))
		self.assertIn("nichts mehr offen", self.dispatch_of(document).message)

	def test_a_stored_pdf_without_an_embedded_e_invoice_is_not_sent(self):
		self.load()
		dispatch = self.send(plain_pdf())
		self.assertEqual(
			(dispatch.status, dispatch.error), ("Failed", "The stored PDF contains no embedded e-invoice.")
		)
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": dispatch.document_name}))

	def test_a_dispatch_that_waits_too_long_fails_and_is_sent_again_once_the_file_is_there(self):
		self.load()
		document = invoice()
		(name,) = frappe.get_all("Dispatch", filters={"document_name": document.name}, pluck="name")
		dispatching.process(name)
		self.assertEqual(frappe.db.get_value("Dispatch", name, "status"), "Waiting")
		self.assertTrue(frappe.db.get_value("Dispatch", name, "waiting_since"))
		frappe.db.set_value("Dispatch", name, "waiting_since", "2999-01-01 00:00:00")
		dispatching.process(name)
		self.assertEqual(frappe.db.get_value("Dispatch", name, "status"), "Waiting")
		frappe.db.set_value("Dispatch", name, "waiting_since", "2000-01-01 00:00:00")
		with mock.patch.object(
			dispatching, "rendered", side_effect=AssertionError("no rendering while waiting")
		):
			dispatching.process(name)
		self.assertEqual(
			frappe.db.get_value("Dispatch", name, ["status", "error"]),
			("Failed", "The stored file is missing: it was not attached within the hours the rule waits."),
		)
		store_pdf(document, hybrid_pdf())
		self.assertEqual(api.retry(name).status, "Queued")

	def test_a_return_is_not_sent(self):
		self.load()
		rule = frappe.get_doc("Dispatch Rule", self.load()["rule"])
		returned = frappe._dict(doctype="Sales Invoice", company=COMPANY, is_return=1)
		self.assertFalse(dispatching.rule_holds(rule, returned))
		rule.include_returns = 1
		self.assertTrue(dispatching.rule_holds(rule, returned))

	def test_an_unknown_preset_or_language_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			presets.load("no_such_preset", "de", COMPANY, helpers.ACCOUNT)
		with self.assertRaises(frappe.ValidationError):
			presets.load("invoice_email", "fr", COMPANY, helpers.ACCOUNT)
