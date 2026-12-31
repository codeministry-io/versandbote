"""The contract of a channel, read without Frappe: a channel is checked when the hook is read, and every answer of a
channel is checked before it is recorded (docs/en/interfaces.md, "Register a channel")."""

from types import SimpleNamespace
from unittest import TestCase

from versandbote.channels.contract import (
	ContractError,
	check_channel,
	check_contact,
	check_sent,
	check_status,
	collect,
	hands_over_once,
	uses_recipients,
)


def channel(**changes):
	values = {
		"name": "letter_post",
		"label": "Letter",
		"uses_target": True,
		"send": lambda message: {},
		"status": lambda reference_type, reference_name: None,
		"contact": lambda document: [],
	}
	return SimpleNamespace(**(values | changes))


class ChannelTest(TestCase):
	def test_a_channel_with_every_attribute_of_the_contract_passes(self):
		check_channel(channel())
		self.assertEqual(list(collect([channel(), channel(name="email")])), ["letter_post", "email"])

	def test_a_channel_that_breaks_the_contract_is_refused_with_its_code(self):
		for changes, code in (
			({"name": "Letter Post"}, "channel_name"),
			({"name": None}, "channel_name"),
			({"name": "1post"}, "channel_name"),
			({"label": " "}, "channel_label"),
			({"label": None}, "channel_label"),
			({"uses_target": 1}, "channel_uses_target"),
			({"send": "not callable"}, "channel_callable"),
			({"contact": None}, "channel_callable"),
			({"uses_recipients": 0}, "channel_flag"),
			({"hands_over_once": "yes"}, "channel_flag"),
		):
			with self.subTest(changes=changes), self.assertRaises(ContractError) as raised:
				check_channel(channel(**changes))
			self.assertEqual(raised.exception.code, code)

	def test_a_channel_says_whether_it_has_recipients_and_whether_it_hands_over_once(self):
		self.assertEqual((uses_recipients(channel()), hands_over_once(channel())), (True, False))
		once = channel(uses_recipients=False, hands_over_once=True)
		check_channel(once)
		self.assertEqual((uses_recipients(once), hands_over_once(once)), (False, True))

	def test_two_channels_of_the_same_name_are_refused(self):
		with self.assertRaises(ContractError) as raised:
			collect([channel(), channel(label="Another")])
		self.assertEqual((raised.exception.code, raised.exception.detail), ("channel_twice", "letter_post"))
		self.assertEqual(str(ContractError("channel_label")), "channel_label")


class AnswerTest(TestCase):
	def test_the_answer_of_send(self):
		self.assertEqual(
			check_sent({"status": "Queued", "reference_type": "Email Queue", "reference_name": "q1"}),
			{
				"status": "Queued",
				"reference_type": "Email Queue",
				"reference_name": "q1",
				"sender_account": None,
				"communication": None,
				"recipients": {},
			},
		)
		self.assertEqual(
			check_sent({"status": "Queued", "recipients": {"Office@example.com": "Failed"}})["recipients"],
			{"office@example.com": "Failed"},
		)
		self.assertEqual(
			check_sent(
				{
					"status": "Sent",
					"reference_type": None,
					"reference_name": None,
					"sender_account": "Billing",
					"communication": "c1",
				}
			)["communication"],
			"c1",
		)

	def test_an_answer_of_send_that_says_why_nothing_or_perhaps_nothing_went_out(self):
		for status in ("Failed", "Unknown"):
			with self.subTest(status=status):
				found = check_sent({"status": status, "error": "HTTP 503", "response": "HTTP 503: later"})
				self.assertEqual(
					(found["status"], found["error"], found["response"]),
					(status, "HTTP 503", "HTTP 503: later"),
				)
		self.assertEqual(check_sent({"status": "Sent", "response": "HTTP 201"})["response"], "HTTP 201")

	def test_an_answer_of_send_in_another_form_is_refused(self):
		for answer in (
			{"status": "Unknown"},
			{"status": "Failed", "error": " "},
			{"status": "Failed", "error": 503},
			{"status": "Sent", "error": "HTTP 503"},
			{"status": "Sent", "response": 201},
			{"status": "Waiting", "error": "later"},
			None,
			"Queued",
			{"status": "Failed"},
			{"status": "Queued", "reference_type": "Email Queue"},
			{"status": "Queued", "reference_type": "", "reference_name": "q1"},
			{"status": "Queued", "communication": ""},
			{"status": "Queued", "recipients": {"a@example.com": "Gone"}},
			{"status": "Queued", "reference_type": 1, "reference_name": "q1"},
			{"status": "Queued", "sender_account": 7},
			{"status": "Queued", "communication": ""},
		):
			with self.subTest(answer=answer), self.assertRaises(ContractError) as raised:
				check_sent(answer)
			self.assertEqual(raised.exception.code, "sent_shape")

	def test_the_answer_of_status(self):
		self.assertIsNone(check_status(None))
		self.assertEqual(
			check_status({"status": "Sent"}), {"status": "Sent", "error": None, "recipients": {}}
		)
		self.assertEqual(
			check_status({"status": "Failed", "error": "refused", "recipients": {"A@example.com": "Failed"}}),
			{"status": "Failed", "error": "refused", "recipients": {"a@example.com": "Failed"}},
		)
		self.assertEqual(check_status({"status": "Unknown"})["status"], "Unknown")
		for answer in (
			{"status": "Waiting"},
			["Sent"],
			{"status": "Failed", "error": 5},
			{"status": "Sent", "recipients": ["a@example.com"]},
			{"status": "Sent", "recipients": {"a@example.com": "Lost"}},
		):
			with self.subTest(answer=answer), self.assertRaises(ContractError) as raised:
				check_status(answer)
			self.assertEqual(raised.exception.code, "status_shape")

	def test_the_answer_of_contact(self):
		self.assertEqual(
			check_contact(["a@example.com", " ", "b@example.com"]), ("a@example.com", "b@example.com")
		)
		self.assertEqual(check_contact(()), ())
		for answer in (None, "a@example.com", [1]):
			with self.subTest(answer=answer), self.assertRaises(ContractError) as raised:
				check_contact(answer)
			self.assertEqual(raised.exception.code, "contact_shape")
