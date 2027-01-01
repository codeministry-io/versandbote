"""Dispatch targets on a real ERPNext site: the manager keeps them and nobody deletes one; saving refuses an address
or a header that is not one; the secret is kept encrypted, out of the table, the list and the history; and a channel
that sends to a target gets its endpoint with the secret on the server, while a disabled target or one of another
channel is refused. The channel of the tests stands for a provider of another app (tests/channels.py)."""

import base64
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.password import get_decrypted_password

from versandbote import api, dispatching
from versandbote.channels import registry
from versandbote.tests import channels, helpers
from versandbote.tests.helpers import as_user, invoice, make_user

setUpModule, tearDownModule = helpers.site_guard()

TARGET = "Dispatch Target"
HEADER_VALUE = "Token example-secret-0001"
BASIC_VALUE = "example-pass/0001"
OTHER_VALUE = "other-secret-0002"
ISSUED_VALUE = "access-token-0003"
MANAGER = "versandbote-manager@example.com"
READER = "versandbote-accounts@example.com"
SYSTEM_MANAGER = "versandbote-system-manager@example.com"


def target(**values):
	return frappe.get_doc(
		{
			"doctype": TARGET,
			"title": "Example Archive",
			"channel": channels.UploadChannel.name,
			"base_url": "https://archive.example.com/inbox",
			"authentication": "Header Secret",
			"header_name": "Authorization",
			"secret": HEADER_VALUE,
		}
		| values
	)


GET_HOOKS = frappe.get_hooks


def with_upload_channel(hook: str | None = None, *args, **kwargs):
	"""The hooks of the site, with the channel of the tests offered beside the e-mail channel."""
	found = GET_HOOKS(hook, *args, **kwargs)
	return [*found, channels.HOOK_ENTRY] if hook == registry.HOOK else found


class TargetTest(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_the_manager_keeps_the_targets_and_nobody_deletes_one(self):
		make_user(MANAGER, ["Versandbote Manager"])
		make_user(READER, ["Accounts User"])
		make_user(SYSTEM_MANAGER, ["System Manager"])
		with as_user(MANAGER):
			made = target().insert()
		self.assertNotEqual(made.name, made.title)
		for user in (MANAGER, SYSTEM_MANAGER):
			with self.subTest(user=user):
				self.assertFalse(frappe.has_permission(TARGET, "delete", made.name, user=user))
		self.assertFalse(frappe.has_permission(TARGET, "read", made.name, user=READER))

	def test_saving_refuses_an_address_or_a_header_that_is_not_one(self):
		for values in (
			{"base_url": "ftp://archive.example.com"},
			{"base_url": "https://user:example-password@archive.example.com"},
			{"base_url": "https://archive.example.com/?token=example"},
			{"header_name": "Authorization: Token"},
			{"header_name": ""},
			{"secret": ""},
		):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				target(**values).insert(ignore_permissions=True)
		made = target(authentication="No Authentication", header_name="", secret="").insert(
			ignore_permissions=True
		)
		self.assertFalse(made.get_password("secret", raise_exception=False))
		basic = target(authentication="Basic", header_name="", username="muster").insert(
			ignore_permissions=True
		)
		self.assertEqual(api.target_endpoint(basic.name)["username"], "muster")

	def test_the_secret_is_kept_encrypted_and_shown_nowhere(self):
		made = target().insert(ignore_permissions=True)
		self.assertEqual(api.target_endpoint(made.name)["secret"], HEADER_VALUE)
		self.assertNotIn(HEADER_VALUE, str(frappe.db.get_value(TARGET, made.name, "secret")))
		self.assertNotIn(HEADER_VALUE, str(frappe.get_all(TARGET, fields=["*"])))
		changed = frappe.get_doc(TARGET, made.name)
		changed.update({"title": "Example Archive 2", "secret": "Token example-secret-0002"}).save(
			ignore_permissions=True
		)
		self.assertEqual(api.target_endpoint(made.name)["secret"], "Token example-secret-0002")
		# The document Frappe compares for the history holds asterisks in place of the secret after the save.
		self.assertEqual(changed.secret, "*" * len("Token example-secret-0002"))
		history = str(frappe.get_all("Version", filters={"ref_doctype": TARGET}, fields=["data"]))
		self.assertNotIn("example-secret", history)

	def stored(self, name: str) -> dict:
		return api.target_endpoint(name)

	def test_a_secret_goes_to_no_other_place_than_the_one_it_was_entered_for(self):
		made = target().insert(ignore_permissions=True)
		for url in (
			"https://archive.example.net/inbox",
			"https://archive.example.com:8443/inbox",
			"http://archive.example.com/inbox",
		):
			# As the desk sends the asterisks back, and as a request over REST that names the address only.
			for values in ({"base_url": url}, {"base_url": url, "secret": "*" * len(HEADER_VALUE)}):
				with self.subTest(values=values), self.assertRaises(frappe.ValidationError) as raised:
					frappe.get_doc(TARGET, made.name).update(values).save(ignore_permissions=True)
				self.assertNotIn("example.", str(raised.exception))
		self.assertEqual(self.stored(made.name)["base_url"], "https://archive.example.com/inbox")
		changed = frappe.get_doc(TARGET, made.name)
		changed.update({"base_url": "https://archive.example.net/inbox", "secret": OTHER_VALUE}).save(
			ignore_permissions=True
		)
		endpoint = self.stored(made.name)
		self.assertEqual(
			(endpoint["base_url"], endpoint["secret"]), ("https://archive.example.net/inbox", OTHER_VALUE)
		)

	def test_a_target_saved_again_or_with_another_path_keeps_its_secret(self):
		made = target().insert(ignore_permissions=True)
		for values in ({}, {"title": "Example Archive 2"}, {"base_url": "https://archive.example.com/other"}):
			with self.subTest(values=values):
				frappe.get_doc(TARGET, made.name).update(values).save(ignore_permissions=True)
				self.assertEqual(self.stored(made.name)["secret"], HEADER_VALUE)

	def test_clearing_an_address_or_the_secret_first_is_no_way_around(self):
		made = target(channel="http").insert(ignore_permissions=True)
		# A target of a secret address has no base URL and may keep the secret.
		frappe.get_doc(TARGET, made.name).update(
			{"channel": "secret_email", "secret_address": "inbox-4711@example.com", "base_url": ""}
		).save(ignore_permissions=True)
		back = {"channel": "http", "secret_address": "", "base_url": "https://archive.example.net"}
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(TARGET, made.name).update(back).save(ignore_permissions=True)
		frappe.get_doc(TARGET, made.name).update(
			back | {"secret": "", "authentication": "No Authentication"}
		).save(ignore_permissions=True)
		self.assertIsNone(self.stored(made.name)["secret"])
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(TARGET, made.name).update({"authentication": "Header Secret"}).save(
				ignore_permissions=True
			)

	def test_a_token_address_that_moves_or_comes_into_use_asks_for_the_secret(self):
		oauth = {"authentication": "OAuth2 Client Credentials", "client_id": "versandbote"}
		made = target(**oauth, **{"token_url": "https://login.example.com/token"}).insert(
			ignore_permissions=True
		)
		basic = target(**{"token_url": "https://login.example.net/token"}).insert(ignore_permissions=True)
		for name, values in (
			(made.name, {"token_url": "https://login.example.net/token"}),
			(basic.name, oauth),
		):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				frappe.get_doc(TARGET, name).update(values).save(ignore_permissions=True)
		frappe.get_doc(TARGET, made.name).update({"token_url": "https://login.example.com/v2"}).save(
			ignore_permissions=True
		)
		self.assertEqual(self.stored(made.name)["secret"], HEADER_VALUE)


class ChannelWithTargetTest(IntegrationTestCase):
	def setUp(self):
		channels.CHANNEL.handed.clear()
		channels.CHANNEL.endpoints.clear()
		for patcher in (
			mock.patch("frappe.enqueue"),
			mock.patch.object(registry.frappe, "get_hooks", side_effect=with_upload_channel),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_a_channel_gets_its_target_with_the_endpoint_and_the_dispatch_records_it(self):
		made = target().insert(ignore_permissions=True)
		document = invoice()
		dispatch = api.send(
			"Sales Invoice", document.name, channel="example_upload", subject="x", target=made.name
		)
		self.assertEqual(
			(dispatch.status, dispatch.target, dispatch.recipients[0].address),
			("Sent", made.name, document.name),
		)
		(message,) = channels.CHANNEL.handed
		self.assertEqual(message["target"], made.name)
		self.assertEqual(
			channels.CHANNEL.endpoints,
			[
				{
					"base_url": "https://archive.example.com/inbox",
					"authentication": "Header Secret",
					"header_name": "Authorization",
					"username": None,
					"token_url": None,
					"client_id": None,
					"scope": None,
					"secret": HEADER_VALUE,
				}
			],
		)
		self.assertNotIn(HEADER_VALUE, str(dispatch.as_dict()))

	def test_a_secret_in_the_error_of_a_channel_never_reaches_the_dispatch(self):
		made = target().insert(ignore_permissions=True)
		document = invoice()
		with mock.patch.object(channels.CHANNEL, "send", side_effect=RuntimeError(f"401 for {HEADER_VALUE}")):
			dispatch = api.send(
				"Sales Invoice", document.name, channel="example_upload", subject="x", target=made.name
			)
		self.assertEqual(dispatch.status, "Failed")
		self.assertEqual(dispatch.error, "401 for ****")
		self.assertNotIn("example-secret", str(dispatch.as_dict()))

	def test_every_form_of_the_secret_and_a_registered_token_are_masked(self):
		made = target(authentication="Basic", header_name=None, username="muster", secret=BASIC_VALUE).insert(
			ignore_permissions=True
		)
		other = target(title="Other Archive", secret=OTHER_VALUE).insert(ignore_permissions=True)
		basic = base64.b64encode(b"muster:example-pass/0001").decode()
		token = ISSUED_VALUE

		def failing(message):
			frappe.get_attr("versandbote.api.mask")(token)
			raise RuntimeError(
				f"401 Basic {basic} url=example-pass%2F0001 json=example-pass\\/0001 token={token} other=other-secret-0002"
			)

		document = invoice()
		with (
			mock.patch.object(channels.CHANNEL, "send", side_effect=failing),
			mock.patch(
				"frappe.utils.password.get_decrypted_password", wraps=get_decrypted_password
			) as decrypted,
		):
			dispatch = api.send(
				"Sales Invoice", document.name, channel="example_upload", subject="x", target=made.name
			)
		self.assertEqual(dispatch.status, "Failed")
		self.assertEqual(
			dispatch.error, "401 Basic **** url=**** json=**** token=**** other=other-secret-0002"
		)
		self.assertEqual({call.args[1] for call in decrypted.call_args_list}, {made.name})
		self.assertFalse(getattr(frappe.local, "versandbote_masked", None))
		self.assertTrue(other.name)

	def test_a_token_registered_while_following_or_in_a_step_of_the_sweep_is_masked(self):
		made = target().insert(ignore_permissions=True)
		document = invoice()
		queued = {"status": "Queued", "reference_type": None, "reference_name": None}
		with mock.patch.object(channels.CHANNEL, "send", return_value=queued):
			dispatch = api.send(
				"Sales Invoice", document.name, channel="example_upload", subject="x", target=made.name
			)
		self.assertEqual(dispatch.status, "Queued")

		def status(reference_type, reference_name):
			api.mask(ISSUED_VALUE)
			return {"status": "Failed", "error": f"refused with {ISSUED_VALUE}"}

		with mock.patch.object(channels.CHANNEL, "status", side_effect=status):
			dispatching.follow(dispatch.name)
		self.assertEqual(frappe.db.get_value("Dispatch", dispatch.name, "error"), "refused with ****")

		def failing_step(name):
			api.mask(ISSUED_VALUE)
			raise RuntimeError(f"stopped with {ISSUED_VALUE}")

		with (
			mock.patch.object(dispatching.frappe.db, "rollback"),
			mock.patch.object(dispatching.frappe.db, "commit"),
		):
			dispatching._each_on_its_own([dispatch.name], failing_step)
		(logged,) = frappe.get_all(
			"Error Log",
			filters={"method": "Versandbote", "reference_name": dispatch.name},
			fields=["name", "error"],
		)
		frappe.delete_doc("Error Log", logged.name, ignore_permissions=True, force=True)
		self.assertIn("stopped with ****", logged.error)
		self.assertNotIn(ISSUED_VALUE, logged.error)
		api.mask(ISSUED_VALUE)
		self.assertIsNone(getattr(frappe.local, "versandbote_masked", None))

	def test_a_missing_disabled_or_foreign_target_is_refused(self):
		document = invoice()
		disabled = target(disabled=1).insert(ignore_permissions=True)
		foreign = target(channel="another_upload").insert(ignore_permissions=True)
		for name in (None, foreign.name):
			with self.subTest(target=name), self.assertRaises(frappe.ValidationError):
				api.send("Sales Invoice", document.name, channel="example_upload", subject="x", target=name)
		with self.assertRaises(frappe.ValidationError):
			api.send("Sales Invoice", document.name, channel="email", subject="x", target=disabled.name)
		with self.assertRaises(frappe.ValidationError):
			api.send(
				"Sales Invoice", document.name, channel="example_upload", subject="x", target=disabled.name
			)
		with self.assertRaises(frappe.ValidationError):
			api.target_endpoint(disabled.name)
		self.assertEqual(channels.CHANNEL.handed, [])

	def test_a_rule_of_a_channel_with_targets_names_one_of_its_own(self):
		made = target().insert(ignore_permissions=True)
		values = {
			"event": "Manual",
			"channel": "example_upload",
			"sender_account": None,
			"subject": None,
			"attachment_source": "None",
			"attachment_field": None,
			"bcc": "",
		}
		with self.assertRaises(frappe.ValidationError):
			helpers.rule(**values)
		rule = helpers.rule(**values, target=made.name)
		dispatch = api.send("Sales Invoice", invoice().name, rule=rule.name)
		self.assertEqual((dispatch.status, dispatch.target), ("Sent", made.name))
