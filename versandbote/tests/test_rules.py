"""What a Dispatch Rule may say, read without Frappe: each problem of a rule has its code and its message."""

from unittest import TestCase

from versandbote import messages
from versandbote.core import rules

FACTS = rules.Facts(
	fieldtypes={
		"contact_email": "Data",
		"customer_name": "Data",
		"invoice_pdf": "Attach",
		"grand_total": "Currency",
		"remarks": "Small Text",
	},
	submittable=True,
	channels=frozenset({"email"}),
)
RULE = {
	"event": "Submit",
	"condition": "not doc.is_return",
	"channel": "email",
	"recipient_source": rules.FROM_CONTACT,
	"bcc": "office@example.com",
	"sender_account": "Billing",
	"subject": "Invoice {{ doc.name }}",
	"message": "<p>{{ doc.customer_name }}</p>",
	"cc": "",
	"attachment_source": rules.STORED_FILE,
	"attachment_field": "invoice_pdf",
}


class RuleProblemsTest(TestCase):
	def test_a_complete_rule_has_no_problem(self):
		self.assertEqual(rules.problems(RULE, FACTS), [])
		self.assertEqual(rules.problems(RULE | {"condition": ""}, FACTS), [])
		self.assertEqual(rules.problems(RULE | {"condition": None, "bcc": None}, FACTS), [])

	def test_each_problem_has_its_code(self):
		for changes, facts, code in (
			({}, rules.Facts(FACTS.fieldtypes, False, FACTS.channels), "submit_not_submittable"),
			({"condition": "doc.is_return ="}, FACTS, "condition_invalid"),
			({"channel": "letter_post"}, FACTS, "channel_unknown"),
			(
				{"recipient_source": rules.FROM_FIELD, "recipient_field": "grand_total"},
				FACTS,
				"recipient_field_invalid",
			),
			(
				{"recipient_source": rules.FROM_FIELD, "recipient_field": None},
				FACTS,
				"recipient_field_invalid",
			),
			({"recipient_source": rules.FIXED, "recipients": " ; "}, FACTS, "recipients_missing"),
			({"recipient_source": rules.FIXED, "recipients": "billing"}, FACTS, "recipients_invalid"),
			({"bcc": "office"}, FACTS, "bcc_invalid"),
			({"sender_account": None}, FACTS, "sender_account_missing"),
			({"subject": " "}, FACTS, "subject_missing"),
			({"subject": "Invoice {{ doc.name"}, FACTS, "subject_invalid"),
			({"message": "{% if %}"}, FACTS, "message_invalid"),
			({"cc": "office"}, FACTS, "cc_invalid"),
			({"attachment_field": "customer_name"}, FACTS, "attachment_field_invalid"),
			({"attachment_source": rules.PRINT_FORMAT, "print_format": None}, FACTS, "print_format_missing"),
		):
			with self.subTest(code=code):
				self.assertEqual(rules.problems(RULE | changes, facts), [code])

	def test_a_rule_of_another_channel_needs_no_account_template_or_e_mail_addresses(self):
		facts = rules.Facts(FACTS.fieldtypes, True, frozenset({"email", "letter_post"}))
		rule = RULE | {
			"channel": "letter_post",
			"sender_account": None,
			"subject": None,
			"recipient_source": rules.FIXED,
			"recipients": "Muster GmbH, Musterweg 1",
			"bcc": "not an address",
		}
		self.assertEqual(rules.problems(rule, facts), [])

	def test_the_choices_of_the_rule(self):
		self.assertEqual(rules.EVENTS, ("Submit", "Manual"))
		self.assertEqual(
			rules.RECIPIENT_SOURCES, ("Contact of the Document", "Document Field", "Fixed Addresses")
		)
		self.assertEqual(
			rules.ATTACHMENT_SOURCES,
			("Stored File from Field", "All Stored Attachments", "Print Format", "None"),
		)
		fields = [
			("contact_email", "Data"),
			("invoice_pdf", "Attach"),
			("logo", "Attach Image"),
			("total", "Currency"),
		]
		self.assertEqual(rules.fields_of(fields, rules.ADDRESS_FIELDTYPES), ["contact_email"])
		self.assertEqual(rules.fields_of(fields, rules.FILE_FIELDTYPES), ["invoice_pdf", "logo"])

	def test_the_choices_are_those_of_the_form(self):
		import json
		from pathlib import Path

		path = (
			Path(__file__).resolve().parents[1]
			/ "versandbote"
			/ "doctype"
			/ "dispatch_rule"
			/ "dispatch_rule.json"
		)
		options = {
			field["fieldname"]: tuple(field["options"].split("\n"))
			for field in json.loads(path.read_text(encoding="utf-8"))["fields"]
			if field["fieldtype"] == "Select" and field.get("options")
		}
		self.assertEqual(
			options,
			{
				"event": rules.EVENTS,
				"recipient_source": rules.RECIPIENT_SOURCES,
				"attachment_source": rules.ATTACHMENT_SOURCES,
			},
		)

	def test_every_problem_has_a_message(self):
		codes = set()
		for changes in (
			{"event": "Submit"},
			{"condition": "("},
			{"channel": "x"},
			{"recipient_source": rules.FROM_FIELD},
			{"recipient_source": rules.FIXED, "recipients": ""},
			{"recipient_source": rules.FIXED, "recipients": "x"},
			{"bcc": "x"},
			{"sender_account": None, "subject": ""},
			{"subject": "{{", "message": "{%", "cc": "x"},
			{"attachment_field": None},
			{"attachment_source": rules.PRINT_FORMAT},
		):
			codes |= set(rules.problems(RULE | changes, rules.Facts(FACTS.fieldtypes, False, FACTS.channels)))
		self.assertEqual(sorted(codes), sorted(messages.RULE_PROBLEMS))


class OverlapTest(TestCase):
	def test_rules_of_the_same_type_and_event_whose_companies_can_meet(self):
		rule = {"name": "r1", "document_type": "Sales Invoice", "event": "Submit", "company": "Muster GmbH"}
		others = [
			rule,
			{
				"name": "r2",
				"title": "Same company",
				"document_type": "Sales Invoice",
				"event": "Submit",
				"company": "Muster GmbH",
			},
			{
				"name": "r3",
				"title": "Every company",
				"document_type": "Sales Invoice",
				"event": "Submit",
				"company": None,
			},
			{
				"name": "r4",
				"title": "Other company",
				"document_type": "Sales Invoice",
				"event": "Submit",
				"company": "Zweite GmbH",
			},
			{
				"name": "r5",
				"title": "Manual",
				"document_type": "Sales Invoice",
				"event": "Manual",
				"company": None,
			},
			{
				"name": "r6",
				"title": "Disabled",
				"document_type": "Sales Invoice",
				"event": "Submit",
				"disabled": 1,
			},
			{"name": "r7", "title": "Order", "document_type": "Sales Order", "event": "Submit"},
		]
		self.assertEqual(rules.overlapping(rule, others), ["Same company", "Every company"])
		self.assertEqual(
			rules.overlapping(rule | {"company": None}, others),
			["Same company", "Every company", "Other company"],
		)
		self.assertEqual(rules.overlapping(rule | {"disabled": 1}, others), [])
