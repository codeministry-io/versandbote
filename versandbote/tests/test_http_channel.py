"""The channel HTTP Request on a real ERPNext site: a stored file goes to a service with its path and fields rendered
from the document, once per dispatch and with a key a repetition is told by; a webhook carries the fields alone; and no
secret reaches the dispatch. The service is a stand-in for the one function that opens a connection; what a real
connection does is proven without a bench (test_http.py)."""

import json
from unittest import mock

import frappe

from versandbote import api, messages
from versandbote.core import fingerprint, http
from versandbote.tests import helpers
from versandbote.tests.helpers import PDF, invoice, store_pdf
from versandbote.tests.test_once import OnceTestCase

setUpModule, tearDownModule = helpers.site_guard()

HEADER_VALUE = "Token example-secret-0001"


def target(**values):
	return frappe.get_doc(
		{
			"doctype": "Dispatch Target",
			"title": "Example Archive",
			"channel": "http",
			"base_url": "https://archive.example.com/api",
			"authentication": "Header Secret",
			"header_name": "Authorization",
			"secret": HEADER_VALUE,
			**values,
		}
	).insert(ignore_permissions=True)


def http_rule(**values):
	return helpers.rule(
		**{
			"title": "Invoice to the archive",
			"channel": "http",
			"target": values.pop("target", None) or target().name,
			"sender_account": None,
			"email_template": None,
			"bcc": "",
			"http_body": "Multipart Form",
			"http_path": "documents/{{ doc.name }}/",
			"http_file_field": "document",
			"http_fields": [
				{"field_name": "title", "value": "Invoice {{ doc.name }}"},
				{"field_name": "created", "value": "{{ doc.posting_date }}"},
				{"field_name": "note", "value": "{{ doc.remarks_missing | default('', true) }}"},
				{"field_name": "file", "value": "{{ attachment.file_name }}"},
			],
			**values,
		}
	)


class HttpChannelTest(OnceTestCase):
	def setUp(self):
		super().setUp()
		self.posted: list[dict] = []
		self.answer = http.Answer("Sent", None, 201, "kept")
		patcher = mock.patch.object(http, "post", side_effect=self.post)
		patcher.start()
		self.addCleanup(patcher.stop)

	def post(self, url, body, content_type, headers):
		self.posted.append({"url": url, "body": body, "content_type": content_type, "headers": headers})
		return self.answer

	def test_a_stored_file_goes_to_the_service_with_its_path_and_fields(self):
		http_rule()
		document = invoice()
		store_pdf(document)
		self.run_scheduled()
		dispatch = self.dispatch_of(document)
		self.assertEqual((dispatch.status, dispatch.error, dispatch.recipients), ("Sent", None, []))
		self.assertEqual(dispatch.attempts[-1].response, "HTTP 201: kept")
		(posted,) = self.posted
		self.assertEqual(posted["url"], f"https://archive.example.com/api/documents/{document.name}/")
		self.assertEqual(posted["headers"]["Authorization"], HEADER_VALUE)
		self.assertEqual(
			posted["headers"]["Idempotency-Key"],
			fingerprint.dispatch_key(frappe.local.site, dispatch.name, str(dispatch.creation)),
		)
		self.assertIn(PDF, posted["body"])
		self.assertEqual(
			json.loads(dispatch.request),
			{
				"path": f"documents/{document.name}/",
				"body": "Multipart Form",
				"file_field": "document",
				"fields": [
					["title", f"Invoice {document.name}"],
					["created", "2026-03-02"],
					["file", f"{document.name}.pdf"],
				],
			},
		)
		self.assertEqual(dispatch.attachments[0].sha256, fingerprint.digest(PDF))
		self.assertNotIn("example-secret", frappe.as_json(dispatch.as_dict()))

	def test_a_repetition_after_a_refusal_carries_the_same_key(self):
		http_rule()
		document = invoice()
		store_pdf(document)
		self.answer = http.Answer("Failed", "http_refused", 503, f"no {HEADER_VALUE} example-secret-0001")
		self.run_scheduled()
		dispatch = self.dispatch_of(document)
		self.assertEqual(dispatch.status, "Failed")
		self.assertIn("503", dispatch.error)
		self.assertEqual(dispatch.attempts[-1].response, "HTTP 503: no **** ****")
		self.answer = http.Answer("Unknown", "http_no_answer", None, "")
		api.retry(dispatch.name)
		self.run_scheduled()
		dispatch.reload()
		self.assertEqual(dispatch.status, "Unknown")
		first, second = self.posted
		self.assertEqual(first["headers"]["Idempotency-Key"], second["headers"]["Idempotency-Key"])

	def test_a_site_that_sends_no_mails_makes_no_request_either_until_a_person_sends_again(self):
		default = frappe.db.get_default

		def suspended(key, *arguments):
			return 1 if key == "suspend_email_queue" else default(key, *arguments)

		for held in (
			mock.patch.object(frappe, "are_emails_muted", return_value=True),
			mock.patch.object(frappe.db, "get_default", side_effect=suspended),
		):
			with self.subTest(held=held.attribute):
				self.posted.clear()
				http_rule(title=f"Held by {held.attribute}")
				document = invoice()
				store_pdf(document)
				with held, mock.patch.object(http, "issued_token") as token:
					self.run_scheduled()
				dispatch = self.dispatch_of(document)
				self.assertEqual((dispatch.status, self.posted), ("Failed", []))
				token.assert_not_called()
				self.assertEqual(dispatch.error, frappe._(messages.HTTP_PROBLEMS["http_muted"]))
				api.retry(dispatch.name)
				self.run_scheduled()
				self.assertEqual(self.dispatch_of(document).status, "Sent")
				self.assertEqual(len(self.posted), 1)
				frappe.db.set_value("Dispatch Rule", dispatch.rule, "disabled", 1)

	def test_a_webhook_carries_the_fields_as_json_and_no_file(self):
		http_rule(
			http_body="JSON Without a File",
			http_path="hooks/invoice",
			http_file_field=None,
			http_fields=[{"field_name": "name", "value": "{{ doc.name }}"}],
			attachment_source="None",
			attachment_field=None,
		)
		document = invoice()
		self.run_scheduled()
		(posted,) = self.posted
		self.assertEqual(
			(json.loads(posted["body"]), posted["content_type"]),
			({"name": document.name}, "application/json"),
		)
		self.assertEqual(self.dispatch_of(document).status, "Sent")

	def test_what_stands_in_the_way_before_the_request_fails_and_asks_nobody(self):
		sending = http_rule(http_path="documents/{{ doc.customer_address_missing }}")
		document = invoice()
		store_pdf(document)
		self.run_scheduled()
		self.assertEqual(self.dispatch_of(document).status, "Failed")
		sending.update({"http_path": "../admin"}).save(ignore_permissions=True)
		document = invoice()
		store_pdf(document)
		self.run_scheduled()
		self.assertEqual(self.dispatch_of(document).status, "Failed")
		self.assertEqual(self.posted, [])

	def test_a_file_changed_since_it_was_recorded_is_not_sent(self):
		http_rule()
		document = invoice()
		store_pdf(document)
		with mock.patch("versandbote.channels.http.file_content", return_value=b"%PDF-1.7 another"):
			self.run_scheduled()
		self.assertEqual((self.dispatch_of(document).status, self.posted), ("Failed", []))

	def test_a_request_through_the_channel_without_a_rule_is_refused(self):
		made = target()
		with self.assertRaises(frappe.ValidationError) as raised:
			api.send("Sales Invoice", invoice().name, channel="http", target=made.name)
		self.assertEqual(raised.exception.code, "channel_needs_rule")

	def test_the_manager_is_refused_a_target_over_http_to_a_public_host(self):
		for values in (
			{"base_url": "http://archive.example.com"},
			{"base_url": "http://archive.example.com", "allow_http": 1},
		):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				target(**values)
		self.assertTrue(target(base_url="http://archive:8000", allow_http=1).name)
