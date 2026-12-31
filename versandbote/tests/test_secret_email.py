"""The channel E-Mail to a Secret Address on a real ERPNext site: the mail goes to the address of its target, and the
address stands nowhere on the site but encrypted at the target. The connection to a mail server is a stand-in; what a
real conversation does is proven without a bench (test_smtp.py)."""

from email import message_from_bytes, policy
from unittest import mock

import frappe

from versandbote import api
from versandbote.core import smtp
from versandbote.tests import helpers
from versandbote.tests.helpers import ACCOUNT, PDF, SENDER, invoice, store_pdf
from versandbote.tests.test_once import OnceTestCase

setUpModule, tearDownModule = helpers.site_guard()

ADDRESS = "Inbox-4711@example.com"
# Where a mail or a sending leaves something on a site.
TRACES = (
	"Dispatch",
	"Dispatch Attempt",
	"Dispatch Attachment",
	"Dispatch Recipient",
	"Dispatch Target",
	"Dispatch Rule",
	"Email Queue",
	"Email Queue Recipient",
	"Communication",
	"Comment",
	"Version",
	"Error Log",
	"Contact",
)


def target(**values):
	return frappe.get_doc(
		{
			"doctype": "Dispatch Target",
			"title": "Example Receiver",
			"channel": "secret_email",
			"authentication": "No Authentication",
			"secret_address": ADDRESS,
			**values,
		}
	).insert(ignore_permissions=True)


def secret_rule(**values):
	return helpers.rule(
		**{
			"title": "Invoice to the receiver",
			"channel": "secret_email",
			"target": values.pop("target", None) or target().name,
			"bcc": "",
			**values,
		}
	)


class SecretEmailTest(OnceTestCase):
	def setUp(self):
		super().setUp()
		self.delivered: list[tuple] = []
		self.answer = smtp.Answer("Sent", None, 250)
		for patcher in (
			mock.patch.object(smtp, "connect", return_value=mock.Mock()),
			mock.patch.object(smtp, "deliver", side_effect=self.deliver),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def deliver(self, session, sender, recipient, content):
		self.delivered.append((sender, recipient, message_from_bytes(content, policy=policy.default)))
		if isinstance(self.answer, Exception):
			raise self.answer
		return self.answer

	def assert_no_trace(self):
		for doctype in TRACES:
			with self.subTest(doctype=doctype):
				self.assertNotIn(ADDRESS.lower(), str(frappe.get_all(doctype, fields=["*"], limit=0)).lower())

	def test_the_mail_goes_to_the_address_of_the_target_which_stands_nowhere_else(self):
		sending = secret_rule(sender_name="Muster Buchhaltung")
		queued = frappe.db.count("Email Queue")
		communications = frappe.db.count("Communication")
		document = invoice()
		store_pdf(document)
		self.run_scheduled()
		dispatch = self.dispatch_of(document)
		self.assertEqual(
			(dispatch.status, dispatch.target, dispatch.recipients), ("Sent", sending.target, [])
		)
		self.assertEqual((dispatch.sender_account, dispatch.attempts[-1].response), (ACCOUNT, "SMTP 250"))
		((sender, recipient, mail),) = self.delivered
		self.assertEqual((sender, recipient, mail["To"]), (SENDER, ADDRESS, ADDRESS))
		self.assertEqual(
			(mail["From"], mail["Subject"]), (f"Muster Buchhaltung <{SENDER}>", f"Invoice {document.name}")
		)
		self.assertEqual([part.get_content() for part in mail.iter_attachments()], [PDF])
		self.assertEqual(frappe.db.count("Email Queue"), queued)
		self.assertEqual(frappe.db.count("Communication"), communications)
		self.assert_no_trace()

	def test_no_ending_repeats_the_address_or_the_mail(self):
		secret_rule()
		for answer, status in (
			(smtp.Answer("Failed", "mail_refused", 550), "Failed"),
			(smtp.Answer("Unknown", "mail_no_answer"), "Unknown"),
			(RuntimeError(f"broke at {ADDRESS} and {ADDRESS.lower()}"), "Unknown"),
		):
			with self.subTest(answer=str(answer)):
				self.delivered.clear()
				self.answer = answer
				document = invoice()
				store_pdf(document)
				self.run_scheduled()
				dispatch = self.dispatch_of(document)
				self.assertEqual(dispatch.status, status)
				self.assertTrue(dispatch.error)
				self.run_scheduled()
				self.assertEqual(len(self.delivered), 1)
		self.assert_no_trace()

	def test_a_site_that_sends_no_mails_sends_none_here_either(self):
		secret_rule()
		document = invoice()
		store_pdf(document)
		with mock.patch.object(frappe, "are_emails_muted", return_value=True):
			self.run_scheduled()
		self.assertEqual((self.dispatch_of(document).status, self.delivered), ("Failed", []))

	def test_the_target_holds_one_address_and_nothing_of_another_channel(self):
		for values in (
			{"secret_address": ""},
			{"secret_address": "inbox"},
			{"secret_address": "a@example.com, b@example.com"},
			{"base_url": "https://archive.example.com"},
			{"channel": "http", "base_url": "https://archive.example.com"},
		):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				target(**values)
		made = target()
		made.update({"title": "Renamed"}).save(ignore_permissions=True)
		self.assertEqual(made.get_password("secret_address"), ADDRESS)

	def test_the_rule_needs_an_account_and_a_text_and_takes_no_copies(self):
		for values in ({"sender_account": None}, {"email_template": None}, {"bcc": "a@example.com"}):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				secret_rule(**values)

	def test_a_request_through_the_channel_names_no_recipient(self):
		made = target()
		with self.assertRaises(frappe.ValidationError):
			api.send(
				"Sales Invoice",
				invoice().name,
				channel="secret_email",
				target=made.name,
				recipients=["a@example.com"],
			)
