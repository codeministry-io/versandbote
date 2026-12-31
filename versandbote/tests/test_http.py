"""One request over HTTP against a service of the test on the local machine, without Frappe: what it carries, that
nothing is followed or repeated, and what each ending says about whether the document arrived."""

import json
import socket
import threading
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import TestCase, mock

from versandbote import messages
from versandbote.core import http
from versandbote.core.targets import forms_of

ISSUED = "issued-token-0001"
HEADER_VALUE = "Token example-1"
PASSWORD_VALUE = "pässword-1"
CLIENT_VALUE = "example-secret-1"


class Service(BaseHTTPRequestHandler):
	"""Keeps each request and answers as the test asked."""

	def do_POST(self):
		service = self.server
		if service.behaviour == "close at once":
			self.close_connection = True
			return
		body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
		service.requests.append((self.path, dict(self.headers.items()), body))
		if service.behaviour == "close without an answer":
			self.close_connection = True
			return
		if service.behaviour == "never answer":
			service.release.wait(5)
			return
		status, headers, answer = service.answers.pop(0)
		self.send_response(status)
		for name, value in headers.items():
			self.send_header(name, value)
		self.send_header(
			"Content-Length", str(len(answer) + (10 if service.behaviour == "cut the answer" else 0))
		)
		self.end_headers()
		self.wfile.write(answer)

	def log_message(self, *arguments):
		return


class HttpTestCase(TestCase):
	def setUp(self):
		self.service = HTTPServer(("127.0.0.1", 0), Service)
		self.service.requests = []
		self.service.answers = []
		self.service.behaviour = ""
		self.service.release = threading.Event()
		thread = threading.Thread(target=self.service.serve_forever, kwargs={"poll_interval": 0.01})
		thread.start()

		def stop():
			self.service.release.set()
			self.service.shutdown()
			thread.join()
			self.service.server_close()

		self.addCleanup(stop)
		self.url = f"http://127.0.0.1:{self.service.server_port}"

	def post(self, status: int = 201, answer: bytes = b"", headers: dict | None = None, **changes):
		self.service.answers.append((status, headers or {}, answer))
		values = {
			"url": f"{self.url}/inbox",
			"body": b"content",
			"content_type": "application/pdf",
			"headers": {},
		}
		return http.post(**(values | changes))


class PostTest(HttpTestCase):
	def test_a_request_carries_body_type_and_headers_and_nothing_of_the_machine(self):
		with mock.patch("requests.utils.get_netrc_auth", return_value=("machine", "example-password")):
			answer = self.post(headers={"X-Key": "k1"}, status=201, answer=b"kept")
		self.assertEqual((answer.status, answer.code, answer.http_status), ("Sent", None, 201))
		((path, headers, body),) = self.service.requests
		self.assertEqual((path, body), ("/inbox", b"content"))
		self.assertEqual(headers["Content-Type"], "application/pdf")
		self.assertEqual(headers["Content-Length"], "7")
		self.assertNotIn("Authorization", headers)

	def test_each_status_of_the_service_says_what_it_knows(self):
		for status, expected, code in (
			(200, "Sent", None),
			(202, "Sent", None),
			(204, "Sent", None),
			(301, "Failed", "http_moved"),
			(302, "Failed", "http_moved"),
			(303, "Unknown", "http_unclear"),
			(307, "Failed", "http_moved"),
			(400, "Failed", "http_refused"),
			(401, "Failed", "http_refused"),
			(409, "Unknown", "http_unclear"),
			(413, "Failed", "http_refused"),
			(429, "Failed", "http_refused"),
			(500, "Unknown", "http_unclear"),
			(501, "Failed", "http_refused"),
			(502, "Unknown", "http_unclear"),
			(503, "Failed", "http_refused"),
			(504, "Unknown", "http_unclear"),
		):
			with self.subTest(status=status):
				answer = self.post(status)
				self.assertEqual((answer.status, answer.code, answer.http_status), (expected, code, status))

	def test_a_redirect_is_not_followed(self):
		self.post(307, headers={}, answer=b"")
		self.service.requests.clear()
		self.service.answers.append((307, {"Location": f"{self.url}/elsewhere"}, b""))
		http.post(f"{self.url}/inbox", b"content", "application/pdf", {})
		self.assertEqual([path for path, _headers, _body in self.service.requests], ["/inbox"])

	def test_a_service_that_cannot_be_reached_got_nothing(self):
		with socket.socket() as free:
			free.bind(("127.0.0.1", 0))
			port = free.getsockname()[1]
		answer = self.post(url=f"http://127.0.0.1:{port}/inbox")
		self.assertEqual(
			(answer.status, answer.code, answer.http_status), ("Failed", "http_not_reached", None)
		)
		answer = self.post(url=self.url.replace("http://", "https://"))
		self.assertEqual((answer.status, answer.code), ("Failed", "http_not_secured"))

	def test_a_header_that_is_none_is_refused_without_its_value(self):
		answer = self.post(headers={"Authorization": "Token example\nsecret"})
		self.assertEqual((answer.status, answer.code, answer.text), ("Failed", "http_request_invalid", ""))
		self.assertEqual(self.service.requests, [])

	def test_a_service_that_took_the_body_and_did_not_answer_leaves_it_unknown_and_is_asked_once(self):
		for behaviour in ("close without an answer", "never answer"):
			with self.subTest(behaviour=behaviour), mock.patch.object(http, "TIMEOUT", (1, 0.2)):
				self.service.requests.clear()
				self.service.behaviour = behaviour
				answer = self.post()
				self.assertEqual((answer.status, answer.code), ("Unknown", "http_no_answer"))
				self.assertEqual(len(self.service.requests), 1)

	def test_an_answer_that_breaks_off_after_its_status_keeps_the_status(self):
		self.service.behaviour = "cut the answer"
		answer = self.post(201, b"kept")
		self.assertEqual((answer.status, answer.http_status), ("Sent", 201))


class ResponseTest(TestCase):
	def test_the_response_is_one_short_line_without_markup_or_secrets(self):
		text = "<html><b>Token example-secret-0001</b>\n is\twrong " + "x" * 500
		found = http.short_response(401, text, forms_of("example-secret-0001"))
		self.assertTrue(found.startswith("HTTP 401: Token **** is wrong xxx"))
		self.assertEqual(len(found), http.LONGEST_RESPONSE)
		self.assertEqual(http.short_response(204, "", []), "HTTP 204")


class ComposeTest(TestCase):
	def test_a_multipart_form_carries_the_fields_and_the_file(self):
		request = {
			"body": http.MULTIPART,
			"file_field": "document",
			"fields": [["title", "Rechnung Müller & Söhne"], ["tag", "1"], ["tag", "2"]],
		}
		body, content_type = http.compose(request, ("Beleg 1.pdf", b"%PDF-1.7 x"))
		parts = message_from_bytes(
			b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body
		).get_payload()
		found = [
			(part.get_param("name", header="Content-Disposition"), part.get_payload(decode=True))
			for part in parts
		]
		self.assertEqual(
			found,
			[
				("title", "Rechnung Müller & Söhne".encode()),
				("tag", b"1"),
				("tag", b"2"),
				("document", b"%PDF-1.7 x"),
			],
		)
		self.assertEqual(
			(parts[3].get_filename(), parts[3].get_content_type()), ("Beleg 1.pdf", "application/pdf")
		)

	def test_a_raw_file_is_the_body_and_json_has_only_the_fields(self):
		self.assertEqual(
			http.compose({"body": http.RAW, "fields": []}, ("a.bin", b"abc")),
			(b"abc", "application/octet-stream"),
		)
		body, content_type = http.compose(
			{"body": http.JSON, "fields": [["name", 'RE "1"'], ["total", "119,00"]]}, None
		)
		self.assertEqual(
			(json.loads(body), content_type), ({"name": 'RE "1"', "total": "119,00"}, "application/json")
		)


class JoinTest(TestCase):
	def test_a_path_lies_below_the_base_url(self):
		base = "https://archive.example.com/api"
		self.assertEqual(http.join(base, "documents/post/"), f"{base}/documents/post/")
		self.assertEqual(http.join(base + "/", "/documents"), f"{base}/documents")
		self.assertEqual(http.join(base, ""), base)
		self.assertEqual(http.join(base, "RE%2F2026%2F1"), f"{base}/RE%2F2026%2F1")

	def test_a_path_that_leads_elsewhere_is_refused(self):
		base = "https://archive.example.com/api"
		for path in ("../admin", "a/../../b", "a/./b", "%2e%2E/b", "a?token=1", "a#b", "a b", "a\\b", "a\nb"):
			with self.subTest(path=path):
				self.assertIsNone(http.join(base, path))


class AuthenticationTest(HttpTestCase):
	def endpoint(self, **values) -> dict:
		return {"base_url": self.url, "authentication": "No Authentication", "secret": None, **values}

	def test_each_kind_of_authentication_as_a_header(self):
		self.assertEqual(http.authentication(self.endpoint()), {})
		self.assertEqual(
			http.authentication(
				self.endpoint(
					authentication="Header Secret", header_name="Authorization", secret=HEADER_VALUE
				)
			),
			{"Authorization": "Token example-1"},
		)
		self.assertEqual(
			http.authentication(
				self.endpoint(authentication="Basic", username="muster", secret=PASSWORD_VALUE)
			),
			{"Authorization": "Basic bXVzdGVyOnDDpHNzd29yZC0x"},
		)

	def test_a_token_is_asked_for_and_told_to_the_mask(self):
		self.service.answers.append((200, {}, json.dumps({"access_token": ISSUED}).encode()))
		masked = []
		found = http.authentication(
			self.endpoint(
				authentication="OAuth2 Client Credentials",
				token_url=f"{self.url}/token",
				client_id="versandbote",
				secret=CLIENT_VALUE,
				scope="upload",
			),
			masked.append,
		)
		self.assertEqual((found, masked), ({"Authorization": f"Bearer {ISSUED}"}, [ISSUED]))
		((path, headers, body),) = self.service.requests
		self.assertEqual((path, body), ("/token", b"grant_type=client_credentials&scope=upload"))
		self.assertEqual(headers["Authorization"], "Basic dmVyc2FuZGJvdGU6ZXhhbXBsZS1zZWNyZXQtMQ==")

	def test_an_address_that_gives_no_token_hands_nothing_over(self):
		values = {
			"authentication": "OAuth2 Client Credentials",
			"token_url": f"{self.url}/token",
			"client_id": "versandbote",
			"secret": CLIENT_VALUE,
		}
		for status, answer in (
			(401, b"{}"),
			(200, b"not json"),
			(200, b"[]"),
			(200, b'{"access_token": ""}'),
			(200, b'{"access_token": 5}'),
		):
			with self.subTest(status=status, answer=answer), self.assertRaises(http.NotHandedOver) as raised:
				self.service.answers.append((status, {}, answer))
				http.authentication(self.endpoint(**values))
			self.assertEqual(raised.exception.code, "http_no_token")


class MessagesTest(TestCase):
	def test_every_code_has_a_message(self):
		self.assertEqual(sorted(messages.HTTP_PROBLEMS), sorted(http.CODES))
