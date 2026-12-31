"""A channel without recipients whose hand-over cannot be taken back, on a real ERPNext site: it always runs in a job of
its own, the dispatch says Unknown and is committed before the channel is asked, only the answer of the channel changes
that, and nothing but a person sends an Unknown dispatch again. The channel of the tests stands for a service
(tests/channels.py)."""

import threading
import traceback
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.background_jobs import execute_job

from versandbote import api, dispatching
from versandbote.channels import registry
from versandbote.tests import channels, helpers
from versandbote.tests.helpers import invoice

setUpModule, tearDownModule = helpers.site_guard()

GET_HOOKS = frappe.get_hooks
# Seconds a thread waits for the other one before the test gives up.
PATIENCE = 60


def caller() -> str:
	"""The function that called what a mock stands for, so that a commit of anyone else is seen by its name."""
	frames = [frame for frame in traceback.extract_stack() if frame.filename not in (__file__, mock.__file__)]
	return frames[-1].name


def with_once_channel(hook: str | None = None, *args, **kwargs):
	found = GET_HOOKS(hook, *args, **kwargs)
	return [*found, channels.ONCE_HOOK_ENTRY] if hook == registry.HOOK else found


def target(**values):
	return frappe.get_doc(
		{
			"doctype": "Dispatch Target",
			"title": "Example Service",
			"channel": channels.OnceChannel.name,
			"base_url": "https://service.example.com",
			"authentication": "No Authentication",
			**values,
		}
	).insert(ignore_permissions=True)


def once_rule(**values):
	return helpers.rule(
		**{
			"title": "Invoice to the service",
			"channel": channels.OnceChannel.name,
			"target": values.pop("target", None) or target().name,
			"sender_account": None,
			"email_template": None,
			"bcc": "",
			"attachment_source": "None",
			"attachment_field": None,
			**values,
		}
	)


class OnceTestCase(IntegrationTestCase):
	def setUp(self):
		self.scheduled: list[str] = []
		channels.ONCE_CHANNEL.handed.clear()
		channels.ONCE_CHANNEL.status_while_sending.clear()
		channels.ONCE_CHANNEL.answer = {"status": "Sent"}
		for patcher in (
			mock.patch("frappe.enqueue", side_effect=self.capture),
			mock.patch.object(registry.frappe, "get_hooks", side_effect=with_once_channel),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def capture(self, method, **kwargs):
		if method == dispatching.JOB:
			self.scheduled.append(kwargs["dispatch"])

	def run_scheduled(self) -> None:
		while self.scheduled:
			dispatching.process(self.scheduled.pop(0))

	def dispatch_of(self, document):
		(name,) = frappe.get_all(
			"Dispatch",
			filters={"document_type": document.doctype, "document_name": document.name},
			pluck="name",
		)
		return frappe.get_doc("Dispatch", name)


class OnceTest(OnceTestCase):
	def test_a_dispatch_without_recipients_is_sent(self):
		once_rule()
		document = invoice()
		self.run_scheduled()
		dispatch = self.dispatch_of(document)
		self.assertEqual((dispatch.status, dispatch.recipients, dispatch.error), ("Sent", [], None))
		(attempt,) = dispatch.attempts
		self.assertEqual(attempt.status, "Sent")
		(message,) = channels.ONCE_CHANNEL.handed
		self.assertEqual((message["recipients"], message["cc"], message["bcc"]), ((), (), ()))

	def test_the_dispatch_is_unknown_and_committed_before_the_channel_is_asked(self):
		once_rule()
		invoice()
		order: list[str] = []
		send = channels.ONCE_CHANNEL.send
		with (
			# As Frappe fills it for a job; an empty one counts as none.
			mock.patch.object(frappe.local, "job", frappe._dict(method=dispatching.JOB), create=True),
			mock.patch.object(dispatching.frappe.db, "commit", side_effect=lambda: order.append(caller())),
			mock.patch.object(
				channels.ONCE_CHANNEL,
				"send",
				side_effect=lambda message: order.append("send") or send(message),
			),
		):
			self.run_scheduled()
		self.assertEqual(order, ["process", "begin", "send"])
		self.assertEqual(channels.ONCE_CHANNEL.status_while_sending, ["Unknown"])

	def test_a_hand_over_that_never_came_back_stays_unknown_and_is_not_handed_over_again(self):
		once_rule()
		document = invoice()
		channels.ONCE_CHANNEL.answer = KeyboardInterrupt()
		with self.assertRaises(KeyboardInterrupt):
			self.run_scheduled()
		dispatch = self.dispatch_of(document)
		self.assertEqual((dispatch.status, dispatch.attempts[-1].status), ("Unknown", "Unknown"))
		self.assertTrue(dispatch.error)
		channels.ONCE_CHANNEL.answer = {"status": "Sent"}
		dispatching.process(dispatch.name)
		self.assertNotIn(dispatch.name, dispatching.waiting_to_hand_over())
		self.assertEqual(api.retry(dispatch.name).status, "Unknown")
		self.assertEqual(len(channels.ONCE_CHANNEL.handed), 1)

	def test_an_error_of_the_channel_leaves_it_unknown_and_a_refusal_fails_it(self):
		once_rule()
		for answer, status, error in (
			(RuntimeError("the connection broke"), "Unknown", "the connection broke"),
			({"status": "Unknown", "error": "no answer"}, "Unknown", "no answer"),
			({"status": "Nonsense"}, "Unknown", None),
			(
				{"status": "Failed", "error": "HTTP 422", "response": "HTTP 422: no title"},
				"Failed",
				"HTTP 422",
			),
		):
			with self.subTest(answer=str(answer)):
				channels.ONCE_CHANNEL.answer = answer
				document = invoice()
				self.run_scheduled()
				dispatch = self.dispatch_of(document)
				self.assertEqual((dispatch.status, dispatch.attempts[-1].status), (status, status))
				self.assertEqual(len(dispatch.attempts), 1)
				if error:
					self.assertEqual(dispatch.error, error)
		self.assertEqual(dispatch.attempts[-1].response, "HTTP 422: no title")

	def test_a_request_and_a_retry_leave_the_hand_over_to_a_job(self):
		sending = once_rule(event="Manual")
		document = invoice()
		channels.ONCE_CHANNEL.answer = {"status": "Failed", "error": "HTTP 503"}
		dispatch = api.send("Sales Invoice", document.name, rule=sending.name)
		self.assertEqual((dispatch.status, channels.ONCE_CHANNEL.handed), ("Waiting", []))
		self.run_scheduled()
		self.assertEqual(self.dispatch_of(document).status, "Failed")
		channels.ONCE_CHANNEL.answer = {"status": "Sent"}
		self.assertEqual(api.retry(dispatch.name).status, "Waiting")
		self.assertEqual(len(channels.ONCE_CHANNEL.handed), 1)
		self.run_scheduled()
		self.assertEqual([row.status for row in self.dispatch_of(document).attempts], ["Failed", "Sent"])
		again = api.send_again(dispatch.name, "asked for it")
		self.assertEqual(again.status, "Waiting")
		self.run_scheduled()
		self.assertEqual(len(channels.ONCE_CHANNEL.handed), 3)

	def test_a_problem_before_the_hand_over_fails_without_asking_the_channel(self):
		sending = once_rule()
		document = invoice()
		frappe.db.set_value("Dispatch Target", sending.target, "disabled", 1)
		self.run_scheduled()
		self.assertEqual((self.dispatch_of(document).status, channels.ONCE_CHANNEL.handed), ("Failed", []))


class InterruptedJobTest(IntegrationTestCase):
	"""A job of Frappe in a thread with a connection of its own, stopped in the middle of the hand-over. What this
	thread reads meanwhile and afterwards is what was committed. The job needs committed data, so the test makes a
	note, a target and a rule, commits them, and deletes them and what the job wrote when it ends."""

	def setUp(self):
		channels.ONCE_CHANNEL.handed.clear()
		for patcher in (
			mock.patch("frappe.enqueue"),
			mock.patch.object(registry.frappe, "get_hooks", side_effect=with_once_channel),
		):
			patcher.start()
			self.addCleanup(patcher.stop)
		self.note = frappe.get_doc(
			{"doctype": "Note", "title": "Versandbote interrupted note", "public": 1}
		).insert(ignore_permissions=True)
		self.target = target()
		self.rule = once_rule(document_type="Note", company=None, event="Manual", target=self.target.name)
		self.dispatch = dispatching.record_for_rule(self.rule, self.note).name
		self.addCleanup(self.remove_everything)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the job reads in a connection of its own

	def remove_everything(self) -> None:
		frappe.db.rollback()
		for child in ("Dispatch Recipient", "Dispatch Attachment", "Dispatch Attempt"):
			frappe.db.delete(child, {"parent": self.dispatch})
		for doctype, name in (
			("Dispatch", self.dispatch),
			("Dispatch Rule", self.rule.name),
			("Dispatch Target", self.target.name),
			("Note", self.note.name),
		):
			frappe.db.delete("Version", {"ref_doctype": doctype, "docname": name})
			frappe.db.delete("Comment", {"reference_doctype": doctype, "reference_name": name})
			frappe.db.delete(doctype, name)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- removes what the test and its job committed

	def job(self) -> threading.Thread:
		return threading.Thread(
			target=execute_job,
			args=(frappe.local.site, dispatching.JOB, None, dispatching.JOB, {"dispatch": self.dispatch}),
			kwargs={"user": "Administrator"},
			daemon=True,
		)

	def committed(self) -> tuple:
		frappe.db.rollback()
		dispatch = frappe.get_doc("Dispatch", self.dispatch)
		return dispatch.status, [row.status for row in dispatch.attempts]

	def test_what_a_stopped_job_leaves_is_unknown_and_no_later_job_hands_it_over(self):
		sending, stop = threading.Event(), threading.Event()

		def send(message):
			channels.ONCE_CHANNEL.handed.append(message)
			sending.set()
			stop.wait(PATIENCE)
			raise SystemExit

		with mock.patch.object(channels.ONCE_CHANNEL, "send", side_effect=send):
			self.assertEqual(self.committed(), ("Waiting", []))
			stopped = self.job()
			stopped.start()
			try:
				self.assertTrue(sending.wait(PATIENCE))
				self.assertEqual(self.committed(), ("Unknown", ["Unknown"]))
			finally:
				stop.set()
				stopped.join(PATIENCE)
			self.assertFalse(stopped.is_alive())
			self.assertEqual(self.committed(), ("Unknown", ["Unknown"]))
			later = self.job()
			later.start()
			later.join(PATIENCE)
			self.assertFalse(later.is_alive())
		self.assertEqual(self.committed(), ("Unknown", ["Unknown"]))
		self.assertEqual(len(channels.ONCE_CHANNEL.handed), 1)
		self.assertNotIn(self.dispatch, dispatching.waiting_to_hand_over())
