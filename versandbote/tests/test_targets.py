"""What a Dispatch Target may hold, read without Frappe: a base URL of http or https with a host and nothing a secret
could hide in, what each kind of authentication needs, the boundary a channel compares an address against, and the
masking of every secret in an error text."""

import base64
from unittest import TestCase

from versandbote import messages
from versandbote.core.targets import (
	AUTHENTICATIONS,
	base_url_problem,
	forms_of,
	leads_elsewhere,
	redact,
	target_problem,
	within,
)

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

	def test_a_target_of_the_http_channel_needs_https_unless_it_allows_http_to_an_internal_host(self):
		inside = {"channel": "http", "base_url": "http://archive:8000/api", "allow_http": 1}
		for url in (
			"http://archive:8000",
			"http://archive.office.svc.cluster.local",
			"http://localhost:8000",
			"http://10.0.0.5",
			"http://[fd00::1]:8000",
			"http://archive.internal",
		):
			with self.subTest(url=url):
				self.assertIsNone(target_problem(inside | {"base_url": url}, False))
				self.assertEqual(
					target_problem({"channel": "http", "base_url": url}, False), "http_not_allowed"
				)
		for url in (
			"http://archive.example.com",
			"http://8.8.8.8",
			"http://169.254.169.254",
			"http://internal.example.com",
		):
			with self.subTest(url=url):
				self.assertEqual(target_problem(inside | {"base_url": url}, False), "http_not_internal")
		self.assertIsNone(target_problem(BASE | {"channel": "http"}, False))
		self.assertIsNone(
			target_problem({"channel": "letter_post", "base_url": "http://post.example.com"}, False)
		)
		token = {
			"channel": "http",
			"base_url": "https://archive.example.com",
			"authentication": "OAuth2 Client Credentials",
			"client_id": "versandbote",
			"token_url": "http://login.example.com/token",
		}
		self.assertEqual(target_problem(token, True), "http_not_allowed")
		self.assertEqual(target_problem({"channel": "http"}, False), "base_url_missing")

	def test_a_target_of_a_secret_address_holds_one_address_and_no_endpoint(self):
		secret = {"channel": "secret_email", "secret_address": "inbox-4711@example.com"}
		self.assertIsNone(target_problem(secret, False))
		self.assertIsNone(target_problem(secret | {"secret_address": "*" * 22}, False))
		for values, code in (
			({"secret_address": ""}, "secret_address_missing"),
			({"secret_address": "inbox"}, "secret_address_invalid"),
			({"secret_address": "a@example.com, b@example.com"}, "secret_address_invalid"),
			({"base_url": "https://archive.example.com"}, "base_url_not_used"),
			({"channel": "letter_post", "base_url": "https://post.example.com"}, "secret_address_not_used"),
		):
			with self.subTest(code=code):
				self.assertEqual(target_problem(secret | values, False), code)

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
			"base_url_missing",
			"base_url_not_used",
			"http_not_allowed",
			"http_not_internal",
			"secret_address_missing",
			"secret_address_invalid",
			"secret_address_not_used",
			"secret_to_enter_again",
		}
		self.assertEqual(set(messages.TARGET_PROBLEMS), codes)


class LeadsElsewhereTest(TestCase):
	"""Whether the secret a target holds would go to another place than the one it was entered for."""

	OAUTH = BASE | {
		"authentication": "OAuth2 Client Credentials",
		"token_url": "https://login.example.com/token",
	}

	def test_another_scheme_host_or_port_is_another_place(self):
		for url in (
			"http://archive.example.com",
			"https://archive.example.net",
			"https://archive.example.com:8443",
			"https://archive.example.com.example.net",
		):
			with self.subTest(url=url):
				self.assertTrue(leads_elsewhere(BASE, {"base_url": url}))
				self.assertTrue(leads_elsewhere({"base_url": url}, BASE))
				self.assertTrue(leads_elsewhere(self.OAUTH, self.OAUTH | {"token_url": url}))

	def test_the_same_place_with_another_path_or_spelling_is_none(self):
		for url in (
			"https://archive.example.com",
			"https://archive.example.com/inbox/",
			"https://ARCHIVE.example.com:443/other",
		):
			with self.subTest(url=url):
				self.assertFalse(leads_elsewhere(BASE, {"base_url": url}))
		self.assertFalse(
			leads_elsewhere(self.OAUTH, self.OAUTH | {"token_url": "https://login.example.com/v2/token"})
		)

	def test_an_address_that_was_cleared_and_is_set_again_is_another_place(self):
		for empty in ("", None):
			with self.subTest(empty=empty):
				self.assertFalse(leads_elsewhere(BASE, {"base_url": empty}))
				self.assertTrue(leads_elsewhere({"base_url": empty}, BASE))
				self.assertTrue(leads_elsewhere(self.OAUTH | {"token_url": empty}, self.OAUTH))

	def test_a_token_address_counts_from_when_the_authentication_uses_it(self):
		unused = self.OAUTH | {"authentication": "Basic"}
		self.assertFalse(leads_elsewhere(unused, unused | {"token_url": "https://login.example.net"}))
		self.assertTrue(leads_elsewhere(unused, self.OAUTH))

	def test_an_unused_address_kept_unread_never_breaks_the_comparison(self):
		broken = {"base_url": "https://[2001:db8::1"}
		self.assertTrue(leads_elsewhere(broken, BASE))
		self.assertFalse(leads_elsewhere(broken, broken))


class RedactTest(TestCase):
	def test_every_secret_is_masked_and_short_ones_are_left(self):
		text = "401 for Token example-secret-0001 and example-secret-0001-long, not abc"
		self.assertEqual(
			redact(text, ["Token example-secret-0001", "example-secret-0001-long", "abc", "", None]),
			"401 for **** and ****, not abc",
		)
		self.assertEqual(redact(None, ["x" * 8]), "")


class FormsTest(TestCase):
	def test_a_secret_in_every_form_it_can_take_in_an_error_text(self):
		self.assertEqual(
			forms_of('pass/0 "1"', "muster"),
			[
				'pass/0 "1"',
				"pass%2F0%20%221%22",
				"pass%2F0+%221%22",
				'pass/0 \\"1\\"',
				'pass\\/0 \\"1\\"',
				base64.b64encode(b'muster:pass/0 "1"').decode(),
			],
		)
		self.assertEqual(forms_of("token-0001"), ["token-0001"] * 5)
		self.assertEqual(forms_of(""), [])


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
