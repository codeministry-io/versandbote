"""The e-mail dialog and the form of a document on a real ERPNext site. The dialog's method is reached the way Frappe
reaches it, through its override: Frappe's own check of the right to e-mail comes first; where a rule says so, a
request for a print sends the stored PDF instead and leaves a Dispatch, and is refused while the PDF is not there;
without such a rule the dialog sends its print as Frappe does; an override of an app before Versandbote is handed on
to. The form lists the rules of a document with what they sent, and none for a cancelled document."""

import json
from unittest import mock

import frappe
from frappe.core.doctype.communication import email
from frappe.tests import IntegrationTestCase

from versandbote import api, desk, dialog
from versandbote.tests import helpers
from versandbote.tests.helpers import invoice, rule, store_pdf
from versandbote.tests.pdfs import hybrid_pdf

setUpModule, tearDownModule = helpers.site_guard()

METHOD = "frappe.core.doctype.communication.email.make"


def through_frappe(document, **arguments) -> dict:
	"""The dialog's request, through the method Frappe resolves for it."""
	values = {
		"doctype": document.doctype,
		"name": document.name,
		"content": "<p>Attached.</p>",
		"subject": f"Invoice {document.name}",
		"recipients": helpers.CONTACT,
		"sender": helpers.SENDER,
		"send_email": 1,
		"print_format": helpers.PRINT_FORMAT,
		"attachments": "[]",
	}
	method = frappe.get_attr(frappe.override_whitelisted_method(METHOD))
	return frappe.call(method, **(values | arguments))


def queued_attachments(document) -> list:
	name = frappe.db.get_value(
		"Email Queue", {"reference_name": document.name}, "name", order_by="creation desc"
	)
	return json.loads(frappe.db.get_value("Email Queue", name, "attachments") or "[]")


class DialogTest(IntegrationTestCase):
	def setUp(self):
		patcher = mock.patch("frappe.enqueue")
		patcher.start()
		self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_frappe_resolves_the_dialog_s_method_to_the_wrap_with_the_same_http_methods(self):
		self.assertEqual(frappe.override_whitelisted_method(METHOD), "versandbote.dialog.make")
		allowed = frappe.allowed_http_methods_for_whitelisted_func
		self.assertEqual(allowed[dialog.make], allowed[email.make])

	def test_the_dialog_sends_the_stored_pdf_instead_of_a_print_and_leaves_a_dispatch(self):
		sending = rule(use_in_email_dialog=1)
		document = invoice()
		stored = store_pdf(document, hybrid_pdf())
		result = through_frappe(document)
		attachments = queued_attachments(document)
		self.assertFalse([entry for entry in attachments if entry.get("print_format_attachment")])
		(attachment,) = attachments
		# Frappe attaches a copy of each file to the Communication of the dialog; the copy has the stored content.
		self.assertEqual(frappe.get_doc("File", attachment["fid"]).get_content(), stored.get_content())
		dispatch = frappe.get_doc("Dispatch", {"document_name": document.name, "origin": "E-Mail Dialog"})
		self.assertEqual(
			(dispatch.rule, dispatch.status, dispatch.communication, dispatch.recipients[0].address),
			(sending.name, "Queued", result["name"], helpers.CONTACT),
		)
		self.assertEqual(len(dispatch.attachments), 1)

	def test_a_draft_a_dialog_rule_covers_is_not_sent_with_a_print_or_its_stored_file(self):
		rule(use_in_email_dialog=1)
		draft = invoice(submit=False)
		with self.assertRaises(frappe.ValidationError) as raised:
			through_frappe(draft)
		self.assertIn("draft", str(raised.exception))
		stored = store_pdf(draft, hybrid_pdf())
		with self.assertRaises(frappe.ValidationError):
			through_frappe(draft, print_format=None, attachments=json.dumps([stored.name]))
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": draft.name}))

	def test_a_plain_note_about_a_covered_draft_goes_out(self):
		rule(use_in_email_dialog=1)
		draft = invoice(submit=False)
		through_frappe(draft, print_format=None, content="<p>Please look at this draft.</p>")
		self.assertTrue(frappe.db.exists("Email Queue", {"reference_name": draft.name}))
		self.assertEqual(queued_attachments(draft), [])

	def test_the_print_of_a_draft_no_dialog_rule_covers_goes_out_as_frappe_makes_it(self):
		rule()
		draft = invoice(submit=False)
		through_frappe(draft)
		self.assertTrue(
			[entry for entry in queued_attachments(draft) if entry.get("print_format_attachment")]
		)
		self.assertFalse(frappe.db.exists("Dispatch", {"document_name": draft.name}))

	def test_a_dialog_dispatch_sent_again_goes_as_it_was_written(self):
		rule(use_in_email_dialog=1)
		document = invoice()
		store_pdf(document, hybrid_pdf())
		through_frappe(document, recipients="someone-else@example.com", content="<p>As written.</p>")
		first = frappe.get_doc("Dispatch", {"document_name": document.name, "origin": "E-Mail Dialog"})
		frappe.db.set_value("Dispatch", first.name, "status", "Sent")
		again = api.send_again(first.name, "The customer asks for the mail again.")
		self.assertEqual((again.status, again.from_record), ("Queued", 1))
		self.assertEqual([row.address for row in again.recipients], ["someone-else@example.com"])
		self.assertIn("As written.", again.message)

	def test_the_dialog_refuses_while_the_stored_pdf_is_not_there(self):
		rule(use_in_email_dialog=1)
		document = invoice()
		with self.assertRaises(frappe.ValidationError):
			through_frappe(document)
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": document.name}))

	def test_frappe_s_check_of_the_right_to_e_mail_comes_first(self):
		rule(use_in_email_dialog=1)
		document = invoice()
		reader = helpers.make_user("versandbote-dialog-reader@example.com", ["Projects User"])
		with (
			mock.patch.object(dialog, "dialog_rule") as asked,
			helpers.as_user(reader),
			self.assertRaises(frappe.PermissionError),
		):
			dialog.make(doctype=document.doctype, name=document.name, print_format=helpers.PRINT_FORMAT)
		asked.assert_not_called()

	def test_without_such_a_rule_the_dialog_sends_its_print(self):
		rule()
		document = invoice()
		store_pdf(document)
		through_frappe(document)
		self.assertTrue(
			[entry for entry in queued_attachments(document) if entry.get("print_format_attachment")]
		)
		self.assertFalse(
			frappe.db.exists("Dispatch", {"document_name": document.name, "origin": "E-Mail Dialog"})
		)

	def test_an_override_of_an_app_before_versandbote_is_handed_on_to(self):
		get_hooks, get_attr = frappe.get_hooks, frappe.get_attr
		earlier = mock.Mock(return_value={"name": None})

		def hooks(hook=None, *args, **kwargs):
			if hook == "override_whitelisted_methods":
				return {METHOD: ["other_app.mail.make", "versandbote.dialog.make"]}
			return get_hooks(hook, *args, **kwargs)

		def attr(path):
			return earlier if path == "other_app.mail.make" else get_attr(path)

		with (
			mock.patch.object(frappe, "get_hooks", side_effect=hooks),
			mock.patch.object(frappe, "get_attr", side_effect=attr),
		):
			self.assertIs(dialog.previous_method(), earlier)
		self.assertIs(dialog.previous_method(), email.make)
		rule(use_in_email_dialog=1)
		document = invoice()
		store_pdf(document, hybrid_pdf())
		with mock.patch.object(dialog, "previous_method", return_value=earlier):
			dialog.make(
				doctype=document.doctype, name=document.name, print_format=helpers.PRINT_FORMAT, send_email=1
			)
		self.assertIsNone(earlier.call_args.kwargs["print_format"])
		self.assertEqual(len(earlier.call_args.kwargs["attachments"]), 1)


class FormTest(IntegrationTestCase):
	def setUp(self):
		patcher = mock.patch("frappe.enqueue")
		patcher.start()
		self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_the_form_lists_the_rules_with_what_they_sent_and_sends_by_a_rule(self):
		manual = rule(title="By hand", event="Manual")
		rule(title="Other company", company=helpers.OTHER_COMPANY)
		document = invoice()
		store_pdf(document)
		self.assertEqual(
			[(entry["title"], entry["dispatch"]) for entry in desk.rules_for("Sales Invoice", document.name)],
			[("By hand", None)],
		)
		sent = desk.send_by_rule("Sales Invoice", document.name, manual.name)
		self.assertEqual(sent["status"], "Queued")
		(entry,) = desk.rules_for("Sales Invoice", document.name)
		self.assertEqual((entry["dispatch"], entry["status"]), (sent["name"], "Queued"))
		self.assertEqual(desk.send_by_rule("Sales Invoice", document.name, manual.name)["name"], sent["name"])
		self.assertTrue(entry["may_send_again"])
		clerk = helpers.make_user("versandbote-clerk@example.com", ["Accounts User"])
		with helpers.as_user(clerk):
			(seen,) = desk.rules_for("Sales Invoice", document.name)
		self.assertFalse(seen["may_send_again"])

	def test_a_cancelled_document_offers_no_rule(self):
		rule(title="By hand", event="Manual")
		document = invoice()
		frappe.get_doc("Sales Invoice", document.name).cancel()
		self.assertEqual(desk.rules_for("Sales Invoice", document.name), [])

	def test_the_boot_names_the_document_types_with_a_rule(self):
		rule()
		bootinfo = frappe._dict()
		desk.boot(bootinfo)
		self.assertIn("Sales Invoice", bootinfo.versandbote_doctypes)
		self.assertEqual(bootinfo.versandbote_dialog_doctypes, [])
		rule(title="Dialog", use_in_email_dialog=1, event="Manual")
		desk.boot(bootinfo)
		self.assertEqual(bootinfo.versandbote_dialog_doctypes, ["Sales Invoice"])
		self.assertEqual(
			bootinfo.versandbote_channel_labels,
			{"email": "E-Mail", "http": "HTTP Request", "secret_email": "E-Mail to a Secret Address"},
		)


class DialogStateTest(IntegrationTestCase):
	"""What the desk asks before it opens the e-mail dialog of a document."""

	def setUp(self):
		patcher = mock.patch("frappe.enqueue")
		patcher.start()
		self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_a_document_no_dialog_rule_covers_keeps_frappe_s_dialog(self):
		rule()
		document = invoice()
		self.assertEqual(desk.dialog_state("Sales Invoice", document.name), {"governed": False})
		cancelled = invoice()
		rule(title="Dialog", use_in_email_dialog=1, event="Manual")
		cancelled.cancel()
		self.assertEqual(desk.dialog_state("Sales Invoice", cancelled.name), {"governed": False})

	def test_a_draft_opens_no_dialog(self):
		rule(use_in_email_dialog=1)
		draft = invoice(submit=False)
		state = desk.dialog_state("Sales Invoice", draft.name)
		self.assertEqual((state["governed"], state["state"]), (True, "draft"))
		self.assertIn("made on submit", state["message"])

	def test_a_missing_stored_pdf_opens_no_dialog_and_is_named(self):
		rule(use_in_email_dialog=1)
		document = invoice()
		state = desk.dialog_state("Sales Invoice", document.name)
		self.assertEqual((state["governed"], state["state"]), (True, "stored_file_missing"))
		self.assertIn("Invoice PDF", state["message"])
		self.assertIn("not", state["message"])

	def test_the_dialog_gets_the_stored_pdf_and_the_contact_as_recipient(self):
		rule(use_in_email_dialog=1)
		document = invoice()
		file = store_pdf(document, hybrid_pdf())
		state = desk.dialog_state("Sales Invoice", document.name)
		self.assertEqual(
			(state["governed"], state["state"], state["file"], state["recipients"]),
			(True, "ready", file.name, [helpers.CONTACT]),
		)

	def test_the_rule_s_recipients_win_and_the_contact_is_the_fallback(self):
		rule(
			use_in_email_dialog=1,
			recipient_source="Fixed Addresses",
			recipients="billing-box@example.com",
		)
		document = invoice()
		store_pdf(document, hybrid_pdf())
		self.assertEqual(
			desk.dialog_state("Sales Invoice", document.name)["recipients"], ["billing-box@example.com"]
		)
		frappe.db.set_value(
			"Dispatch Rule",
			{"use_in_email_dialog": 1},
			{"recipient_source": "Document Field", "recipient_field": "po_no", "recipients": None},
		)
		self.assertEqual(desk.dialog_state("Sales Invoice", document.name)["recipients"], [helpers.CONTACT])

	def test_an_unknown_channel_gives_a_state_the_dialog_shows(self):
		rule(use_in_email_dialog=1)
		document = invoice()
		store_pdf(document, hybrid_pdf())
		frappe.db.set_value("Dispatch Rule", {"use_in_email_dialog": 1}, "channel", "fax")
		state = desk.dialog_state("Sales Invoice", document.name)
		self.assertEqual((state["governed"], state["state"]), (True, "channel_unknown"))
		self.assertTrue(state["message"])

	def test_the_rule_of_the_company_comes_before_a_rule_for_every_company_then_the_title(self):
		rule(
			title="B for all",
			use_in_email_dialog=1,
			event="Manual",
			company=None,
			recipient_source="Fixed Addresses",
			recipients="all@example.com",
		)
		rule(
			title="A for all",
			use_in_email_dialog=1,
			event="Manual",
			company=None,
			recipient_source="Fixed Addresses",
			recipients="first@example.com",
		)
		document = invoice()
		store_pdf(document, hybrid_pdf())
		self.assertEqual(
			desk.dialog_state("Sales Invoice", document.name)["recipients"], ["first@example.com"]
		)
		rule(
			title="Z of the company",
			use_in_email_dialog=1,
			event="Manual",
			recipient_source="Fixed Addresses",
			recipients="company@example.com",
		)
		self.assertEqual(
			desk.dialog_state("Sales Invoice", document.name)["recipients"], ["company@example.com"]
		)
		self.assertEqual(dialog.dialog_rule("Sales Invoice", document.name)[0].title, "Z of the company")

	def test_saving_or_deleting_a_rule_clears_the_cached_boot(self):
		frappe.cache.hset("bootinfo", "Administrator", {"versandbote_dialog_doctypes": []})
		made = rule(title="Dialog", use_in_email_dialog=1, event="Manual")
		self.assertIsNone(frappe.cache.hget("bootinfo", "Administrator"))
		frappe.cache.hset("bootinfo", "Administrator", {"versandbote_dialog_doctypes": ["Sales Invoice"]})
		frappe.delete_doc("Dispatch Rule", made.name, ignore_permissions=True, force=True)
		self.assertIsNone(frappe.cache.hget("bootinfo", "Administrator"))

	def test_only_who_may_e_mail_the_document_is_told(self):
		rule(use_in_email_dialog=1)
		document = invoice()
		stranger = helpers.make_user("versandbote-dialog-stranger@example.com", ["Projects User"])
		with helpers.as_user(stranger), self.assertRaises(frappe.PermissionError):
			desk.dialog_state("Sales Invoice", document.name)
