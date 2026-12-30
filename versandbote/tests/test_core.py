"""The parts of a dispatch without Frappe: addresses as a person types them, what a dispatch keeps of what it sent,
the key that lets a rule send a document once, and how the status of Frappe's e-mail queue becomes the status of a
dispatch."""

import hashlib
from typing import ClassVar
from unittest import TestCase

from versandbote.core import access, fingerprint, status, texts
from versandbote.core.addresses import invalid_emails, lines, split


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
		context = {"doc": texts.frozen({"contact_display": None})}
		with self.assertRaises(texts.TextError) as raised:
			texts.render("<p>Dear {{ doc.contact_display }},</p>", context, html=True)
		self.assertEqual(raised.exception.code, "text_empty")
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
