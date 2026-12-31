"""A channel without recipients whose hand-over cannot be taken back, on a real ERPNext site: it always runs in a job of
its own, the dispatch says Unknown and is committed before the channel is asked, only the answer of the channel changes
that, and nothing but a person sends an Unknown dispatch again. The channel of the tests stands for a service
(tests/channels.py)."""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from versandbote import api, dispatching
from versandbote.channels import registry
from versandbote.tests import channels, helpers
from versandbote.tests.helpers import invoice

setUpModule, tearDownModule = helpers.site_guard()

GET_HOOKS = frappe.get_hooks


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
			mock.patch.object(frappe.local, "job", frappe._dict(), create=True),
			mock.patch.object(dispatching.frappe.db, "commit", side_effect=lambda: order.append("commit")),
			mock.patch.object(
				channels.ONCE_CHANNEL,
				"send",
				side_effect=lambda message: order.append("send") or send(message),
			),
		):
			self.run_scheduled()
		self.assertEqual(order, ["commit", "commit", "send"])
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
