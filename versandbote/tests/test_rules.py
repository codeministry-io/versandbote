"""What a Dispatch Rule may say, read without Frappe: each problem of a rule has its code and its message."""

from unittest import TestCase

from versandbote import messages
from versandbote.core import http, rules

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
	template={
		"use_html": True,
		"reference_doctype": "Sales Invoice",
		"subject": "Invoice {{ doc.name }}",
		"body": "<p>{{ doc.customer_name }}</p>",
	},
)


def with_template(**changes) -> rules.Facts:
	return rules.Facts(FACTS.fieldtypes, FACTS.submittable, FACTS.channels, template=FACTS.template | changes)


RULE = {
	"event": "Submit",
	"condition": "not doc.is_return",
	"channel": "email",
	"recipient_source": rules.FROM_CONTACT,
	"bcc": "office@example.com",
	"sender_account": "Billing",
	"document_type": "Sales Invoice",
	"email_template": "Invoice",
	"cc": "",
	"attachment_source": rules.STORED_FILE,
	"attachment_field": "invoice_pdf",
}


class RuleProblemsTest(TestCase):
	def test_a_complete_rule_has_no_problem(self):
		self.assertEqual(rules.problems(RULE, FACTS), [])
		self.assertEqual(rules.problems(RULE, with_template(reference_doctype=None)), [])
		self.assertEqual(rules.problems(RULE, rules.Facts(FACTS.fieldtypes, True, FACTS.channels)), [])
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
			({"email_template": None}, FACTS, "email_template_missing"),
			({}, with_template(use_html=False), "template_not_html"),
			({}, with_template(reference_doctype="Sales Order"), "template_other_doctype"),
			({}, with_template(subject="Invoice {{ doc.name"), "subject_invalid"),
			({}, with_template(body="{% if %}"), "message_invalid"),
			({"cc": "office"}, FACTS, "cc_invalid"),
			({"attachment_field": "customer_name"}, FACTS, "attachment_field_invalid"),
		):
			with self.subTest(code=code):
				self.assertEqual(rules.problems(RULE | changes, facts), [code])

	def test_the_accepted_files_of_a_rule(self):
		self.assertEqual(
			rules.problems(RULE | {"accepted_types": "PDF, tiff", "largest_file": 10}, FACTS), []
		)
		for changes, code in FILE_CASES:
			with self.subTest(code=code):
				self.assertEqual(rules.problems(RULE | changes, FACTS), [code])

	def test_a_document_that_cannot_be_submitted_is_sent_on_its_insert(self):
		facts = rules.Facts(
			{**FACTS.fieldtypes, "from_date": "Date"}, False, FACTS.channels, template=FACTS.template
		)
		self.assertEqual(rules.problems(RULE | {"event": "Insert", "date_field": "from_date"}, facts), [])
		self.assertEqual(rules.problems(RULE | {"event": "Insert", "date_field": "creation"}, facts), [])
		own = {
			"event": "Insert",
			"document_type": "Dispatch",
			"email_template": None,
			"channel": "letter_post",
		}
		facts = rules.Facts(FACTS.fieldtypes, False, frozenset({"letter_post"}))
		self.assertEqual(rules.problems(RULE | own, facts), ["insert_of_a_sending"])

	def test_a_channel_that_sends_to_a_target_needs_one_of_its_own(self):
		facts = rules.Facts(
			FACTS.fieldtypes,
			True,
			frozenset({"email", "letter_post"}),
			target_channels=frozenset({"letter_post"}),
			targets={"t-post": "letter_post", "t-other": "archive_upload"},
		)
		rule = RULE | {"channel": "letter_post", "sender_account": None, "subject": None}
		self.assertEqual(rules.problems(rule | {"target": "t-post"}, facts), [])
		self.assertEqual(rules.problems(rule, facts), ["target_missing"])
		self.assertEqual(rules.problems(rule | {"target": "t-other"}, facts), ["target_other_channel"])
		self.assertEqual(rules.problems(rule | {"target": "no-such"}, facts), ["target_other_channel"])
		self.assertEqual(rules.problems(RULE | {"target": "t-post"}, facts), ["target_not_used"])

	def test_a_rule_of_another_channel_needs_no_account_template_or_e_mail_addresses(self):
		facts = rules.Facts(FACTS.fieldtypes, True, frozenset({"email", "letter_post"}))
		rule = RULE | {
			"channel": "letter_post",
			"sender_account": None,
			"email_template": None,
			"recipient_source": rules.FIXED,
			"recipients": "Muster GmbH, Musterweg 1",
			"bcc": "not an address",
		}
		self.assertEqual(rules.problems(rule, facts), [])

	def test_a_rule_of_a_channel_without_recipients_names_none(self):
		facts = rules.Facts(
			FACTS.fieldtypes,
			True,
			frozenset({"service"}),
			target_channels=frozenset({"service"}),
			targets={"t": "service"},
			recipientless=frozenset({"service"}),
		)
		rule = RULE | {
			"channel": "service",
			"target": "t",
			"recipient_source": rules.FIXED,
			"recipients": None,
			"bcc": "",
		}
		self.assertEqual(rules.problems(rule, facts), [])
		self.assertEqual(rules.problems(rule | {"cc": "a@example.com"}, facts), ["copies_not_used"])
		self.assertEqual(rules.problems(rule | {"bcc": "a@example.com"}, facts), ["copies_not_used"])

	def test_a_mail_to_a_secret_address_needs_an_account_and_a_template(self):
		facts = rules.Facts(
			FACTS.fieldtypes,
			True,
			frozenset({"secret_email"}),
			target_channels=frozenset({"secret_email"}),
			targets={"t": "secret_email"},
			recipientless=frozenset({"secret_email"}),
			template=FACTS.template,
		)
		rule = RULE | {"channel": "secret_email", "target": "t", "bcc": ""}
		self.assertEqual(rules.problems(rule, facts), [])
		self.assertEqual(rules.problems(rule | {"sender_account": None}, facts), ["sender_account_missing"])
		self.assertEqual(rules.problems(rule | {"email_template": None}, facts), ["email_template_missing"])

	def test_what_a_request_over_http_needs(self):
		self.assertEqual(rules.problems(HTTP_RULE, HTTP_FACTS), [])
		self.assertEqual(
			rules.problems(HTTP_RULE | {"http_body": "Raw File", "http_fields": []}, HTTP_FACTS), []
		)
		self.assertEqual(rules.problems(WEBHOOK, HTTP_FACTS), [])
		self.assertEqual(rules.problems(HTTP_RULE | ALL, HTTP_FACTS), [])
		for changes, code in HTTP_CASES:
			with self.subTest(changes=changes):
				self.assertEqual(rules.problems(HTTP_RULE | changes, HTTP_FACTS), [code])

	def test_the_choices_of_the_rule(self):
		self.assertEqual(rules.EVENTS, ("Submit", "Insert", "Manual"))
		self.assertEqual(sorted(rules.SENDING_BY_ITSELF), ["Insert", "Submit"])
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
				"http_body": http.BODIES,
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
			{"sender_account": None, "email_template": None},
			{"cc": "x"},
			{"attachment_field": None},
			{"attachment_source": rules.PRINT_FORMAT},
		):
			codes |= set(rules.problems(RULE | changes, rules.Facts(FACTS.fieldtypes, False, FACTS.channels)))
		broken = with_template(use_html=False, reference_doctype="Sales Order", subject="{{", body="{%")
		codes |= set(rules.problems(RULE, broken))
		with_targets = rules.Facts(
			FACTS.fieldtypes,
			True,
			FACTS.channels,
			target_channels=frozenset({"email"}),
			targets={"t": "other"},
		)
		for target in (None, "t"):
			codes |= set(rules.problems(RULE | {"target": target}, with_targets))
		codes |= set(rules.problems(RULE | {"target": "t"}, FACTS))
		recipientless = rules.Facts(
			FACTS.fieldtypes,
			True,
			FACTS.channels,
			recipientless=frozenset({"email"}),
			template=FACTS.template,
		)
		codes |= set(rules.problems(RULE | {"cc": "a@example.com"}, recipientless))
		codes |= set(rules.problems(RULE | {"templates": [{"language": "de"}, {"language": "de"}]}, FACTS))
		for row in LINKED_ROWS:
			codes.add(rules.linked_problem(row, DUNNING_FIELDS, CHILD_FIELDS, LINKED_FIELDS))
		for changes, _code in FILE_CASES:
			codes |= set(rules.problems(RULE | changes, FACTS))
		for changes, _code in HTTP_CASES:
			codes |= set(rules.problems(HTTP_RULE | changes, HTTP_FACTS))
		codes |= set(
			rules.problems(
				RULE | {"event": "Insert", "document_type": "File"},
				rules.Facts(FACTS.fieldtypes, False, FACTS.channels),
			)
		)
		codes.discard(None)
		self.assertEqual(sorted(codes), sorted(messages.RULE_PROBLEMS))


HTTP_FACTS = rules.Facts(
	FACTS.fieldtypes,
	True,
	frozenset({"http"}),
	target_channels=frozenset({"http"}),
	targets={"t": "http"},
	recipientless=frozenset({"http"}),
)
HTTP_RULE = RULE | {
	"channel": "http",
	"target": "t",
	"bcc": "",
	"sender_account": None,
	"email_template": None,
	"http_body": "Multipart Form",
	"http_path": "documents/{{ doc.name }}/",
	"http_file_field": "document",
	"http_fields": [
		{"field_name": "title", "value": "{{ doc.name }}"},
		{"field_name": "tag", "value": "1"},
		{"field_name": "tag", "value": "2"},
	],
}
WEBHOOK = HTTP_RULE | {
	"http_body": "JSON Without a File",
	"http_file_field": None,
	"http_fields": [{"field_name": "name", "value": "{{ doc.name }}"}],
	"attachment_source": rules.NO_ATTACHMENT,
}
ALL = {"attachment_source": rules.ALL_FILES, "split_attachments": 1}
FILE_CASES = (
	({"accepted_types": "PDF, DOCX"}, "accepted_type_unknown"),
	({"largest_file": -1}, "largest_file_invalid"),
	({"split_attachments": 1}, "split_needs_all_files"),
	({"event": "Insert"}, "insert_submittable"),
	({"date_field": "customer_name"}, "date_field_invalid"),
	(ALL | {"linked_attachments": [{"enabled": 1}]}, "split_needs_all_files"),
	(ALL | {"event": "Manual"}, "split_only_by_itself"),
)
NO_FILE = {"attachment_source": rules.NO_ATTACHMENT}
HTTP_CASES = (
	({"http_body": "Something"}, "http_body_invalid"),
	({"http_path": "documents/{{ doc.name"}, "http_path_invalid"),
	({"http_file_field": ""}, "http_file_field_invalid"),
	({"http_file_field": 'a"b'}, "http_file_field_invalid"),
	({"http_fields": [{"field_name": "a b", "value": "x"}]}, "http_field_invalid"),
	({"http_fields": [{"field_name": "a", "value": "{{ x"}]}, "http_field_invalid"),
	({"http_body": "Raw File"}, "http_fields_not_used"),
	(NO_FILE, "http_file_missing"),
	({"attachment_source": rules.ALL_FILES}, "http_one_file"),
	({"linked_attachments": [{"enabled": 1}]}, "http_one_file"),
	(WEBHOOK | {"attachment_source": rules.PRINT_FORMAT}, "http_no_file"),
	(WEBHOOK | {"linked_attachments": [{"enabled": 1}]}, "http_no_file"),
	(WEBHOOK | {"http_fields": []}, "http_fields_missing"),
	(WEBHOOK | {"http_fields": [{"field_name": "a", "value": "1"}] * 2}, "http_field_twice"),
)
DUNNING_FIELDS = {"overdue_payments": ("Table", "Overdue Payment"), "customer": ("Link", "Customer")}
CHILD_FIELDS = {
	"Overdue Payment": {"sales_invoice": ("Link", "Sales Invoice"), "description": ("Small Text", None)}
}
LINKED_FIELDS = {"Sales Invoice": {"invoice_pdf": "Attach", "remarks": "Small Text"}, "Customer": {}}
INVOICE_COPY = {
	"table_field": "overdue_payments",
	"link_field": "sales_invoice",
	"source": rules.STORED_FILE,
	"file_field": "invoice_pdf",
}
LINKED_ROWS = (
	INVOICE_COPY | {"table_field": "customer"},
	INVOICE_COPY | {"link_field": "description"},
	INVOICE_COPY | {"source": "Something"},
	INVOICE_COPY | {"file_field": "remarks"},
)


class LinkedAttachmentTest(TestCase):
	def test_a_link_field_of_a_table_or_of_the_document_with_its_source(self):
		check = lambda row: rules.linked_problem(row, DUNNING_FIELDS, CHILD_FIELDS, LINKED_FIELDS)  # noqa: E731
		self.assertIsNone(check(INVOICE_COPY))
		self.assertIsNone(check(INVOICE_COPY | {"source": rules.PRINT_FORMAT, "file_field": None}))
		self.assertIsNone(check({"link_field": "customer", "source": rules.PRINT_FORMAT}))
		self.assertEqual(
			[check(row) for row in LINKED_ROWS],
			[
				"linked_table_invalid",
				"linked_field_invalid",
				"linked_source_invalid",
				"linked_file_field_invalid",
			],
		)
		self.assertEqual(
			check({"link_field": "customer", "source": rules.STORED_FILE, "file_field": "x"}),
			"linked_file_field_invalid",
		)

	def test_each_language_once_and_each_template_checked_like_the_default(self):
		facts = rules.Facts(
			FACTS.fieldtypes,
			True,
			FACTS.channels,
			template=FACTS.template,
			language_templates={"Englisch": FACTS.template | {"use_html": False}, "Deutsch": FACTS.template},
		)
		rows = [
			{"language": "en", "email_template": "Englisch"},
			{"language": "de", "email_template": "Deutsch"},
		]
		self.assertEqual(rules.problems(RULE | {"templates": rows}, facts), ["template_not_html"])
		self.assertEqual(rules.problems(RULE | {"templates": rows[1:]}, facts), [])
		self.assertEqual(
			rules.problems(RULE | {"templates": [rows[1], rows[1]]}, facts), ["template_language_twice"]
		)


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
