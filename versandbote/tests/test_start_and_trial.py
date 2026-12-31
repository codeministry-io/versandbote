"""How a rule begins, on a real ERPNext site: on the insert of a document that cannot be submitted, from a date on, in a
test mode that records what would go out and sends nothing, and beside a system that sent some documents already. The
channel of the tests stands for a service (tests/channels.py)."""

from unittest import mock

import frappe

from versandbote import api, desk, dispatching
from versandbote.core import fingerprint
from versandbote.tests import channels, helpers
from versandbote.tests.helpers import PDF, as_user, invoice, make_user, store_pdf
from versandbote.tests.test_each_attachment import FIRST, attach, split_rule
from versandbote.tests.test_once import OnceTestCase, once_rule, target

setUpModule, tearDownModule = helpers.site_guard()

STORED = {"attachment_source": "Stored File from Field", "attachment_field": helpers.STORED_FIELD}
READER = "versandbote-accounts@example.com"


def note(title: str = "Versandbote statement"):
	return frappe.get_doc({"doctype": "Note", "title": title, "public": 1}).insert(ignore_permissions=True)


class InsertTest(OnceTestCase):
	def note_rule(self, **values):
		return split_rule(document_type="Note", event="Insert", company=None, **values)

	def test_a_document_that_cannot_be_submitted_is_sent_once_its_file_is_there(self):
		self.note_rule()
		document = note()
		self.run_scheduled()
		self.assertEqual(self.dispatch_of(document).status, "Waiting")
		attach(document, FIRST)
		self.run_scheduled()
		dispatch = self.dispatch_of(document)
		self.assertEqual(
			(dispatch.status, dispatch.attachments[0].sha256), ("Sent", fingerprint.digest(FIRST))
		)

	def test_an_insert_without_a_rule_asks_for_none_and_a_broken_rule_stops_none(self):
		dispatching.forget_insert_rules()
		note("Versandbote first")
		with mock.patch.object(dispatching, "record_event") as recorded:
			note("Versandbote second")
		recorded.assert_not_called()
		self.note_rule(condition="doc.no_such_value > 1")
		with mock.patch.object(dispatching.frappe, "log_error") as logged:
			document = note("Versandbote third")
		logged.assert_called_once()
		self.assertTrue(frappe.db.exists("Note", document.name))

	def test_a_disabled_rule_and_one_of_a_document_that_can_be_submitted(self):
		self.note_rule(disabled=1)
		note()
		self.assertEqual(self.scheduled, [])
		with self.assertRaises(frappe.ValidationError):
			once_rule(event="Insert")


class StartTest(OnceTestCase):
	def test_a_document_from_before_the_start_is_not_sent_neither_by_its_submit_nor_by_a_late_file(self):
		sending = split_rule(start_on="2026-03-03")
		document = invoice(submit=False)
		attach(document, FIRST)
		document.submit()
		attach(document, PDF, "late.pdf")
		self.assertEqual(self.scheduled, [])
		self.assertEqual(
			api.check_rule(split_rule(start_on="2026-03-03").name, "Sales Invoice"), "rule_sends_by_itself"
		)
		with self.assertRaises(frappe.ValidationError) as raised:
			api.send("Sales Invoice", document.name, rule=sending.name)
		self.assertEqual(raised.exception.code, "document_before_start")
		self.assertEqual(desk.rules_for("Sales Invoice", document.name), [])

	def test_a_document_of_the_first_day_is_sent_and_the_date_may_be_that_of_its_creation(self):
		once_rule(start_on="2026-03-02")
		document = invoice()
		self.run_scheduled()
		self.assertEqual(self.dispatch_of(document).status, "Sent")
		once_rule(title="By creation", start_on="2026-03-03", date_field="creation")
		self.scheduled.clear()
		document = invoice()
		self.assertEqual(len(self.scheduled), 2)
		with self.assertRaises(frappe.ValidationError):
			once_rule(title="No date", start_on="2026-03-03", date_field="customer")


class TrialTest(OnceTestCase):
	def test_the_test_mode_records_what_would_go_out_and_sends_nothing(self):
		sending = once_rule(**STORED, test_mode=1)
		document = invoice()
		store_pdf(document)
		self.run_scheduled()
		dispatch = self.dispatch_of(document)
		self.assertEqual((dispatch.status, dispatch.test_mode), ("Not Sent", 1))
		self.assertEqual(dispatch.attachments[0].sha256, fingerprint.digest(PDF))
		self.assertEqual((dispatch.subject, dispatch.attempts[-1].status), (document.get_title(), "Not Sent"))
		self.assertEqual(channels.ONCE_CHANNEL.handed, [])
		sending.update({"test_mode": 0}).save(ignore_permissions=True)
		self.assertNotIn(dispatch.name, dispatching.waiting_to_hand_over())
		api.send("Sales Invoice", document.name, rule=sending.name)
		self.run_scheduled()
		self.assertEqual(len(channels.ONCE_CHANNEL.handed), 1)

	def test_the_test_mode_shows_what_would_stand_in_the_way(self):
		once_rule(**STORED, test_mode=1, accepted_types="TIFF")
		document = invoice()
		store_pdf(document)
		self.run_scheduled()
		self.assertEqual(self.dispatch_of(document).status, "Failed")

	def test_the_e_mail_channel_queues_nothing_in_the_test_mode(self):
		helpers.rule(**STORED, test_mode=1)
		queued = frappe.db.count("Email Queue")
		document = invoice()
		store_pdf(document)
		self.run_scheduled()
		dispatch = self.dispatch_of(document)
		self.assertEqual(dispatch.status, "Not Sent")
		self.assertEqual({row.status for row in dispatch.recipients}, {"Not Sent"})
		self.assertEqual(frappe.db.count("Email Queue"), queued)


class SentElsewhereTest(OnceTestCase):
	def test_a_marked_document_is_not_sent_when_it_is_submitted(self):
		sending = once_rule(**STORED)
		document = invoice(submit=False)
		(marked,) = api.mark_as_sent(sending.name, "Sales Invoice", document.name, "sent by the old system")
		document.submit()
		self.run_scheduled()
		dispatch = self.dispatch_of(document)
		self.assertEqual(
			(dispatch.name, dispatch.origin, dispatch.status), (marked, "Sent Elsewhere", "Not Sent")
		)
		self.assertIn("sent by the old system", dispatch.error)
		self.assertEqual(api.mark_as_sent(sending.name, "Sales Invoice", document.name, "again"), [marked])
		self.assertEqual(channels.ONCE_CHANNEL.handed, [])
		store_pdf(document)
		again = api.send_again(marked, "the old system lost it")
		self.run_scheduled()
		self.assertEqual(frappe.db.get_value("Dispatch", again.name, "status"), "Sent")
		self.assertEqual(channels.ONCE_CHANNEL.handed[0]["subject"], document.get_title())

	def test_a_waiting_dispatch_is_ended_by_the_mark(self):
		sending = once_rule(**STORED)
		document = invoice()
		(marked,) = api.mark_as_sent(sending.name, "Sales Invoice", document.name, "sent by hand")
		store_pdf(document)
		self.run_scheduled()
		self.assertEqual(self.dispatch_of(document).name, marked)
		self.assertEqual(channels.ONCE_CHANNEL.handed, [])

	def test_each_marked_file_counts_for_a_target_that_takes_it_once(self):
		sending = split_rule(target=target(once_per_file=1).name)
		first, second = invoice(submit=False), invoice(submit=False)
		with self.assertRaises(frappe.ValidationError):
			api.mark_as_sent(sending.name, "Sales Invoice", first.name, "no file yet")
		attach(first, FIRST)
		attach(second, FIRST)
		self.assertEqual(len(api.mark_as_sent(sending.name, "Sales Invoice", first.name, "old system")), 1)
		first.submit()
		second.submit()
		self.run_scheduled()
		self.assertEqual(api.send("Sales Invoice", first.name, rule=sending.name).origin, "Sent Elsewhere")
		self.assertEqual(self.dispatch_of(second).status, "Not Sent")
		self.assertEqual(channels.ONCE_CHANNEL.handed, [])

	def test_only_a_manager_marks_from_the_desk_and_only_with_a_reason(self):
		sending = once_rule()
		document = invoice(submit=False)
		make_user(READER, ["Accounts User"])
		with as_user(READER), self.assertRaises(frappe.PermissionError):
			desk.mark_as_sent(sending.name, document.name, "sent by hand")
		with self.assertRaises(frappe.ValidationError):
			desk.mark_as_sent(sending.name, document.name, " ")
		self.assertEqual(len(desk.mark_as_sent(sending.name, document.name, "sent by hand")), 1)
