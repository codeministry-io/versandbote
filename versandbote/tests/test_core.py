"""The parts of a dispatch without Frappe: addresses as a person types them, what a dispatch keeps of what it sent,
the key that lets a rule send a document once, and how the status of Frappe's e-mail queue becomes the status of a
dispatch."""

import hashlib
import subprocess
import tempfile
from pathlib import Path
from unittest import TestCase

from versandbote.core import fingerprint, status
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
	def test_writes_each_attachment_as_sha256sum_writes_it(self):
		"""A downloaded attachment can be checked against the record with sha256sum --check."""
		content = b"%PDF-1.7 invented invoice"
		with tempfile.TemporaryDirectory() as folder:
			(Path(folder) / "RE-0001.pdf").write_bytes(content)
			record = fingerprint.attachment_lines([(fingerprint.digest(content), "RE-0001.pdf")]) + "\n"
			(Path(folder) / "record.sha256").write_text(record, encoding="utf-8")
			checked = subprocess.run(
				["sha256sum", "--check", "record.sha256"],  # noqa: S607
				cwd=folder,
				capture_output=True,
				text=True,
				check=False,
			)
		self.assertEqual((checked.returncode, checked.stdout.strip()), (0, "RE-0001.pdf: OK"))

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
		self.assertEqual(status.from_email_queue("Sent"), {"status": status.SENT})
		for queued in ("Not Sent", "Sending", "Partially Sent"):
			with self.subTest(queue=queued):
				self.assertEqual(status.from_email_queue(queued), {"status": status.QUEUED})

	def test_an_error_keeps_the_last_line_that_says_something(self):
		traceback = "Traceback (most recent call last):\n  File x\nsmtplib.SMTPRecipientsRefused: refused\n\n"
		self.assertEqual(
			status.from_email_queue("Error", traceback),
			{"status": status.FAILED, "error": "smtplib.SMTPRecipientsRefused: refused"},
		)
		self.assertEqual(status.from_email_queue("Error", None), {"status": status.FAILED, "error": "Error"})
		self.assertEqual(len(status.short_error("x" * 2000)), status.LONGEST_ERROR)
		self.assertEqual(status.short_error(None), "")

	def test_a_queue_entry_that_is_gone_fails_the_dispatch(self):
		self.assertEqual(status.from_email_queue(None), {"status": status.FAILED, "error": status.QUEUE_GONE})

	def test_the_statuses_of_a_dispatch(self):
		self.assertEqual(status.STATUSES, ("Waiting", "Queued", "Sent", "Failed"))
