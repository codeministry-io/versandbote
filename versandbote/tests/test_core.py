"""The parts of a dispatch without Frappe: addresses as a person types them, what a dispatch keeps of what it sent,
the key that lets a rule send a document once, and how the status of Frappe's e-mail queue becomes the status of a
dispatch."""

import hashlib
import re
from datetime import datetime, timedelta
from decimal import Decimal
from typing import ClassVar
from unittest import TestCase

from jinja2 import Environment

from versandbote.core import access, einvoice, fingerprint, presets, rules, status, texts, waiting, wording
from versandbote.core.addresses import invalid_emails, lines, split
from versandbote.tests.pdfs import hybrid_pdf, plain_pdf


class AddressesTest(TestCase):
	def test_splits_at_commas_semicolons_and_line_breaks_and_keeps_each_once(self):
		self.assertEqual(
			split(" billing@example.com,\nOffice@example.com; office@example.com ;;\n"),
			("billing@example.com", "Office@example.com"),
		)
		self.assertEqual(split(None), ())
		self.assertEqual(split(""), ())

	def test_finds_what_is_no_e_mail_address(self):
		self.assertEqual(
			invalid_emails(
				("billing@example.com", "billing", "a b@example.com", "x@localhost", "x@example.")
			),
			("billing", "a b@example.com", "x@localhost", "x@example."),
		)

	def test_keeps_one_address_per_line(self):
		self.assertEqual(lines(("a@example.com", "b@example.com")), "a@example.com\nb@example.com")


class FingerprintTest(TestCase):
	def test_hashes_the_whole_message_in_its_order(self):
		one = fingerprint.content_hash("Invoice RE-0001", "<p>Hello</p>", ["a" * 64, "b" * 64])
		self.assertEqual(len(one), 64)
		self.assertEqual(
			one, fingerprint.content_hash("Invoice RE-0001", "<p>Hello</p>", ["a" * 64, "b" * 64])
		)
		self.assertNotEqual(
			one, fingerprint.content_hash("Invoice RE-0001", "<p>Hello</p>", ["b" * 64, "a" * 64])
		)
		self.assertNotEqual(
			one, fingerprint.content_hash("Invoice RE-0002", "<p>Hello</p>", ["a" * 64, "b" * 64])
		)
		self.assertEqual(fingerprint.digest(b"x"), hashlib.sha256(b"x").hexdigest())

	def test_the_key_of_a_dispatch_is_the_same_for_each_attempt_and_another_on_a_site_made_anew(self):
		key = fingerprint.dispatch_key("erp.example.com", "DSP-00001", "2026-03-02 10:00:00")
		self.assertEqual(key, fingerprint.dispatch_key("erp.example.com", "DSP-00001", "2026-03-02 10:00:00"))
		for other in (
			("erp.example.com", "DSP-00002", "2026-03-02 10:00:00"),
			("test.example.com", "DSP-00001", "2026-03-02 10:00:00"),
			("erp.example.com", "DSP-00001", "2026-04-02 10:00:00"),
		):
			with self.subTest(other=other):
				self.assertNotEqual(key, fingerprint.dispatch_key(*other))

	def test_the_key_of_a_file_is_one_per_rule_document_and_file(self):
		key = fingerprint.rule_key("rule-1", "Sales Invoice", "RE-0001", "file-1")
		self.assertNotEqual(key, fingerprint.rule_key("rule-1", "Sales Invoice", "RE-0001"))
		self.assertNotEqual(key, fingerprint.rule_key("rule-1", "Sales Invoice", "RE-0001", "file-2"))

	def test_the_rule_key_is_one_per_rule_and_document(self):
		key = fingerprint.rule_key("rule-1", "Sales Invoice", "RE-0001")
		self.assertEqual(len(key), 64)
		self.assertEqual(key, fingerprint.rule_key("rule-1", "Sales Invoice", "RE-0001"))
		self.assertNotEqual(key, fingerprint.rule_key("rule-2", "Sales Invoice", "RE-0001"))
		self.assertNotEqual(key, fingerprint.rule_key("rule-1", "Sales Invoice", "RE-0002"))
		self.assertNotEqual(key, fingerprint.rule_key("rule-1", "Sales Order", "RE-0001"))
		self.assertNotEqual(fingerprint.rule_key("a", "b c", "d"), fingerprint.rule_key("a b", "c", "d"))


class StatusTest(TestCase):
	def test_only_sent_and_error_of_the_queue_are_final(self):
		rows = {"a@example.com": "Sent", "B@example.com": ""}
		self.assertEqual(
			status.from_email_queue("Sent", None, rows),
			{
				"status": status.SENT,
				"error": None,
				"recipients": {"a@example.com": "Sent", "b@example.com": "Sent"},
			},
		)
		for queued in ("Not Sent", "Sending", "Partially Sent"):
			with self.subTest(queue=queued):
				self.assertEqual(
					status.from_email_queue(queued, None, rows),
					{"status": status.QUEUED, "error": None, "recipients": {}},
				)

	def test_an_error_fails_only_the_recipients_the_mail_did_not_reach(self):
		traceback = "Traceback (most recent call last):\n  File x\nsmtplib.SMTPRecipientsRefused: refused\n\n"
		self.assertEqual(
			status.from_email_queue(
				"Error", traceback, {"a@example.com": "Sent", "b@example.com": "Not Sent"}
			),
			{
				"status": status.FAILED,
				"error": "smtplib.SMTPRecipientsRefused: refused",
				"recipients": {"a@example.com": "Sent", "b@example.com": "Failed"},
			},
		)
		self.assertEqual(
			status.from_email_queue("Error", None, {}),
			{"status": status.FAILED, "error": "Error", "recipients": {}},
		)
		self.assertEqual(
			status.from_email_queue("Error", "late", {"a@example.com": "Sent"}),
			{"status": status.SENT, "error": None, "recipients": {"a@example.com": "Sent"}},
		)
		self.assertEqual(len(status.short_error("x" * 2000)), status.LONGEST_ERROR)
		self.assertEqual(status.short_error(None), "")

	def test_a_queue_entry_that_is_gone_makes_the_dispatch_unknown(self):
		self.assertEqual(
			status.from_email_queue(None, None, {"a@example.com": "Not Sent"}),
			{
				"status": status.UNKNOWN,
				"error": status.QUEUE_GONE,
				"recipients": {"a@example.com": "Unknown"},
			},
		)

	def test_the_statuses_of_a_dispatch(self):
		self.assertEqual(status.STATUSES, ("Waiting", "Queued", "Sent", "Failed", "Unknown", "Not Sent"))


class TextsTest(TestCase):
	CONTEXT: ClassVar[dict] = {
		"doc": texts.frozen({"name": "RE-0001", "customer_name": "Muster & <Söhne>", "items": [{"qty": 1}]})
	}

	def test_a_value_in_a_path_is_one_segment_of_it(self):
		context = {"doc": texts.frozen({"name": "RE/2026 1", "note": None}, "doc")}
		self.assertEqual(texts.render_path("documents/{{ doc.name }}/", context), "documents/RE%2F2026%201/")
		self.assertEqual(texts.render_path("{{ doc.note | default('', true) }}", context), "")
		with self.assertRaises(texts.TextError):
			texts.render_path("{{ doc.note }}", context)

	def test_values_are_escaped_in_the_text_and_plain_in_the_subject(self):
		self.assertEqual(
			texts.render("<p>{{ doc.customer_name }}</p>", self.CONTEXT, html=True),
			"<p>Muster &amp; &lt;Söhne&gt;</p>",
		)
		self.assertEqual(
			texts.render("Invoice  {{ doc.name }}\nfor {{ doc.customer_name }}", self.CONTEXT, html=False),
			"Invoice RE-0001 for Muster & <Söhne>",
		)

	def test_a_value_the_document_does_not_have_stops_the_sending(self):
		for template in ("{{ x }}", "{{ doc.no_such_field }}", "{% if missing %}x{% endif %}"):
			with self.subTest(template=template), self.assertRaises(texts.TextError) as raised:
				texts.render(template, self.CONTEXT, html=True)
			self.assertEqual(raised.exception.code, "text_undefined")

	def test_the_values_are_a_read_only_copy(self):
		for template in ("{{ doc.update({'name': 'x'}) }}", "{{ doc.items.append(1) }}"):
			with self.subTest(template=template), self.assertRaises(texts.TextError):
				texts.render(template, self.CONTEXT, html=True)
		with self.assertRaises(texts.TextError) as raised:
			texts.render("{{ ''.__class__ }}", self.CONTEXT, html=True)
		self.assertIn(raised.exception.code, {"text_unsafe", "text_undefined"})
		self.assertEqual(texts.render("{{ doc['items'][0].qty }}", self.CONTEXT, html=True), "1")

	def test_an_empty_value_stops_the_sending_unless_the_template_handles_it(self):
		context = {"doc": texts.frozen({"contact_display": None}, "doc")}
		with self.assertRaises(texts.TextError) as raised:
			texts.render("<p>Dear {{ doc.contact_display }},</p>", context, html=True)
		self.assertEqual(
			(raised.exception.code, raised.exception.detail), ("text_empty", "doc.contact_display")
		)
		with self.assertRaises(texts.TextError) as raised:
			texts.render("{{ contact_display }}", texts.frozen({"contact_display": None}), html=False)
		self.assertEqual(raised.exception.detail, "contact_display")
		with self.assertRaises(texts.TextError) as raised:
			texts.render("{{ none_value }}", {"none_value": None}, html=False)
		self.assertEqual(raised.exception.detail, "None")
		self.assertEqual(texts.render("{{ x == None }}", texts.frozen({"x": None}), html=False), "True")
		self.assertEqual(texts.render("{{ {x: 1}[None] }}", texts.frozen({"x": None}), html=False), "1")
		self.assertEqual(
			texts.render(
				"<p>Dear {{ doc.contact_display | default('Sir or Madam', true) }},</p>", context, html=True
			),
			"<p>Dear Sir or Madam,</p>",
		)
		self.assertEqual(texts.render("{% if doc.contact_display %}x{% endif %}y", context, html=False), "y")

	def test_a_template_that_cannot_be_parsed(self):
		self.assertEqual(texts.problem("{% if %}"), "text_syntax")
		self.assertIsNone(texts.problem(None))
		self.assertIsNone(texts.problem("{{ doc.name }}"))
		with self.assertRaises(texts.TextError) as raised:
			texts.render("{% if %}", self.CONTEXT, html=True)
		self.assertEqual(raised.exception.code, "text_syntax")
		self.assertEqual(str(texts.TextError("text_syntax")), "text_syntax")


class AccessTest(TestCase):
	READ: ClassVar[dict] = {"read": 1}

	def test_a_type_read_by_a_role_without_restriction(self):
		self.assertTrue(access.unrestricted("Sales Invoice", self.READ, {"Company"}, {}, False))

	def test_no_read_owner_only_a_user_permission_or_a_narrowing_condition_restricts(self):
		self.assertFalse(access.unrestricted("Sales Invoice", {}, set(), {}, False))
		self.assertFalse(access.unrestricted("Sales Invoice", {"select": 1}, set(), {}, False))
		owner = {"read": 1, "has_if_owner_enabled": True, "if_owner": {"read": 1}}
		self.assertFalse(access.unrestricted("Sales Invoice", owner, set(), {}, False))
		self.assertFalse(
			access.unrestricted("Sales Invoice", self.READ, {"Company"}, {"Company": [{"doc": "A"}]}, False)
		)
		self.assertFalse(
			access.unrestricted("Sales Invoice", self.READ, set(), {"Sales Invoice": [{"doc": "X"}]}, False)
		)
		self.assertFalse(access.unrestricted("Sales Invoice", self.READ, set(), {}, True))

	def test_a_user_permission_for_other_types_or_on_an_unlinked_type_does_not_restrict(self):
		only_orders = {"Company": [{"doc": "A", "applicable_for": "Sales Order"}]}
		self.assertTrue(access.unrestricted("Sales Invoice", self.READ, {"Company"}, only_orders, False))
		self.assertTrue(
			access.unrestricted("Sales Invoice", self.READ, {"Customer"}, {"Company": [{"doc": "A"}]}, False)
		)
		for_invoices = {"Company": [{"doc": "A", "applicable_for": "Sales Invoice"}]}
		self.assertFalse(access.unrestricted("Sales Invoice", self.READ, {"Company"}, for_invoices, False))

	def test_owner_only_when_reading_is_under_the_owner_condition(self):
		self.assertFalse(access.owner_only({"read": 1}))
		self.assertFalse(access.owner_only({"read": 1, "has_if_owner_enabled": True}))
		self.assertFalse(
			access.owner_only(
				{"read": 1, "select": 1, "has_if_owner_enabled": True, "if_owner": {"select": 1}}
			)
		)
		self.assertTrue(
			access.owner_only({"read": 1, "select": 1, "has_if_owner_enabled": True, "if_owner": {"read": 1}})
		)
		self.assertTrue(
			access.owner_only({"read": 1, "has_if_owner_enabled": True, "if_owner": {"read": 1, "select": 1}})
		)


class WordingTest(TestCase):
	COLLECTED: ClassVar[set] = {"Lastschrift"}

	def wording(self, rows, collected=True, mandate="MANDATE-1", outstanding="119.00"):
		check = (lambda mode: mode in self.COLLECTED) if collected else None
		rows = [(mode, Decimal(amount)) for mode, amount in rows]
		return wording.payment_wording(rows, check, mandate=mandate, outstanding=Decimal(outstanding))

	def test_direct_debit_only_with_every_row_with_an_amount_collected_and_a_mandate(self):
		self.assertEqual(self.wording([("Lastschrift", "60"), ("Lastschrift", "59")]), wording.DIRECT_DEBIT)
		self.assertEqual(self.wording([("Lastschrift", "119"), ("Bank", "0")]), wording.DIRECT_DEBIT)
		self.assertEqual(self.wording([("Lastschrift", "119")], mandate=None), wording.NEUTRAL)

	def test_transfer_when_a_row_with_an_amount_is_not_collected_or_there_is_none(self):
		self.assertEqual(self.wording([("Lastschrift", "60"), ("Bank", "59")]), wording.TRANSFER)
		self.assertEqual(self.wording([("Lastschrift", "60"), (None, "59")]), wording.TRANSFER)
		self.assertEqual(self.wording([]), wording.TRANSFER)
		self.assertEqual(self.wording([("Lastschrift", "0")]), wording.TRANSFER)

	def test_neutral_without_the_declaration_and_settled_with_nothing_outstanding(self):
		self.assertEqual(self.wording([("Lastschrift", "119")], collected=False), wording.NEUTRAL)
		for outstanding in ("0", "0.00", "-10.00"):
			with self.subTest(outstanding=outstanding):
				self.assertEqual(
					self.wording([("Lastschrift", "119")], outstanding=outstanding), wording.SETTLED
				)
		self.assertEqual(wording.WORDINGS, ("direct_debit", "transfer", "neutral", "settled"))


class PresetTest(TestCase):
	def test_both_languages_have_the_four_wordings_and_the_same_placeholders(self):
		self.assertEqual(sorted(presets.TEXTS), sorted(presets.LANGUAGES))
		placeholders = {
			language: sorted(re.findall(r"\{\{.*?\}\}|\{%.*?%\}", values["subject"] + values["message"]))
			for language, values in presets.TEXTS.items()
		}
		self.assertEqual(placeholders["de"], placeholders["en"])
		for language, values in presets.TEXTS.items():
			with self.subTest(language=language):
				for value in ("settled", "direct_debit", "transfer"):
					self.assertIn(f'payment_wording == "{value}"', values["message"])
				self.assertIn("{% else %}", values["message"])
				self.assertIn("formatted.outstanding_amount", values["message"])

	def test_every_wording_renders_with_the_values_of_an_invoice(self):
		context = {
			"name": "RE-0001",
			"doc": texts.frozen({"name": "RE-0001"}, "doc"),
			"formatted": texts.frozen(
				{"posting_date": "02.03.2026", "due_date": "16.03.2026", "outstanding_amount": "1.190,00 €"}
			),
		}
		for language, values in presets.TEXTS.items():
			for value in wording.WORDINGS:
				with self.subTest(language=language, wording=value):
					text = texts.render(values["message"], context | {"payment_wording": value}, html=True)
					self.assertIn("RE-0001", text)
					self.assertEqual(texts.render(values["subject"], context, html=False)[-7:], "RE-0001")

	def test_a_lenient_rendering_with_the_form_values_alone_shows_the_text_without_the_wording(self):
		# Frappe's e-mail dialog renders with a lenient Jinja environment and the form's values at the top level.
		lenient = Environment(autoescape=True)
		form = {"name": "RE-0001", "doctype": "Sales Invoice", "email_signature": "", "email_footer": ""}
		for language, values in presets.TEXTS.items():
			with self.subTest(language=language):
				text = lenient.from_string(values["message"]).render(**form)
				self.assertIn("RE-0001", text)
				self.assertNotIn("SEPA", text)
				self.assertEqual(lenient.from_string(values["subject"]).render(**form)[-7:], "RE-0001")

	def test_the_dunning_texts_name_the_invoices_the_amount_and_a_deadline_only_where_there_is_one(self):
		rows = ({"sales_invoice": "RE-0001"}, {"sales_invoice": "RE-0001"}, {"sales_invoice": "RE-0002"})
		values = {"name": "MAHN-0001", "overdue_payments": rows, "grand_total": 1190.0, "currency": "EUR"}
		formatted = {"grand_total": "1.190,00 €", "payment_deadline": "14.04.2026"}
		lenient = Environment(autoescape=True)
		for language, texts_of in presets.DUNNING_TEXTS.items():
			with self.subTest(language=language):
				strict = texts.frozen(values | {"payment_deadline": "2026-04-14"})
				context = dict(strict) | {"formatted": texts.frozen(formatted, "formatted")}
				text = texts.render(texts_of["message"], context, html=True)
				self.assertIn("RE-0001, RE-0002", text)
				self.assertIn("1.190,00 €", text)
				self.assertIn("14.04.2026", text)
				self.assertEqual(texts.render(texts_of["subject"], context, html=False)[-9:], "MAHN-0001")
				empty = dict(texts.frozen(values | {"payment_deadline": None})) | {
					"formatted": texts.frozen(formatted, "formatted")
				}
				self.assertNotIn("14.04.2026", texts.render(texts_of["message"], empty, html=True))
				without_app = dict(texts.frozen(values)) | {"formatted": texts.frozen(formatted, "formatted")}
				self.assertNotIn("14.04.2026", texts.render(texts_of["message"], without_app, html=True))
				dialog = lenient.from_string(texts_of["message"]).render(**values)
				self.assertIn("RE-0001, RE-0002", dialog)
				self.assertIn("1190.0 EUR", dialog)

	def test_the_dunning_rule_is_sent_on_request_with_the_print_of_the_dunning(self):
		values = presets.dunning_email_rule("de", "Muster GmbH", "Billing", "")
		self.assertEqual(
			(
				values["document_type"],
				values["event"],
				values["recipient_source"],
				values["attachment_source"],
			),
			("Dunning", "Manual", "Contact of the Document", "Print Format"),
		)
		self.assertNotIn("print_format", values)
		self.assertEqual(values["email_template"], presets.dunning_template_name("de"))
		self.assertEqual(
			[(row["language"], row["email_template"]) for row in values["templates"]],
			[("de", "Versandbote: Mahnung per E-Mail"), ("en", "Versandbote: Dunning by E-Mail")],
		)
		(copy,) = values["linked_attachments"]
		self.assertEqual((copy["enabled"], copy["source"]), (0, "Print Format"))
		stored = presets.dunning_email_rule("de", "Muster GmbH", "Billing", "", True)["linked_attachments"][0]
		self.assertEqual(
			(
				stored["enabled"],
				stored["table_field"],
				stored["link_field"],
				stored["source"],
				stored["file_field"],
				stored["require_einvoice"],
			),
			(0, "overdue_payments", "sales_invoice", "Stored File from Field", "invoice_pdf", 1),
		)
		invoice_rule = presets.invoice_email_rule("en", "Muster GmbH", "Billing", "")
		self.assertEqual(
			[row["email_template"] for row in invoice_rule["templates"]],
			["Versandbote: Rechnung per E-Mail", "Versandbote: Invoice by E-Mail"],
		)
		for language in presets.LANGUAGES:
			template = presets.dunning_email_template(language)
			self.assertEqual((template["use_html"], template["reference_doctype"]), (1, "Dunning"))

	def test_the_rule_sends_the_stored_pdf_with_its_e_invoice_to_the_contact(self):
		values = presets.invoice_email_rule("de", "Muster GmbH", "Billing", "")
		self.assertEqual(
			{
				key: values[key]
				for key in (
					"document_type",
					"event",
					"include_returns",
					"recipient_source",
					"attachment_source",
				)
			},
			{
				"document_type": "Sales Invoice",
				"event": "Submit",
				"include_returns": 0,
				"recipient_source": "Contact of the Document",
				"attachment_source": "Stored File from Field",
			},
		)
		self.assertEqual(
			(values["attachment_field"], values["require_einvoice"], values["use_in_email_dialog"]),
			("invoice_pdf", 1, 1),
		)
		self.assertNotIn("condition", values)
		facts = rules.Facts({"invoice_pdf": "Attach"}, True, frozenset({"email"}))
		self.assertEqual(rules.problems(values, facts), [])

	def test_the_stored_field_belongs_to_the_invoices(self):
		"""No module: removing the app keeps the links of the invoices to their stored PDFs."""
		self.assertNotIn("module", presets.STORED_FIELD_DEFINITION)
		self.assertNotIn("allow_on_submit", presets.STORED_FIELD_DEFINITION)
		self.assertEqual(presets.STORED_FIELD_DEFINITION["read_only"], 1)

	def test_the_template_of_each_language_is_in_html_mode_and_named_after_its_origin(self):
		for language in presets.LANGUAGES:
			with self.subTest(language=language):
				values = presets.invoice_email_template(language)
				self.assertEqual((values["use_html"], values["reference_doctype"]), (1, "Sales Invoice"))
				self.assertTrue(values["name"].startswith("Versandbote: "))
				self.assertEqual(
					presets.invoice_email_rule(language, "Muster GmbH", "Billing", "")["email_template"],
					values["name"],
				)


class EinvoiceTest(TestCase):
	def test_only_an_xml_file_under_a_name_of_an_e_invoice_standard_counts(self):
		self.assertEqual(einvoice.embedded_einvoice(hybrid_pdf()), ["factur-x.xml"])
		self.assertEqual(
			einvoice.embedded_einvoice(hybrid_pdf(name="ZUGFeRD-invoice.xml")), ["ZUGFeRD-invoice.xml"]
		)
		self.assertEqual(einvoice.embedded_einvoice(hybrid_pdf(name="xrechnung.xml")), ["xrechnung.xml"])
		self.assertEqual(einvoice.embedded_einvoice(hybrid_pdf(name="notes.xml")), [])
		self.assertEqual(einvoice.embedded_einvoice(plain_pdf()), [])
		self.assertEqual(einvoice.embedded_einvoice(b"no pdf"), [])
		self.assertEqual(einvoice.EINVOICE_NAMES, {"factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml"})


class WaitingTest(TestCase):
	def test_a_dispatch_fails_once_it_waited_longer_than_its_rule_allows(self):
		since = datetime(2026, 3, 2, 8, 0)
		self.assertFalse(waiting.waited_too_long(since, 4, since + timedelta(hours=4)))
		self.assertTrue(waiting.waited_too_long(since, 4, since + timedelta(hours=4, seconds=1)))
		self.assertTrue(
			waiting.waited_too_long(since, 0, since + timedelta(hours=waiting.DEFAULT_HOURS, minutes=1))
		)
		self.assertFalse(waiting.waited_too_long(None, 4, since))
