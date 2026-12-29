"""What a Dispatch Target may hold, read without Frappe: a base URL of http or https with a host and nothing a secret
could hide in, what each kind of authentication needs, the boundary a channel compares an address against, and the
masking of every secret in an error text."""

from unittest import TestCase

from versandbote import messages
from versandbote.core.targets import AUTHENTICATIONS, base_url_problem, redact, target_problem, within

BASE = {"base_url": "https://archive.example.com"}


class BaseUrlTest(TestCase):
	def test_an_address_of_http_or_https_with_a_host(self):
		for url in (
			"https://archive.example.com",
			"https://archive.example.com:8443/inbox/",
			"http://192.0.2.10/upload",
			"https://[2001:db8::1]/inbox",
		):
			with self.subTest(url=url):
				self.assertIsNone(base_url_problem(url))

	def test_each_address_that_is_none_has_its_code(self):
		for url, code in (
			("https://archive.example.com/in box", "base_url_invalid"),
			("https://archive.example.com\\inbox", "base_url_invalid"),
			("https://archive.example.com:99999", "base_url_invalid"),
			("https://archive.example.com:0", "base_url_invalid"),
			("https://[2001:db8::1", "base_url_invalid"),
			("ftp://archive.example.com", "base_url_scheme"),
			("archive.example.com", "base_url_scheme"),
			("https:///inbox", "base_url_host"),
			("https://user:example-password@archive.example.com", "base_url_user_info"),
			("https://archive.example.com/?token=example", "base_url_query"),
			("https://archive.example.com/#part", "base_url_fragment"),
		):
			with self.subTest(url=url):
				self.assertEqual(base_url_problem(url), code)


class AuthenticationTest(TestCase):
	def test_each_kind_with_what_it_needs(self):
		self.assertEqual(
			AUTHENTICATIONS, ("No Authentication", "Header Secret", "Basic", "OAuth2 Client Credentials")
		)
		for values, secret in (
			(BASE | {"authentication": "No Authentication"}, False),
			(BASE, False),
			({}, False),
			(BASE | {"authentication": "Header Secret", "header_name": "Authorization"}, True),
			(BASE | {"authentication": "Basic", "username": "muster"}, True),
			(
				BASE
				| {
					"authentication": "OAuth2 Client Credentials",
					"token_url": "https://login.example.com/token",
					"client_id": "versandbote",
				},
				True,
			),
		):
			with self.subTest(values=values):
				self.assertIsNone(target_problem(values, secret))

	def test_each_problem_has_its_code_and_message(self):
		cases = (
			({"base_url": "ftp://archive.example.com"}, False, "base_url_scheme"),
			(BASE, True, "secret_not_used"),
			(BASE | {"authentication": "Header Secret"}, True, "header_name_missing"),
			(
				BASE | {"authentication": "Header Secret", "header_name": "Authorization: Token"},
				True,
				"header_name_invalid",
			),
			(
				BASE | {"authentication": "Header Secret", "header_name": "Authorization"},
				False,
				"secret_missing",
			),
			(BASE | {"authentication": "Basic"}, True, "username_missing"),
			(
				BASE | {"authentication": "OAuth2 Client Credentials", "client_id": "x"},
				True,
				"token_url_invalid",
			),
			(
				BASE
				| {
					"authentication": "OAuth2 Client Credentials",
					"token_url": "ftp://x.example.com",
					"client_id": "x",
				},
				True,
				"token_url_invalid",
			),
			(
				BASE
				| {"authentication": "OAuth2 Client Credentials", "token_url": "https://login.example.com"},
				True,
				"client_id_missing",
			),
		)
		for values, secret, code in cases:
			with self.subTest(code=code):
				self.assertEqual(target_problem(values, secret), code)
		codes = {code for _values, _secret, code in cases} | {
			"base_url_invalid",
			"base_url_host",
			"base_url_user_info",
			"base_url_query",
			"base_url_fragment",
		}
		self.assertEqual(set(messages.TARGET_PROBLEMS), codes)


class RedactTest(TestCase):
	def test_every_secret_is_masked_and_short_ones_are_left(self):
		text = "401 for Token example-secret-0001 and example-secret-0001-long, not abc"
		self.assertEqual(
			redact(text, ["Token example-secret-0001", "example-secret-0001-long", "abc", "", None]),
			"401 for **** and ****, not abc",
		)
		self.assertEqual(redact(None, ["x" * 8]), "")


class WithinTest(TestCase):
	def test_an_address_below_the_base_at_a_boundary(self):
		base = "https://archive.example.com/inbox"
		self.assertTrue(within(base, "https://archive.example.com/inbox"))
		self.assertTrue(within(base, "https://archive.example.com/inbox/letters/1"))
		self.assertTrue(within("https://archive.example.com/", "https://archive.example.com/any"))
		self.assertFalse(within(base, "https://archive.example.com/inboxes"))
		self.assertFalse(within(base, "https://archive.example.com.example.net/inbox"))
		self.assertFalse(within(base, "http://archive.example.com/inbox"))
		self.assertFalse(within(base, "https://archive.example.com:8443/inbox"))
