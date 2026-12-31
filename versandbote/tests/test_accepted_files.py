"""What a rule accepts to send, on a real ERPNext site: a file is judged by its content, one that does not fit fails
the dispatch by name and is not sent, and a photo goes out as a PDF only where the rule says so, beside the photo it was
made from. The channel of the tests stands for a service (tests/channels.py)."""

import frappe

from versandbote import api, dispatching
from versandbote.core import fingerprint
from versandbote.tests import channels, helpers
from versandbote.tests.helpers import PDF, invoice, store_pdf
from versandbote.tests.test_once import OnceTestCase, once_rule
from versandbote.tests.test_photos import photo

setUpModule, tearDownModule = helpers.site_guard()

STORED = {"attachment_source": "Stored File from Field", "attachment_field": helpers.STORED_FIELD}


class AcceptedFilesTest(OnceTestCase):
	def sent(self, content: bytes, file_name: str | None = None):
		document = invoice()
		store_pdf(document, content, file_name)
		self.run_scheduled()
		return self.dispatch_of(document)

	def test_a_file_that_fits_is_sent_and_one_that_does_not_is_named(self):
		once_rule(**STORED, accepted_types="PDF, TIFF")
		self.assertEqual(self.sent(PDF).status, "Sent")
		channels.ONCE_CHANNEL.handed.clear()
		dispatch = self.sent(b"no PDF, whatever it says", "receipt.txt")
		self.assertEqual((dispatch.status, channels.ONCE_CHANNEL.handed), ("Failed", []))
		self.assertIn("receipt", dispatch.error)
		self.assertIn("PDF, TIFF", dispatch.error)

	def test_a_file_over_the_limit_of_the_rule_is_not_sent(self):
		once_rule(**STORED, largest_file=1)
		dispatch = self.sent(PDF + b"\n" * 1024 * 1024)
		self.assertEqual((dispatch.status, channels.ONCE_CHANNEL.handed), ("Failed", []))

	def test_the_check_of_a_rule_says_it_before(self):
		sending = once_rule(**STORED, event="Manual", accepted_types="TIFF")
		document = invoice()
		store_pdf(document)
		self.assertEqual(
			api.check_rule(sending.name, "Sales Invoice", document.name), "file_type_not_accepted"
		)

	def test_a_photo_goes_out_as_a_pdf_only_where_the_rule_says_so(self):
		sending = once_rule(**STORED, accepted_types="PDF")
		taken = photo()
		self.assertEqual(self.sent(taken, "receipt.jpg").status, "Failed")
		sending.update({"photos_as_pdf": 1}).save(ignore_permissions=True)
		dispatch = self.sent(taken, "receipt.jpg")
		self.assertEqual(dispatch.status, "Sent")
		(attachment,) = dispatch.attachments
		self.assertEqual(attachment.source_sha256, fingerprint.digest(taken))
		self.assertNotEqual(attachment.sha256, attachment.source_sha256)
		made = frappe.get_doc("File", attachment.file)
		self.assertEqual((made.attached_to_doctype, made.attached_to_name), ("Dispatch", dispatch.name))
		self.assertEqual(fingerprint.digest(dispatching.file_content(made)), attachment.sha256)

	def test_a_text_file_goes_out_byte_for_byte(self):
		once_rule(**STORED)
		statement = b"\xef\xbb\xbfZahlung f\xfcr M\xe4rz"
		(attachment,) = self.sent(statement, "statement.txt").attachments
		self.assertEqual(
			(attachment.sha256, attachment.size), (fingerprint.digest(statement), len(statement))
		)
