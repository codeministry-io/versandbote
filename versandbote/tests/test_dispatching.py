"""Sending on a real ERPNext site: a submitted Sales Invoice goes to its contact with exactly its stored PDF, through
Frappe's e-mail queue and the chosen account; the submit never fails because of a sending, a rule sends a document
once also when a job runs twice or a failed sending is sent again, a sending waits for a stored file that is not there
yet, and the status of a dispatch follows the queue.

The jobs are not queued: the test captures what would be scheduled after the commit and runs it itself. Every name,
address and amount is invented; the dates are fixed."""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from versandbote import api, dispatching
from versandbote.core import fingerprint
from versandbote.tests import helpers
from versandbote.tests.helpers import ACCOUNT, CONTACT, PDF, invoice, rule, store_pdf
from versandbote.tests.pdfs import minimal_pdf

setUpModule, tearDownModule = helpers.site_guard()


def queue_of(dispatch) -> object:
	return frappe.get_doc("Email Queue", dispatch.reference_name)


def dispatches_of(document) -> list:
	return frappe.get_all(
		"Dispatch",
		filters={"document_type": document.doctype, "document_name": document.name},
		fields=["name", "rule", "status"],
		order_by="name asc",
	)


class DispatchTestCase(IntegrationTestCase):
	"""Captures the jobs a test schedules instead of queuing them."""

	def setUp(self):
		self.scheduled: list[dict] = []
		patcher = mock.patch("frappe.enqueue", side_effect=self.capture)
		patcher.start()
		self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def capture(self, method, **kwargs):
		if method == dispatching.JOB:
			self.scheduled.append(kwargs)

	def run_scheduled(self) -> None:
		while self.scheduled:
			dispatching.process(self.scheduled.pop(0)["dispatch"])


class SubmitTest(DispatchTestCase):
	def test_a_submitted_invoice_goes_to_its_contact_with_exactly_its_stored_pdf(self):
		sending = rule()
		document = invoice(submit=False)
		document.submit()
		store_pdf(document)
		(recorded,) = dispatches_of(document)
		self.assertEqual((recorded.rule, recorded.status), (sending.name, "Waiting"))
		self.assertEqual(
			self.scheduled, [{"queue": "short", "enqueue_after_commit": True, "dispatch": recorded.name}]
		)

		self.run_scheduled()
		dispatch = frappe.get_doc("Dispatch", recorded.name)
		self.assertEqual(dispatch.status, "Queued")
		self.assertEqual((dispatch.recipients, dispatch.bcc), (CONTACT, "archive@example.com"))
		self.assertEqual((dispatch.sender_account, dispatch.attempts), (ACCOUNT, 1))
		self.assertEqual(dispatch.subject, f"Invoice {document.name}")
		self.assertIn(f"invoice {document.name} of 1190.0", dispatch.message)
		self.assertEqual(dispatch.attachments, f"{fingerprint.digest(PDF)}  {document.name}.pdf")
		self.assertEqual(
			dispatch.content_hash,
			fingerprint.content_hash(dispatch.subject, dispatch.message, [fingerprint.digest(PDF)]),
		)
		queue = queue_of(dispatch)
		self.assertEqual((dispatch.reference_type, queue.status), ("Email Queue", "Not Sent"))
		self.assertEqual(
			(queue.email_account, queue.reference_doctype, queue.reference_name),
			(ACCOUNT, "Sales Invoice", document.name),
		)
		self.assertEqual(
			sorted(row.recipient for row in queue.recipients), sorted([CONTACT, "archive@example.com"])
		)
		(attachment,) = queue.attachments_list
		stored = frappe.get_doc(
			"File", {"attached_to_name": document.name, "attached_to_field": "invoice_pdf"}
		)
		self.assertEqual(attachment, {"fid": stored.name})
		self.assertIn(helpers.SENDER, queue.sender)

	def test_no_rule_no_dispatch_and_a_rule_that_does_not_hold_sends_nothing(self):
		document = invoice()
		self.assertEqual(dispatches_of(document), [])
		rule(condition="doc.grand_total > 1000000")
		rule(title="Other company", company=helpers.OTHER_COMPANY)
		rule(title="Disabled", disabled=1)
		self.assertEqual(dispatches_of(invoice()), [])

	def test_several_rules_of_a_document_type_each_send_once(self):
		first = rule()
		second = rule(
			title="Copy to the office",
			recipient_source="Fixed Addresses",
			recipients="office@example.com",
			bcc="",
		)
		document = invoice()
		store_pdf(document)
		self.assertEqual(
			sorted(row.rule for row in dispatches_of(document)), sorted([first.name, second.name])
		)
		self.run_scheduled()
		self.assertEqual({row.status for row in dispatches_of(document)}, {"Queued"})

	def test_a_rule_that_cannot_be_evaluated_never_fails_the_submit(self):
		rule(condition="doc.no_such_field.upper()")
		errors_before = set(frappe.get_all("Error Log", pluck="name"))
		document = invoice()
		self.assertEqual(frappe.db.get_value("Sales Invoice", document.name, "docstatus"), 1)
		self.assertEqual(dispatches_of(document), [])
		logged = (
			set(frappe.get_all("Error Log", filters={"method": "Versandbote"}, pluck="name")) - errors_before
		)
		self.assertEqual(len(logged), 1)
		frappe.delete_doc("Error Log", logged.pop(), ignore_permissions=True, force=True)

	def test_a_failed_sending_never_fails_the_submit_and_is_sent_once_when_sent_again(self):
		rule()
		frappe.db.set_value("Email Account", ACCOUNT, "enable_outgoing", 0)
		document = invoice()
		store_pdf(document)
		self.run_scheduled()
		self.assertEqual(frappe.db.get_value("Sales Invoice", document.name, "docstatus"), 1)
		(recorded,) = dispatches_of(document)
		failed = frappe.get_doc("Dispatch", recorded.name)
		self.assertEqual((failed.status, failed.attempts, failed.reference_name), ("Failed", 1, None))
		self.assertEqual(failed.error, "The e-mail account does not send e-mails.")
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": document.name}))

		frappe.db.set_value("Email Account", ACCOUNT, "enable_outgoing", 1)
		again = api.retry(failed.name)
		self.assertEqual(
			(again.name, again.status, again.attempts, again.error), (failed.name, "Queued", 2, None)
		)
		self.assertEqual(api.retry(failed.name).attempts, 2)
		dispatching.record_event(document, "Submit")
		dispatching.process(failed.name)
		self.assertEqual(len(dispatches_of(document)), 1)
		self.assertEqual(frappe.db.count("Email Queue", {"reference_name": document.name}), 1)

	def test_a_job_that_runs_twice_and_a_second_submit_event_send_nothing_twice(self):
		sending = rule()
		document = invoice()
		store_pdf(document)
		(job,) = self.scheduled
		self.run_scheduled()
		dispatching.process(job["dispatch"])
		self.assertEqual(dispatching.record_event(document, "Submit"), [])
		self.assertEqual(api.send("Sales Invoice", document.name, rule=sending.name).name, job["dispatch"])
		self.assertEqual(frappe.db.count("Email Queue", {"reference_name": document.name}), 1)
		self.assertEqual(len(dispatches_of(document)), 1)

	def test_a_sending_waits_for_the_stored_file_and_goes_once_it_is_attached(self):
		rule()
		document = invoice()
		self.run_scheduled()
		(recorded,) = dispatches_of(document)
		self.assertEqual(
			(recorded.status, frappe.db.get_value("Dispatch", recorded.name, "attempts")), ("Waiting", 0)
		)
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": document.name}))
		store_pdf(document)
		self.assertEqual([job["dispatch"] for job in self.scheduled], [recorded.name])
		self.run_scheduled()
		self.assertEqual(frappe.db.get_value("Dispatch", recorded.name, "status"), "Queued")

	def test_the_sweep_sends_what_waits_and_follows_the_queue_to_sent_and_to_failed(self):
		rule()
		sent, failed = invoice(), invoice()
		self.scheduled.clear()
		store_pdf(sent)
		store_pdf(failed)
		self.scheduled.clear()
		dispatching.sweep()
		(one,), (two,) = dispatches_of(sent), dispatches_of(failed)
		self.assertEqual({one.status, two.status}, {"Queued"})
		frappe.db.set_value(
			"Email Queue", frappe.db.get_value("Dispatch", one.name, "reference_name"), "status", "Sent"
		)
		frappe.db.set_value(
			"Email Queue",
			frappe.db.get_value("Dispatch", two.name, "reference_name"),
			{"status": "Error", "error": "Traceback\nsmtplib.SMTPRecipientsRefused: refused"},
		)
		dispatching.sweep()
		self.assertEqual(frappe.db.get_value("Dispatch", one.name, "status"), "Sent")
		self.assertTrue(frappe.db.get_value("Dispatch", one.name, "sent_on"))
		self.assertEqual(
			frappe.db.get_value("Dispatch", two.name, ["status", "error"]),
			("Failed", "smtplib.SMTPRecipientsRefused: refused"),
		)

	def test_a_sending_without_a_recipient_fails_with_its_reason(self):
		rule()
		document = invoice(contact=None)
		store_pdf(document)
		self.run_scheduled()
		(recorded,) = dispatches_of(document)
		self.assertEqual(
			frappe.db.get_value("Dispatch", recorded.name, ["status", "error"]),
			("Failed", "The document has no recipient for this sending."),
		)


class AttachmentsTest(DispatchTestCase):
	def test_a_print_format_is_rendered_once_and_kept_with_the_dispatch(self):
		content = minimal_pdf("Rendered")
		rendered = {"fname": "Sales Invoice.pdf", "fcontent": content}
		sending = rule(
			event="Manual",
			attachment_source="Print Format",
			print_format=helpers.PRINT_FORMAT,
			attachment_field=None,
		)
		document = invoice()
		with mock.patch("frappe.attach_print", return_value=rendered) as render:
			dispatch = api.send("Sales Invoice", document.name, rule=sending.name)
		render.assert_called_once()
		self.assertEqual(dispatch.status, "Queued")
		kept = frappe.get_doc("File", {"attached_to_doctype": "Dispatch", "attached_to_name": dispatch.name})
		self.assertEqual((kept.is_private, kept.get_content()), (1, b"%PDF-1.7 rendered"))
		self.assertEqual(
			dispatch.attachments, f"{fingerprint.digest(b'%PDF-1.7 rendered')}  {kept.file_name}"
		)

	def test_all_stored_attachments_and_fixed_recipients(self):
		sending = rule(
			event="Manual",
			attachment_source="All Stored Attachments",
			attachment_field=None,
			recipient_source="Fixed Addresses",
			recipients="one@example.com\ntwo@example.com",
		)
		document = invoice()
		first = store_pdf(document)
		second = store_pdf(document, minimal_pdf("A second invented file"))
		dispatch = api.send("Sales Invoice", document.name, rule=sending.name)
		self.assertEqual(dispatch.recipients, "one@example.com\ntwo@example.com")
		self.assertEqual(
			sorted(entry["fid"] for entry in queue_of(dispatch).attachments_list),
			sorted([first.name, second.name]),
		)

	def test_recipients_from_a_field_of_the_document(self):
		sending = rule(event="Manual", recipient_source="Document Field", recipient_field="contact_email")
		document = invoice(contact="field@example.com")
		store_pdf(document)
		self.assertEqual(
			api.send("Sales Invoice", document.name, rule=sending.name).recipients, "field@example.com"
		)


class ApiTest(DispatchTestCase):
	def test_a_sending_through_the_channel_is_a_new_dispatch_each_time(self):
		document = invoice()
		file = store_pdf(document)
		arguments = {
			"channel": "email",
			"recipients": ["someone@example.com"],
			"subject": "Your invoice",
			"message": "<p>Attached.</p>",
			"attachments": [file.name],
			"sender_account": helpers.OTHER_ACCOUNT,
		}
		first = api.send("Sales Invoice", document.name, **arguments)
		second = api.send("Sales Invoice", document.name, **arguments)
		self.assertNotEqual(first.name, second.name)
		self.assertEqual((first.status, first.rule, first.rule_key), ("Queued", None, None))
		self.assertEqual(queue_of(first).email_account, helpers.OTHER_ACCOUNT)
		self.assertEqual(first.attachments, f"{fingerprint.digest(PDF)}  {file.file_name}")

	def test_a_sending_through_the_channel_takes_the_contact_without_recipients(self):
		document = invoice()
		dispatch = api.send(
			"Sales Invoice",
			document.name,
			channel="email",
			subject="Hello",
			message="",
			sender_account=ACCOUNT,
		)
		self.assertEqual(dispatch.recipients, CONTACT)

	def test_requests_that_cannot_be_sent_are_refused(self):
		document = invoice(contact=None)
		other = invoice()
		foreign = store_pdf(other)
		sending = rule(event="Manual")
		for arguments, error in (
			({}, frappe.ValidationError),
			({"rule": sending.name, "channel": "email"}, frappe.ValidationError),
			({"rule": sending.name, "subject": "x"}, frappe.ValidationError),
			({"channel": "letter_post", "recipients": ["a@example.com"]}, frappe.DoesNotExistError),
			({"channel": "email", "subject": "x"}, frappe.ValidationError),
			(
				{"channel": "email", "recipients": ["a@example.com"], "attachments": [foreign.name]},
				frappe.ValidationError,
			),
			({"rule": "no such rule"}, frappe.DoesNotExistError),
		):
			with self.subTest(arguments=arguments), self.assertRaises(error):
				api.send("Sales Invoice", document.name, **arguments)
		with self.assertRaises(frappe.DoesNotExistError):
			api.send("Sales Invoice", "no such invoice", channel="email")

	def test_a_rule_that_does_not_apply_or_is_disabled_is_refused(self):
		document = invoice()
		for values in ({"condition": "doc.grand_total > 1000000"}, {"disabled": 1}):
			sending = rule(event="Manual", **values)
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				api.send("Sales Invoice", document.name, rule=sending.name)

	def test_the_person_needs_the_right_to_e_mail_the_document(self):
		document = invoice()
		email = helpers.make_user("versandbote-reader@example.com", ["Projects User"])
		with helpers.as_user(email), self.assertRaises(frappe.PermissionError):
			api.send("Sales Invoice", document.name, channel="email", recipients=["a@example.com"])


class DispatchRecordTest(DispatchTestCase):
	def test_nobody_writes_or_deletes_a_dispatch(self):
		document = invoice()
		dispatch = api.send(
			"Sales Invoice", document.name, channel="email", subject="x", message="", sender_account=ACCOUNT
		)
		dispatch = frappe.get_doc("Dispatch", dispatch.name)
		dispatch.subject = "changed"
		with self.assertRaises(frappe.PermissionError):
			dispatch.save(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("Dispatch", dispatch.name, ignore_permissions=True)


class RuleTest(DispatchTestCase):
	def test_saving_refuses_a_rule_that_cannot_send(self):
		for values in (
			{"document_type": "Customer", "attachment_source": "None"},
			{"channel": "letter_post"},
			{"attachment_field": "customer_name"},
			{"sender_account": None},
			{"condition": "doc.is_return ="},
		):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				rule(**values)
