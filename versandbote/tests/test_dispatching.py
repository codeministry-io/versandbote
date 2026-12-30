"""Sending on a real ERPNext site: a submitted Sales Invoice goes to its contact with exactly its stored PDF, through
Frappe's e-mail queue, the chosen account and a Communication on the invoice; the final MIME message has exactly that
one attachment. The submit never fails because of a sending; a rule sends a document once, also when a job runs twice
or a failed sending is sent again; every hand-over checks the rule and the document again; a failed recipient is sent
again alone; an entry of the queue that vanished makes the dispatch Unknown; a document is sent again on request only
with a reason; and the texts escape the values of the document and stop at a value it does not have.

Most tests capture what would be scheduled after the commit and run it themselves; one test lets the real enqueue run
and shows that the job reaches the queue only with the commit. Every name, address and amount is invented; the dates
are fixed."""

import email
import os
from unittest import mock

import frappe
from frappe.email.doctype.email_queue.email_queue import SendMailContext
from frappe.tests import IntegrationTestCase
from frappe.utils.background_jobs import get_queue

from versandbote import api, dispatching, install
from versandbote.core import fingerprint
from versandbote.tests import helpers
from versandbote.tests.helpers import ACCOUNT, CONTACT, PDF, invoice, rule, store_pdf
from versandbote.tests.pdfs import minimal_pdf

setUpModule, tearDownModule = helpers.site_guard()


def dispatches_of(document) -> list:
	return frappe.get_all(
		"Dispatch",
		filters={"document_type": document.doctype, "document_name": document.name},
		fields=["name", "rule", "status"],
		order_by="name asc",
	)


def queue_of(dispatch) -> object:
	return frappe.get_doc("Email Queue", dispatch.attempts[-1].reference_name)


def attachments_of_the_mime_message(queue, recipient: str) -> list[str]:
	"""The file names of the attachments of the message Frappe builds for a recipient of an entry of the queue."""
	built = SendMailContext(queue).build_message(recipient)
	message = email.message_from_bytes(built)
	return [part.get_filename() for part in message.walk() if part.get_content_disposition() == "attachment"]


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
		sending = rule(cc="office@example.com", sender_name="Muster Buchhaltung")
		document = invoice(submit=False)
		document.submit()
		(recorded,) = dispatches_of(document)
		self.assertEqual((recorded.rule, recorded.status), (sending.name, "Waiting"))
		self.assertEqual(
			self.scheduled, [{"queue": "short", "enqueue_after_commit": True, "dispatch": recorded.name}]
		)
		stored = store_pdf(document)
		self.run_scheduled()

		dispatch = frappe.get_doc("Dispatch", recorded.name)
		self.assertEqual(
			(dispatch.status, dispatch.origin, dispatch.sender_account), ("Queued", "Rule", ACCOUNT)
		)
		self.assertEqual(
			[(row.kind, row.address, row.status) for row in dispatch.recipients],
			[
				("To", CONTACT, "Queued"),
				("CC", "office@example.com", "Queued"),
				("BCC", "archive@example.com", "Queued"),
			],
		)
		self.assertEqual(dispatch.subject, f"Invoice {document.name}")
		self.assertIn(f"invoice {document.name} of", dispatch.message)
		(attachment,) = dispatch.attachments
		self.assertEqual(
			(attachment.file, attachment.sha256, attachment.size),
			(stored.name, fingerprint.digest(PDF), len(PDF)),
		)
		self.assertEqual(
			dispatch.content_hash,
			fingerprint.content_hash(dispatch.subject, dispatch.message, [fingerprint.digest(PDF)]),
		)
		(attempt,) = dispatch.attempts
		self.assertEqual((attempt.status, attempt.reference_type), ("Queued", "Email Queue"))
		queue = queue_of(dispatch)
		self.assertEqual(
			(queue.email_account, queue.reference_name, queue.message),
			(ACCOUNT, document.name, queue.message),
		)
		self.assertIn("Muster Buchhaltung", queue.sender)
		self.assertEqual(queue.attachments_list, [{"fid": stored.name}])
		self.assertEqual(attachments_of_the_mime_message(queue, CONTACT), [stored.file_name])
		communication = frappe.get_doc("Communication", dispatch.communication)
		self.assertEqual(
			(communication.reference_doctype, communication.reference_name, queue.communication),
			("Sales Invoice", document.name, communication.name),
		)

	def test_no_rule_no_dispatch_and_a_rule_that_does_not_hold_sends_nothing(self):
		document = invoice()
		self.assertEqual(dispatches_of(document), [])
		rule(condition="doc.grand_total > 1000000")
		rule(title="Other company", company=helpers.OTHER_COMPANY)
		rule(title="Disabled", disabled=1)
		self.assertEqual(dispatches_of(invoice()), [])

	def test_the_condition_reads_a_copy_of_the_values_that_changes_nothing(self):
		document = invoice()
		values = dispatching.values_of(document)
		values["remarks"] = "changed"
		values["items"][0]["qty"] = 99
		self.assertNotEqual(document.remarks, "changed")
		self.assertEqual(document.items[0].qty, 1)
		self.assertEqual(values.customer, helpers.CUSTOMER)
		rule(condition="doc.customer == 'no such customer'")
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
		self.assertEqual((failed.status, len(failed.attempts)), ("Failed", 1))
		self.assertEqual(failed.error, "The e-mail account does not send e-mails.")
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": document.name}))

		frappe.db.set_value("Email Account", ACCOUNT, "enable_outgoing", 1)
		again = api.retry(failed.name)
		self.assertEqual((again.name, again.status, again.error), (failed.name, "Queued", None))
		self.assertEqual([attempt.status for attempt in again.attempts], ["Failed", "Queued"])
		first, second = again.attempts
		self.assertEqual((first.subject, first.recipients.splitlines()[0]), (again.subject, f"To: {CONTACT}"))
		self.assertEqual(first.attachments, second.attachments)
		self.assertEqual(len(api.retry(failed.name).attempts), 2)
		dispatching.record_event(document, "Submit")
		dispatching.process(failed.name)
		self.assertEqual(len(dispatches_of(document)), 1)
		self.assertEqual(frappe.db.count("Email Queue", {"reference_name": document.name}), 1)

	def test_the_submit_takes_no_lock_on_the_rule(self):
		rule()
		with mock.patch.object(dispatching, "lock_rule") as lock:
			document = invoice()
		self.assertEqual(len(dispatches_of(document)), 1)
		lock.assert_not_called()

	def test_a_job_that_runs_twice_and_a_second_submit_event_send_nothing_twice(self):
		sending = rule()
		document = invoice()
		store_pdf(document)
		job = self.scheduled[0]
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
		self.assertEqual(recorded.status, "Waiting")
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": document.name}))
		store_pdf(document)
		self.assertEqual([job["dispatch"] for job in self.scheduled], [recorded.name])
		self.run_scheduled()
		self.assertEqual(frappe.db.get_value("Dispatch", recorded.name, "status"), "Queued")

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


class AfterCommitTest(IntegrationTestCase):
	"""The real enqueue: until the commit of the submit nothing is queued; the commit queues the job."""

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_the_job_reaches_the_queue_only_with_the_commit(self):
		rule()
		document = invoice()
		(recorded,) = dispatches_of(document)
		short = get_queue("short")

		def jobs() -> list:
			return [
				job
				for job in short.jobs
				if job.kwargs.get("method") == dispatching.JOB
				and job.kwargs.get("kwargs", {}).get("dispatch") == recorded.name
			]

		self.assertEqual(jobs(), [])
		frappe.db.after_commit.run()
		(job,) = jobs()
		job.delete()


class RecheckTest(DispatchTestCase):
	"""Every hand-over checks the rule and the document again."""

	def test_a_rule_disabled_while_its_dispatches_wait_sends_nothing(self):
		sending = rule()
		document = invoice()
		store_pdf(document)
		frappe.db.set_value("Dispatch Rule", sending.name, "disabled", 1)
		self.run_scheduled()
		(recorded,) = dispatches_of(document)
		self.assertEqual(
			frappe.db.get_value("Dispatch", recorded.name, ["status", "error"]),
			("Not Sent", "The rule is disabled."),
		)
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": document.name}))

	def test_an_invoice_cancelled_while_its_dispatch_waits_is_not_sent(self):
		rule()
		document = invoice()
		store_pdf(document)
		frappe.get_doc("Sales Invoice", document.name).cancel()
		self.run_scheduled()
		(recorded,) = dispatches_of(document)
		self.assertEqual(
			frappe.db.get_value("Dispatch", recorded.name, ["status", "error"]),
			("Not Sent", "The document is cancelled."),
		)

	def test_a_failed_dispatch_of_a_cancelled_invoice_is_not_sent_again(self):
		rule()
		frappe.db.set_value("Email Account", ACCOUNT, "enable_outgoing", 0)
		document = invoice()
		store_pdf(document)
		self.run_scheduled()
		(recorded,) = dispatches_of(document)
		frappe.db.set_value("Email Account", ACCOUNT, "enable_outgoing", 1)
		frappe.get_doc("Sales Invoice", document.name).cancel()
		again = api.retry(recorded.name)
		self.assertEqual((again.status, again.error), ("Not Sent", "The document is cancelled."))
		self.assertEqual([attempt.status for attempt in again.attempts], ["Failed", "Not Sent"])
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": document.name}))

	def test_a_draft_or_cancelled_document_is_refused(self):
		sending = rule(event="Manual")
		draft = invoice(submit=False)
		with self.assertRaises(frappe.ValidationError):
			api.send("Sales Invoice", draft.name, rule=sending.name)
		with self.assertRaises(frappe.ValidationError):
			api.send("Sales Invoice", draft.name, channel="email", subject="x", sender_account=ACCOUNT)


class FollowTest(DispatchTestCase):
	def queued(self, **values):
		rule(**values)
		document = invoice()
		store_pdf(document)
		self.run_scheduled()
		(recorded,) = dispatches_of(document)
		return frappe.get_doc("Dispatch", recorded.name)

	def test_the_sweep_follows_the_queue_to_sent(self):
		dispatch = self.queued()
		frappe.db.set_value("Email Queue", dispatch.attempts[-1].reference_name, "status", "Sent")
		dispatching.follow(dispatch.name)
		dispatch.reload()
		self.assertEqual(dispatch.status, "Sent")
		self.assertTrue(dispatch.sent_on)
		self.assertEqual({row.status for row in dispatch.recipients}, {"Sent"})

	def test_a_failed_recipient_alone_is_sent_again(self):
		dispatch = self.queued(bcc="")
		queue = dispatch.attempts[-1].reference_name
		frappe.db.set_value(
			"Email Queue",
			queue,
			{"status": "Error", "error": "Traceback\nsmtplib.SMTPRecipientsRefused: refused"},
		)
		frappe.db.set_value(
			"Email Queue Recipient", {"parent": queue, "recipient": CONTACT}, "status", "Not Sent"
		)
		dispatching.follow(dispatch.name)
		dispatch.reload()
		self.assertEqual(
			(dispatch.status, dispatch.error), ("Failed", "smtplib.SMTPRecipientsRefused: refused")
		)
		api.retry(dispatch.name)
		dispatch.reload()
		self.assertEqual([attempt.status for attempt in dispatch.attempts], ["Failed", "Queued"])
		second = frappe.get_doc("Email Queue", dispatch.attempts[-1].reference_name)
		self.assertEqual([row.recipient for row in second.recipients], [CONTACT])

	def test_a_partly_sent_mail_retries_only_the_recipient_that_failed(self):
		dispatch = self.queued(cc="office@example.com", bcc="")
		queue = dispatch.attempts[-1].reference_name
		frappe.db.set_value("Email Queue", queue, {"status": "Error", "error": "refused"})
		frappe.db.set_value(
			"Email Queue Recipient", {"parent": queue, "recipient": CONTACT}, "status", "Sent"
		)
		frappe.db.set_value(
			"Email Queue Recipient",
			{"parent": queue, "recipient": "office@example.com"},
			"status",
			"Not Sent",
		)
		dispatching.follow(dispatch.name)
		dispatch.reload()
		self.assertEqual(
			{row.address: row.status for row in dispatch.recipients},
			{CONTACT: "Sent", "office@example.com": "Failed"},
		)
		api.retry(dispatch.name)
		dispatch.reload()
		second = frappe.get_doc("Email Queue", dispatch.attempts[-1].reference_name)
		self.assertEqual([row.recipient for row in second.recipients], ["office@example.com"])

	def test_an_unsubscribed_recipient_fails_the_dispatch_and_is_never_reported_sent(self):
		frappe.get_doc(
			{"doctype": "Email Unsubscribe", "email": "office@example.com", "global_unsubscribe": 1}
		).insert(ignore_permissions=True)
		dispatch = self.queued(cc="office@example.com", bcc="")
		self.assertEqual(
			{row.address: row.status for row in dispatch.recipients},
			{CONTACT: "Queued", "office@example.com": "Failed"},
		)
		queue = frappe.get_doc("Email Queue", dispatch.attempts[-1].reference_name)
		self.assertEqual([row.recipient for row in queue.recipients], [CONTACT])
		frappe.db.set_value("Email Queue", queue.name, "status", "Sent")
		dispatching.follow(dispatch.name)
		dispatch.reload()
		self.assertEqual(dispatch.status, "Failed")
		self.assertIn("unsubscribed", dispatch.error)
		self.assertEqual(
			{row.address: row.status for row in dispatch.recipients},
			{CONTACT: "Sent", "office@example.com": "Failed"},
		)

	def test_a_queue_entry_that_vanished_makes_the_dispatch_unknown_and_not_sent_again(self):
		dispatch = self.queued()
		frappe.db.delete("Email Queue", dispatch.attempts[-1].reference_name)
		dispatching.follow(dispatch.name)
		dispatch.reload()
		self.assertEqual(dispatch.status, "Unknown")
		self.assertEqual(api.retry(dispatch.name).status, "Unknown")

	def test_the_sweep_goes_on_after_a_dispatch_that_fails(self):
		dispatch = self.queued()
		with (
			mock.patch.object(dispatching, "follow", side_effect=[RuntimeError("conflict")]),
			mock.patch.object(frappe.db, "commit"),
			mock.patch.object(frappe.db, "rollback"),
		):
			dispatching._each_on_its_own([dispatch.name], dispatching.follow)
		logged = frappe.get_all(
			"Error Log", filters={"method": "Versandbote", "reference_name": dispatch.name}, pluck="name"
		)
		self.assertEqual(len(logged), 1)
		frappe.delete_doc("Error Log", logged[0], ignore_permissions=True, force=True)


class SendAgainTest(DispatchTestCase):
	def test_a_sent_document_is_sent_again_on_request_with_its_reason(self):
		sending = rule(event="Manual")
		document = invoice()
		store_pdf(document)
		first = api.send("Sales Invoice", document.name, rule=sending.name)
		with self.assertRaises(frappe.ValidationError):
			api.send_again(first.name, "The customer asks for the invoice again.")
		frappe.db.set_value("Dispatch", first.name, "status", "Sent")
		with self.assertRaises(frappe.ValidationError):
			api.send_again(first.name, " ")
		again = api.send_again(first.name, "The customer asks for the invoice again.")
		self.assertEqual(
			(again.origin, again.previous, again.rule, again.rule_key, again.status),
			("Send Again", first.name, sending.name, None, "Queued"),
		)
		self.assertEqual(frappe.db.count("Email Queue", {"reference_name": document.name}), 2)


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
		self.assertEqual((kept.is_private, kept.get_content()), (1, content))
		self.assertEqual(dispatch.attachments[0].sha256, fingerprint.digest(content))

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
		self.assertEqual(
			[row.address for row in dispatch.recipients if row.kind == "To"],
			["one@example.com", "two@example.com"],
		)
		self.assertEqual(
			sorted(entry["fid"] for entry in queue_of(dispatch).attachments_list),
			sorted([first.name, second.name]),
		)

	def test_recipients_from_a_field_of_the_document(self):
		sending = rule(event="Manual", recipient_source="Document Field", recipient_field="contact_email")
		document = invoice(contact="field@example.com")
		store_pdf(document)
		dispatch = api.send("Sales Invoice", document.name, rule=sending.name)
		self.assertEqual(dispatch.recipients[0].address, "field@example.com")


class TextsTest(DispatchTestCase):
	def test_values_are_escaped_and_the_text_is_kept_as_handed_over(self):
		sending = rule(event="Manual", message="<p>{{ doc.remarks }}</p>")
		document = invoice()
		frappe.db.set_value("Sales Invoice", document.name, "remarks", "Muster & <Söhne>")
		store_pdf(document)
		dispatch = api.send("Sales Invoice", document.name, rule=sending.name)
		self.assertEqual(dispatch.message, "<p>Muster &amp; &lt;Söhne&gt;</p>")
		self.assertEqual(
			frappe.db.get_value("Dispatch", dispatch.name, "message"), "<p>Muster &amp; &lt;Söhne&gt;</p>"
		)
		self.assertEqual(queue_of(dispatch).reference_name, document.name)

	def test_an_empty_value_fails_the_dispatch_unless_the_text_gives_a_default(self):
		empty = rule(event="Manual", message="<p>Dear {{ doc.contact_display }},</p>")
		document = invoice()
		store_pdf(document)
		failed = api.send("Sales Invoice", document.name, rule=empty.name)
		self.assertEqual(failed.status, "Failed")
		self.assertIn("empty", failed.error)
		handled = rule(
			title="Handled",
			event="Manual",
			message="<p>Dear {{ doc.contact_display | default('Sir or Madam', true) }},</p>",
		)
		self.assertEqual(
			api.send("Sales Invoice", document.name, rule=handled.name).message, "<p>Dear Sir or Madam,</p>"
		)

	def test_a_value_the_document_does_not_have_fails_the_dispatch(self):
		sending = rule(event="Manual", message="<p>{{ doc.no_such_field }}</p>")
		document = invoice()
		store_pdf(document)
		dispatch = api.send("Sales Invoice", document.name, rule=sending.name)
		self.assertEqual(dispatch.status, "Failed")
		self.assertIn("no_such_field", dispatch.error)
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": document.name}))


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
		self.assertEqual(
			(first.status, first.rule, first.rule_key, first.origin), ("Queued", None, None, "Request")
		)
		self.assertEqual(queue_of(first).email_account, helpers.OTHER_ACCOUNT)
		self.assertEqual(first.attachments[0].sha256, fingerprint.digest(PDF))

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
		self.assertEqual(dispatch.recipients[0].address, CONTACT)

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
		email_user = helpers.make_user("versandbote-reader@example.com", ["Projects User"])
		with helpers.as_user(email_user), self.assertRaises(frappe.PermissionError):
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

	def test_a_dry_run_of_the_removal_deletes_nothing(self):
		document = invoice()
		dispatch = api.send(
			"Sales Invoice", document.name, channel="email", subject="x", message="", sender_account=ACCOUNT
		)
		kept = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "kept.pdf",
				"content": minimal_pdf("Kept"),
				"is_private": 1,
				"attached_to_doctype": "Dispatch",
				"attached_to_name": dispatch.name,
			}
		).insert(ignore_permissions=True)
		path = kept.get_full_path()
		frappe.db.savepoint("before_removal")
		with mock.patch.dict(frappe.conf, {install.REMOVE_DISPATCHES: 1}):
			install.before_uninstall()
		self.assertFalse(frappe.db.exists("File", kept.name))
		frappe.db.rollback(save_point="before_removal")
		self.assertTrue(frappe.db.exists("File", kept.name))
		self.assertTrue(os.path.exists(path))
		os.remove(path)

	def test_removing_the_app_is_refused_while_dispatches_exist(self):
		document = invoice()
		api.send(
			"Sales Invoice", document.name, channel="email", subject="x", message="", sender_account=ACCOUNT
		)
		with (
			mock.patch.dict(frappe.conf, {install.REMOVE_DISPATCHES: 0}),
			self.assertRaises(frappe.ValidationError),
		):
			install.before_uninstall()


class RuleTest(DispatchTestCase):
	def test_saving_refuses_a_rule_that_cannot_send(self):
		for values in (
			{"document_type": "Customer", "attachment_source": "None"},
			{"channel": "letter_post"},
			{"attachment_field": "customer_name"},
			{"sender_account": None},
			{"condition": "doc.is_return ="},
			{"message": "{% if %}"},
		):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				rule(**values)

	def test_a_rule_takes_only_an_e_mail_template_in_html_mode_for_its_document_type(self):
		helpers.template("Versandbote Rich Text", use_html=0, response="<p>{{ doc.name }}</p>")
		helpers.template("Versandbote Orders", reference_doctype="Sales Order")
		for name in ("Versandbote Rich Text", "Versandbote Orders"):
			with self.subTest(template=name), self.assertRaises(frappe.ValidationError):
				rule(email_template=name)

	def test_a_template_switched_back_to_the_rich_text_editor_fails_the_dispatch(self):
		sending = rule(event="Manual")
		document = invoice()
		store_pdf(document)
		frappe.db.set_value("Email Template", helpers.TEMPLATE, "use_html", 0)
		dispatch = api.send("Sales Invoice", document.name, rule=sending.name)
		self.assertEqual(dispatch.status, "Failed")
		self.assertIn("no longer uses HTML", dispatch.error)

	def test_the_dispatch_keeps_the_template_it_was_written_from(self):
		sending = rule(event="Manual")
		document = invoice()
		store_pdf(document)
		self.assertEqual(
			api.send("Sales Invoice", document.name, rule=sending.name).email_template, helpers.TEMPLATE
		)

	def test_saving_warns_about_another_rule_that_can_send_the_same_document(self):
		rule(title="First")
		frappe.clear_messages()
		rule(title="Second")
		self.assertIn("First", " ".join(str(message) for message in frappe.get_message_log()))

	def test_only_a_system_manager_writes_the_condition(self):
		manager = helpers.make_user("versandbote-rules@example.com", ["Versandbote Manager"])
		made = rule(title="By the manager")
		with helpers.as_user(manager):
			edited = frappe.get_doc("Dispatch Rule", made.name)
			edited.condition = "doc.grand_total > 0"
			edited.save()
		self.assertFalse(frappe.db.get_value("Dispatch Rule", made.name, "condition"))
