"""One dispatch per attachment on a real ERPNext site: every file attached to a submitted document goes out in a
dispatch of its own, attached before the submit or after it, a retry touches only the one that failed, a submit without
a file is seen, and the same file at two documents goes to a target once. The channel of the tests stands for a service
(tests/channels.py)."""

from unittest import mock

import frappe

from versandbote import api, desk, dispatching
from versandbote.core import fingerprint
from versandbote.tests import channels, helpers
from versandbote.tests.helpers import invoice
from versandbote.tests.pdfs import minimal_pdf
from versandbote.tests.test_once import OnceTestCase, once_rule, target

setUpModule, tearDownModule = helpers.site_guard()

FIRST, SECOND = minimal_pdf("An invented receipt"), minimal_pdf("Another invented receipt")


def attach(document, content: bytes, name: str = "receipt.pdf"):
	return frappe.get_doc(
		{
			"doctype": "File",
			"file_name": name,
			"content": content,
			"is_private": 1,
			"attached_to_doctype": document.doctype,
			"attached_to_name": document.name,
		}
	).insert(ignore_permissions=True)


def split_rule(**values):
	return once_rule(**{"attachment_source": "All Stored Attachments", "split_attachments": 1, **values})


class EachAttachmentTest(OnceTestCase):
	def dispatches(self, document) -> list:
		names = frappe.get_all(
			"Dispatch",
			filters={"document_type": document.doctype, "document_name": document.name},
			pluck="name",
			order_by="name asc",
		)
		return [frappe.get_doc("Dispatch", name) for name in names]

	def sent_digests(self) -> list[str]:
		return [message["attachments"][0]["sha256"] for message in channels.ONCE_CHANNEL.handed]

	def test_a_file_attached_before_and_one_attached_after_the_submit_each_get_a_dispatch(self):
		split_rule()
		document = invoice(submit=False)
		before = attach(document, FIRST)
		self.assertEqual(self.dispatches(document), [])
		document.submit()
		after = attach(document, SECOND, "second.pdf")
		self.run_scheduled()
		found = self.dispatches(document)
		self.assertEqual(
			[(row.file, row.status) for row in found], [(before.name, "Sent"), (after.name, "Sent")]
		)
		self.assertEqual([len(row.attachments) for row in found], [1, 1])
		self.assertEqual(self.sent_digests(), [fingerprint.digest(FIRST), fingerprint.digest(SECOND)])

	def test_an_upload_outlives_a_database_that_lacks_the_columns_of_the_rules(self):
		split_rule()
		document = invoice()
		get_all = frappe.get_all

		def without_the_column(doctype, *arguments, **values):
			"""What the database answers between the new code and the migration."""
			filters = values.get("filters")
			if isinstance(filters, dict) and "split_attachments" in filters:
				return frappe.db.sql("select no_such_column from `tabDispatch Rule`")
			return get_all(doctype, *arguments, **values)

		with mock.patch.object(dispatching.frappe, "get_all", side_effect=without_the_column):
			file = attach(document, FIRST)
		self.assertTrue(frappe.db.exists("File", file.name))
		self.assertEqual([row.file for row in self.dispatches(document)], [None])
		later = attach(document, SECOND, "second.pdf")
		self.assertIn(later.name, [row.file for row in self.dispatches(document)])

	def test_a_submit_without_a_file_waits_visibly_and_takes_the_file_that_comes(self):
		sending = split_rule(wait_hours=1)
		document = invoice()
		self.run_scheduled()
		(waiting,) = self.dispatches(document)
		self.assertEqual((waiting.status, waiting.file), ("Waiting", None))
		frappe.db.set_value("Dispatch", waiting.name, "waiting_since", "2026-03-02 08:00:00")
		dispatching.process(waiting.name)
		self.assertEqual(self.dispatches(document)[0].status, "Failed")
		file = attach(document, FIRST)
		self.run_scheduled()
		(taken,) = self.dispatches(document)
		self.assertEqual((taken.name, taken.file, taken.status), (waiting.name, file.name, "Sent"))
		self.assertEqual(taken.rule, sending.name)

	def test_a_file_that_came_without_an_event_is_taken_by_the_waiting_dispatch(self):
		split_rule()
		document = invoice()
		names = []
		for content, name in ((FIRST, "receipt.pdf"), (SECOND, "second.pdf")):
			file = frappe.get_doc(
				{"doctype": "File", "file_name": name, "content": content, "is_private": 1}
			).insert(ignore_permissions=True)
			frappe.db.set_value(
				"File",
				file.name,
				{"attached_to_doctype": document.doctype, "attached_to_name": document.name},
			)
			names.append(file.name)
		self.run_scheduled()
		self.assertEqual(sorted(row.file for row in self.dispatches(document)), sorted(names))
		self.assertEqual({row.status for row in self.dispatches(document)}, {"Sent"})

	def test_a_file_moved_to_a_submitted_document_gets_a_dispatch_and_one_saved_again_none(self):
		split_rule()
		document, draft = invoice(submit=False), invoice(submit=False)
		attach(document, FIRST)
		document.submit()
		moved = attach(draft, SECOND, "second.pdf")
		self.assertEqual(self.dispatches(draft), [])
		dispatching.on_file_updated(moved)
		self.assertEqual(len(self.dispatches(document)), 1)
		moved.attached_to_name = document.name
		moved.save(ignore_permissions=True)
		self.assertEqual([row.file for row in self.dispatches(document)][-1], moved.name)

	def test_only_the_failed_one_is_sent_again(self):
		split_rule()
		document = invoice(submit=False)
		attach(document, FIRST)
		attach(document, SECOND, "second.pdf")
		document.submit()
		channels.ONCE_CHANNEL.answer = {"status": "Failed", "error": "HTTP 503"}
		dispatching.process(self.scheduled.pop(0))
		channels.ONCE_CHANNEL.answer = {"status": "Sent"}
		self.run_scheduled()
		failed, sent = self.dispatches(document)
		self.assertEqual((failed.status, sent.status), ("Failed", "Sent"))
		channels.ONCE_CHANNEL.handed.clear()
		api.retry(failed.name)
		api.retry(sent.name)
		self.run_scheduled()
		self.assertEqual(self.sent_digests(), [fingerprint.digest(FIRST)])
		self.assertEqual({row.status for row in self.dispatches(document)}, {"Sent"})

	def test_the_same_file_twice_at_one_document_goes_out_once(self):
		split_rule()
		document = invoice(submit=False)
		attach(document, FIRST)
		attach(document, FIRST, "copy.pdf")
		document.submit()
		self.run_scheduled()
		self.assertEqual([row.status for row in self.dispatches(document)], ["Sent", "Not Sent"])
		self.assertEqual(len(channels.ONCE_CHANNEL.handed), 1)

	def test_the_same_file_at_two_documents_goes_to_a_target_that_takes_each_file_once_only_once(self):
		once = target(once_per_file=1).name
		split_rule(target=once)
		first, second = invoice(submit=False), invoice(submit=False)
		for document in (first, second):
			attach(document, FIRST)
			document.submit()
		channels.ONCE_CHANNEL.answer = {"status": "Failed", "error": "HTTP 503"}
		dispatching.process(self.scheduled.pop(0))
		channels.ONCE_CHANNEL.answer = {"status": "Unknown", "error": "no answer"}
		self.run_scheduled()
		(failed,), (unknown,) = self.dispatches(first), self.dispatches(second)
		self.assertEqual((failed.status, unknown.status), ("Failed", "Unknown"))
		api.retry(failed.name)
		self.run_scheduled()
		(ended,) = self.dispatches(first)
		self.assertEqual(ended.status, "Not Sent")
		self.assertIn(unknown.name, ended.attempts[-1].error)
		self.assertEqual(len(channels.ONCE_CHANNEL.handed), 2)
		channels.ONCE_CHANNEL.answer = {"status": "Sent"}
		again = api.send_again(ended.name, "the service lost it")
		self.run_scheduled()
		self.assertEqual(frappe.db.get_value("Dispatch", again.name, "status"), "Sent")

	def test_a_target_without_that_setting_takes_the_same_file_again(self):
		split_rule()
		for _copy in range(2):
			document = invoice(submit=False)
			attach(document, FIRST)
			document.submit()
		self.run_scheduled()
		self.assertEqual(len(channels.ONCE_CHANNEL.handed), 2)

	def test_a_document_that_was_cancelled_or_is_a_draft_takes_no_file(self):
		split_rule()
		document = invoice()
		document.cancel()
		attach(document, FIRST)
		attach(invoice(submit=False), FIRST)
		self.run_scheduled()
		self.assertEqual(channels.ONCE_CHANNEL.handed, [])

	def test_the_form_names_each_file_and_a_document_from_before_the_rule_is_sent_on_request(self):
		document = invoice()
		attach(document, FIRST)
		attach(document, SECOND, "second.pdf")
		sending = split_rule()
		(offered,) = desk.rules_for("Sales Invoice", document.name)
		self.assertIsNone(offered["dispatch"])
		api.send("Sales Invoice", document.name, rule=sending.name)
		self.run_scheduled()
		self.assertEqual({row.status for row in self.dispatches(document)}, {"Sent"})
		found = desk.rules_for("Sales Invoice", document.name)
		self.assertEqual([row["status"] for row in found], ["Sent", "Sent"])
		self.assertTrue(any("second" in row["title"] for row in found))
		before = len(channels.ONCE_CHANNEL.handed)
		self.assertTrue(api.send("Sales Invoice", document.name, rule=sending.name).name)
		self.run_scheduled()
		self.assertEqual(len(channels.ONCE_CHANNEL.handed), before)
