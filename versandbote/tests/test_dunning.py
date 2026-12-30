"""Dunning letters on a real ERPNext site with ERPNext's own Dunning: the preset makes one rule and its e-mail
templates once; the rule sends a submitted Dunning only when asked, with its print, to its contact, once per rule;
the caller may pass a print format; check_rule gives the refusal a sending would meet without sending; the rules for
Dunning are offered to the receivables app; and the form of the Dunning shows its dispatch. The receivables app is
not installed here (test_dunning_receivables.py)."""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from versandbote import api, desk, dispatching, presets
from versandbote.tests import helpers
from versandbote.tests.helpers import COMPANY, OTHER_COMPANY, dunning, invoice, store_pdf
from versandbote.tests.pdfs import hybrid_pdf, plain_pdf

setUpModule, tearDownModule = helpers.site_guard()

RULE_GERMAN = "Mahnung per E-Mail (Versandbote Muster GmbH)"


class DunningTest(IntegrationTestCase):
	def setUp(self):
		for patcher in (
			mock.patch("frappe.enqueue"),
			mock.patch("frappe.attach_print", side_effect=helpers.rendered_print),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def load(self, language: str = "de") -> str:
		return presets.load("dunning_email", language, COMPANY, helpers.ACCOUNT)["rule"]

	def test_the_preset_makes_one_rule_on_request_and_its_templates_once(self):
		rule = self.load()
		self.assertEqual(self.load("en"), rule)
		found = frappe.get_doc("Dispatch Rule", rule)
		self.assertEqual(
			(found.document_type, found.event, found.attachment_source, found.print_format, found.title),
			("Dunning", "Manual", "Print Format", None, RULE_GERMAN),
		)
		for name in ("Versandbote: Mahnung per E-Mail", "Versandbote: Dunning by E-Mail"):
			template = frappe.get_doc("Email Template", name)
			self.assertEqual((template.use_html, template.reference_doctype), (1, "Dunning"))
		frappe.db.set_value(
			"Email Template", "Versandbote: Mahnung per E-Mail", "subject", "Geändert {{ name }}"
		)
		self.load()
		self.assertEqual(
			frappe.db.get_value("Email Template", "Versandbote: Mahnung per E-Mail", "subject"),
			"Geändert {{ name }}",
		)

	def test_a_submitted_dunning_is_not_sent_by_itself(self):
		self.load()
		document = dunning(invoice())
		self.assertFalse(frappe.db.exists("Dispatch", {"document_name": document.name}))

	def test_a_dunning_is_sent_once_per_rule_with_its_print_to_its_contact(self):
		rule = self.load()
		bill = invoice()
		document = dunning(bill)
		first = api.send("Dunning", document.name, rule=rule)
		self.assertEqual(first.status, "Queued")
		self.assertEqual(first.subject, f"Offene Rechnungen: {document.name}")
		self.assertIn(bill.name, first.message)
		self.assertEqual([row.address for row in first.recipients if row.kind == "To"], [helpers.CONTACT])
		(attachment,) = first.attachments
		self.assertTrue(attachment.file_name.endswith(".pdf"))
		self.assertEqual(frappe.get_meta("Dunning").default_print_format, helpers.DUNNING_PRINT_FORMAT)
		again = api.send("Dunning", document.name, rule=rule)
		self.assertEqual(again.name, first.name)
		self.assertEqual(frappe.db.count("Dispatch", {"document_name": document.name}), 1)
		self.assertEqual(frappe.db.count("Email Queue", {"reference_name": document.name}), 1)

	def test_the_caller_may_pass_the_print_format_of_the_level(self):
		rule = self.load()
		document = dunning(invoice())
		sent = api.send("Dunning", document.name, rule=rule, print_format=helpers.LEVEL_PRINT_FORMAT)
		self.assertEqual((sent.status, sent.print_format), ("Queued", helpers.LEVEL_PRINT_FORMAT))
		with self.assertRaises(frappe.ValidationError):
			api.send("Dunning", document.name, rule=rule, subject="x")

	def test_the_contact_person_of_a_dunning_comes_before_the_copied_contact_e_mail(self):
		rule = self.load()
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Erika",
				"last_name": "Musterfrau",
				"is_primary_contact": 1,
				"email_ids": [{"email_id": "receivables@example.com", "is_primary": 1}],
				"links": [{"link_doctype": "Customer", "link_name": helpers.CUSTOMER}],
			}
		).insert(ignore_permissions=True)
		document = dunning(invoice())
		self.assertEqual((document.contact_person, document.contact_email), (contact.name, helpers.CONTACT))
		sent = api.send("Dunning", document.name, rule=rule)
		self.assertEqual(
			[row.address for row in sent.recipients if row.kind == "To"], ["receivables@example.com"]
		)

	def test_check_rule_gives_the_refusal_a_sending_would_meet_and_sends_nothing(self):
		rule = self.load()
		document = dunning(invoice())
		draft = dunning(invoice(), submit=False)
		self.assertIsNone(api.check_rule(rule, "Dunning"))
		self.assertIsNone(api.check_rule(rule, "Dunning", document.name))
		self.assertEqual(api.check_rule(rule, "Sales Invoice"), "rule_other_doctype")
		self.assertEqual(api.check_rule(rule, "Dunning", draft.name), "document_draft")
		without_contact = dunning(invoice(contact=None))
		self.assertEqual(api.check_rule(rule, "Dunning", without_contact.name), "no_recipient")
		frappe.db.set_value("Email Template", "Versandbote: Mahnung per E-Mail", "use_html", 0)
		self.assertEqual(api.check_rule(rule, "Dunning", document.name), "template_not_html")
		frappe.db.set_value("Dispatch Rule", rule, "disabled", 1)
		self.assertEqual(api.check_rule(rule, "Dunning"), "rule_disabled")
		self.assertFalse(frappe.db.exists("Dispatch", {"document_type": "Dunning"}))

	def test_check_rule_reports_a_stored_file_that_is_missing_and_a_rule_that_does_not_hold(self):
		stored = helpers.rule(event="Manual")
		bill = invoice()
		self.assertEqual(api.check_rule(stored.name, "Sales Invoice", bill.name), "stored_file_missing")
		other = invoice(company=OTHER_COMPANY)
		self.assertEqual(api.check_rule(stored.name, "Sales Invoice", other.name), "rule_does_not_apply")
		self.assertFalse(frappe.db.exists("Dispatch", {"document_name": other.name}))

	def test_check_rule_answers_with_a_code_where_it_cannot_judge(self):
		rule = self.load()
		document = dunning(invoice())
		self.assertEqual(api.check_rule("no-such-rule", "Dunning", document.name), "rule_unknown")
		self.assertEqual(api.check_rule(None, "Dunning"), "rule_unknown")
		frappe.db.set_value("Dispatch Rule", rule, "condition", "doc.grand_total > 'x'")
		self.assertEqual(api.check_rule(rule, "Dunning", document.name), "condition_error")
		frappe.db.set_value("Dispatch Rule", rule, {"condition": None, "channel": "fax"})
		self.assertEqual(api.check_rule(rule, "Dunning", document.name), "channel_unknown")

	def test_check_rule_answers_for_documents_it_cannot_find_or_may_not_send(self):
		rule = self.load()
		document = dunning(invoice())
		self.assertEqual(api.check_rule(rule, "No Such DocType", document.name), "document_unknown")
		self.assertEqual(api.check_rule(rule, None, document.name), "document_unknown")
		self.assertEqual(api.check_rule(rule, "Sales Invoice", document.name), "document_unknown")
		self.assertEqual(api.check_rule(rule, "Dunning", "MAHN-DOES-NOT-EXIST"), "document_unknown")
		stranger = helpers.make_user("versandbote-check-stranger@example.com", ["Projects User"])
		with helpers.as_user(stranger):
			self.assertEqual(api.check_rule(rule, "Dunning", document.name), "not_permitted")
			self.assertIsNone(api.check_rule(rule, "Dunning", document.name, ignore_permissions=True))

	def test_check_rule_reads_the_stored_file_as_the_sending_does(self):
		stored = helpers.rule(event="Manual", require_einvoice=1)
		bill = invoice()
		store_pdf(bill, plain_pdf())
		self.assertEqual(api.check_rule(stored.name, "Sales Invoice", bill.name), "einvoice_missing")
		store_pdf(bill, hybrid_pdf("An invented invoice"))
		self.assertIsNone(api.check_rule(stored.name, "Sales Invoice", bill.name))
		self.assertEqual(api.send("Sales Invoice", bill.name, rule=stored.name).status, "Queued")
		store_pdf(bill, hybrid_pdf("Another invented invoice"))
		self.assertEqual(api.check_rule(stored.name, "Sales Invoice", bill.name), "stored_file_changed")

	def test_check_rule_and_send_refuse_the_same_documents(self):
		rule = self.load()
		draft = dunning(invoice(), submit=False)
		code = api.check_rule(rule, "Dunning", draft.name)
		with self.assertRaises(frappe.ValidationError) as raised:
			api.send("Dunning", draft.name, rule=rule)
		self.assertEqual(raised.exception.code, code)

	def test_the_rules_for_dunning_are_offered_to_the_receivables_app(self):
		rule = self.load()
		self.assertEqual(api.dunning_rules(), [rule])
		own = frappe.get_doc(
			{"doctype": "Dunning Type", "dunning_type": "Versandbote Reminder", "company": COMPANY}
		).insert(ignore_permissions=True)
		other = frappe.get_doc(
			{
				"doctype": "Dunning Type",
				"dunning_type": "Versandbote Second Reminder",
				"company": OTHER_COMPANY,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(api.dunning_rules(own.name), [rule])
		self.assertEqual(api.dunning_rules(other.name), [])
		frappe.db.set_value("Dispatch Rule", rule, "disabled", 1)
		self.assertEqual(api.dunning_rules(), [])
		self.assertEqual(frappe.get_hooks("forderungsbote_dispatch_channels"), ["email"])

	def test_the_form_of_the_dunning_offers_the_rule_and_shows_its_dispatch(self):
		rule = self.load()
		document = dunning(invoice())
		(entry,) = desk.rules_for("Dunning", document.name)
		self.assertEqual((entry["rule"], entry["dispatch"]), (rule, None))
		sent = desk.send_by_rule("Dunning", document.name, rule)
		(entry,) = desk.rules_for("Dunning", document.name)
		self.assertEqual((entry["dispatch"], entry["status"]), (sent["name"], "Queued"))

	def test_the_title_of_a_rule_for_who_may_read_it(self):
		rule = self.load()
		self.assertEqual(api.rule_title(rule), RULE_GERMAN)
		self.assertIsNone(api.rule_title("no-such-rule"))
		self.assertIsNone(api.rule_title(None))
		stranger = helpers.make_user("versandbote-title-stranger@example.com", ["Projects User"])
		with helpers.as_user(stranger):
			self.assertIsNone(api.rule_title(rule))
		clerk = helpers.make_user("versandbote-title-clerk@example.com", ["Accounts User"])
		with helpers.as_user(clerk):
			self.assertEqual(api.rule_title(rule), RULE_GERMAN)
			self.assertEqual(api.dunning_rule_options(), [{"value": rule, "label": RULE_GERMAN}])
		self.assertEqual(api.dunning_rule_options(), [{"value": rule, "label": RULE_GERMAN}])
		frappe.get_doc(
			{"doctype": "User Permission", "user": clerk, "allow": "Company", "for_value": OTHER_COMPANY}
		).insert(ignore_permissions=True)
		frappe.clear_cache(user=clerk)
		with helpers.as_user(clerk):
			self.assertIsNone(api.rule_title(rule))
			self.assertEqual(api.dunning_rule_options(), [])
		frappe.db.set_value("Dispatch Rule", rule, "document_type", "Versandbote Gone DocType")
		frappe.clear_cache(user=clerk)
		with helpers.as_user(stranger):
			self.assertIsNone(api.rule_title(rule))
		self.assertEqual(api.rule_title(rule), RULE_GERMAN)

	def test_a_field_the_tests_did_not_make_survives_their_cleanup(self):
		# Fields without the mark of the tests stand for those a real app made.
		for name in ("Sales Invoice-sepa_mandate", "Mode of Payment-sepa_direct_debit"):
			frappe.db.set_value("Custom Field", name, "description", "Made by another app.")
		frappe.clear_cache(doctype="Sales Invoice")
		with mock.patch.dict(helpers.MADE_STAND_INS, clear=True):
			helpers.make_direct_debit_declaration()
			self.assertEqual(helpers.MADE_STAND_INS, {})
			helpers.remove_stand_ins()
		self.assertEqual(
			frappe.db.get_value("Custom Field", "Sales Invoice-sepa_mandate", "description"),
			"Made by another app.",
		)
		self.assertTrue(frappe.db.has_column("Sales Invoice", "sepa_mandate"))

	def test_a_marked_field_a_killed_run_left_is_removed_before_the_next_run_makes_its_own(self):
		self.assertTrue(
			frappe.db.get_value("Custom Field", "Sales Invoice-sepa_mandate", "description").startswith(
				helpers.STAND_IN_MARK
			)
		)
		frappe.db.set_value("Custom Field", "Sales Invoice-sepa_mandate", "label", "Left Behind")
		with mock.patch.dict(helpers.MADE_STAND_INS, clear=True):
			helpers.make_stand_ins()
			self.assertIn(("Sales Invoice", "sepa_mandate"), helpers.MADE_STAND_INS)
		self.assertEqual(
			frappe.db.get_value("Custom Field", "Sales Invoice-sepa_mandate", "label"), "SEPA Mandate"
		)

	def test_a_broken_channel_of_another_app_does_not_stop_the_desk(self):
		frappe.cache.delete_value(desk.BROKEN_CHANNEL_LOGGED)
		bootinfo = frappe._dict()
		with mock.patch.object(desk.registry, "channels", side_effect=ValueError("broken channel")):
			desk.boot(bootinfo)
			desk.boot(frappe._dict())
		self.assertEqual(bootinfo.versandbote_channel_labels, {})
		self.assertIsInstance(bootinfo.versandbote_doctypes, list)
		(logged,) = frappe.get_all("Error Log", filters={"error": ("like", "%broken channel%")}, pluck="name")
		frappe.delete_doc("Error Log", logged, ignore_permissions=True, force=True)
		frappe.cache.delete_value(desk.BROKEN_CHANNEL_LOGGED)

	def test_describe_names_the_interface_and_its_functions(self):
		described = api.describe()
		self.assertEqual((described["app"], described["interface"]), ("versandbote", 1))
		self.assertIn("check_rule", described["functions"])


def two_invoice_dunning(first, second, *, language: str | None = None):
	"""A submitted Dunning with the overdue rows of two invoices of the customer."""
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

	made = create_dunning(first.name, ignore_permissions=True)
	for row in create_dunning(second.name, ignore_permissions=True).overdue_payments:
		made.append("overdue_payments", row.as_dict(no_default_fields=True))
	made.posting_date = helpers.DUNNING_DATE
	if language:
		made.language = language
	made.insert(ignore_permissions=True)
	made.submit()
	return made


class RulesOnRequestTest(IntegrationTestCase):
	def setUp(self):
		for patcher in (
			mock.patch("frappe.enqueue"),
			mock.patch("frappe.attach_print", side_effect=helpers.rendered_print),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_a_rule_on_submit_next_to_a_rule_on_request_is_named_and_warned_about(self):
		rule = presets.load("dunning_email", "de", COMPANY, helpers.ACCOUNT)["rule"]
		self.assertIsNone(api.check_rule(rule, "Dunning"))
		frappe.local.message_log = []
		by_itself = helpers.rule(
			title="Dunning on submit",
			document_type="Dunning",
			email_template="Versandbote: Mahnung per E-Mail",
			attachment_source="Print Format",
		)
		self.assertTrue(any("on request" in str(message) for message in frappe.local.message_log))
		self.assertEqual(api.check_rule(rule, "Dunning"), "another_rule_sends_by_itself")
		self.assertEqual(
			api.rules_sending_by_itself(rule), [{"name": by_itself.name, "title": "Dunning on submit"}]
		)
		document = dunning(invoice())
		self.assertEqual(api.check_rule(rule, "Dunning", document.name), "another_rule_sends_by_itself")
		self.assertEqual(api.rules_sending_by_itself(rule, "Versandbote Gone DocType", document.name), [])
		self.assertEqual(api.rules_sending_by_itself(rule, "Dunning", "MAHN-DOES-NOT-EXIST"), [])
		self.assertEqual(api.rules_sending_by_itself("no-such-rule"), [])
		stranger = helpers.make_user("versandbote-conditions-stranger@example.com", ["Projects User"])
		with helpers.as_user(stranger):
			self.assertEqual(api.rules_sending_by_itself(rule, "Dunning", document.name), [])
			self.assertEqual(
				[
					row["name"]
					for row in api.rules_sending_by_itself(
						rule, "Dunning", document.name, ignore_permissions=True
					)
				],
				[] if api.rule_title(by_itself.name) is None else [by_itself.name],
			)
		frappe.db.set_value("Dispatch Rule", by_itself.name, "company", OTHER_COMPANY)
		self.assertEqual(api.rules_sending_by_itself(rule, "Dunning", document.name), [])
		self.assertIsNone(api.check_rule(rule, "Dunning", document.name))

	def test_a_rule_that_sends_by_itself_is_neither_offered_nor_passes_the_check(self):
		rule = presets.load("dunning_email", "de", COMPANY, helpers.ACCOUNT)["rule"]
		by_itself = helpers.rule(
			title="Dunning on submit",
			document_type="Dunning",
			email_template="Versandbote: Mahnung per E-Mail",
			attachment_source="Print Format",
		)
		self.assertEqual(api.dunning_rules(), [rule])
		self.assertEqual(api.check_rule(by_itself.name, "Dunning"), "rule_sends_by_itself")
		self.assertEqual(
			api.check_rule(helpers.rule(title="Invoice").name, "Sales Invoice"), "rule_sends_by_itself"
		)


class LinkedAttachmentsTest(IntegrationTestCase):
	def setUp(self):
		for patcher in (
			mock.patch("frappe.enqueue"),
			mock.patch("frappe.attach_print", side_effect=helpers.rendered_print),
		):
			patcher.start()
			self.addCleanup(patcher.stop)
		self.rule = frappe.get_doc(
			"Dispatch Rule", presets.load("dunning_email", "de", COMPANY, helpers.ACCOUNT)["rule"]
		)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def switch_on(self, **values):
		(row,) = self.rule.linked_attachments
		row.update({"enabled": 1, **values})
		self.rule.save()

	def test_the_preset_offers_the_invoices_switched_off(self):
		(row,) = self.rule.linked_attachments
		self.assertEqual(
			(row.enabled, row.table_field, row.link_field, row.source, row.file_field),
			(0, "overdue_payments", "sales_invoice", "Stored File from Field", "invoice_pdf"),
		)
		document = two_invoice_dunning(invoice(), invoice())
		self.assertEqual(len(api.send("Dunning", document.name, rule=self.rule.name).attachments), 1)

	def test_the_prints_of_two_invoices_go_with_the_dunning(self):
		self.switch_on(source="Print Format", file_field=None, print_format=helpers.PRINT_FORMAT)
		first, second = invoice(), invoice()
		document = two_invoice_dunning(first, second)
		sent = api.send("Dunning", document.name, rule=self.rule.name)
		self.assertEqual(sent.status, "Queued")
		self.assertEqual(
			[row.file_name for row in sent.attachments],
			[f"{document.name}.pdf", f"{first.name}.pdf", f"{second.name}.pdf"],
		)
		self.assertEqual(len({row.sha256 for row in sent.attachments}), 3)

	def test_the_stored_pdfs_of_two_invoices_with_their_e_invoices(self):
		self.switch_on(require_einvoice=1)
		first, second = invoice(), invoice()
		store_pdf(first, hybrid_pdf("First invented invoice"))
		document = two_invoice_dunning(first, second)
		self.assertEqual(api.check_rule(self.rule.name, "Dunning", document.name), "stored_file_missing")
		waiting = api.send("Dunning", document.name, rule=self.rule.name)
		self.assertEqual(waiting.status, "Waiting")
		store_pdf(second, plain_pdf())
		dispatching.process(waiting.name)
		self.assertEqual(
			frappe.db.get_value("Dispatch", waiting.name, "error"),
			"The stored PDF contains no embedded e-invoice.",
		)
		store_pdf(second, hybrid_pdf("Second invented invoice"))
		self.assertIsNone(api.check_rule(self.rule.name, "Dunning", document.name))
		sent = api.retry(waiting.name)
		self.assertEqual((sent.status, len(sent.attachments)), ("Queued", 3))

	def test_a_stored_pdf_of_an_invoice_must_be_the_one_its_own_dispatch_handed_over(self):
		self.switch_on()
		helpers.rule(title="Invoice on submit")
		first = invoice()
		store_pdf(first, hybrid_pdf("First invented invoice"))
		(own,) = frappe.get_all("Dispatch", filters={"document_name": first.name}, pluck="name")
		dispatching.process(own)
		self.assertEqual(frappe.db.get_value("Dispatch", own, "status"), "Queued")
		store_pdf(first, hybrid_pdf("Another invented invoice"))
		document = two_invoice_dunning(first, invoice(contact=helpers.CONTACT))
		sent = api.send("Dunning", document.name, rule=self.rule.name)
		self.assertEqual(sent.status, "Failed")
		self.assertIn("not the one an earlier dispatch handed over", sent.error)

	def test_the_recipients_of_a_failed_or_ended_dispatch_follow_its_attempt(self):
		from versandbote.channels import email

		document = two_invoice_dunning(invoice(), invoice())
		with mock.patch.object(email.CHANNEL, "send", side_effect=RuntimeError("The mail server refused.")):
			failed = api.send("Dunning", document.name, rule=self.rule.name)
		self.assertEqual(failed.status, "Failed")
		self.assertEqual({row.status for row in failed.recipients}, {"Failed"})
		sent = api.retry(failed.name)
		self.assertEqual({row.status for row in sent.recipients}, {"Queued"})
		dispatching.end(sent, "document_cancelled")
		ended = frappe.get_doc("Dispatch", sent.name)
		self.assertEqual({row.status for row in ended.recipients}, {"Not Sent"})

	def test_a_linked_invoice_the_sender_may_not_read_is_refused(self):
		self.switch_on(source="Print Format", file_field=None, print_format=helpers.PRINT_FORMAT)
		document = two_invoice_dunning(invoice(), invoice())
		allowed = frappe.has_permission

		def without_invoices(doctype, *args, **kwargs):
			return doctype != "Sales Invoice" and allowed(doctype, *args, **kwargs)

		with mock.patch.object(dispatching.frappe, "has_permission", side_effect=without_invoices):
			self.assertEqual(
				api.check_rule(self.rule.name, "Dunning", document.name), "linked_document_not_readable"
			)

	def test_attachments_larger_than_one_mail_are_refused(self):
		self.switch_on()
		first, second = invoice(), invoice()
		store_pdf(first, hybrid_pdf("First invented invoice"))
		store_pdf(second, hybrid_pdf("Second invented invoice"))
		document = two_invoice_dunning(first, second)
		with mock.patch.object(dispatching, "LARGEST_MAIL", 100):
			self.assertEqual(
				api.check_rule(self.rule.name, "Dunning", document.name), "attachments_too_large"
			)
			sent = api.send("Dunning", document.name, rule=self.rule.name)
		self.assertEqual(sent.status, "Failed")
		self.assertIn("larger than one e-mail may carry", sent.error)

	def test_a_regional_language_takes_the_template_of_its_base_language(self):
		self.assertEqual(
			dispatching.template_for(self.rule, frappe._dict(language="en-US")),
			"Versandbote: Dunning by E-Mail",
		)
		self.assertEqual(
			dispatching.template_for(self.rule, frappe._dict(language="fr")),
			"Versandbote: Mahnung per E-Mail",
		)

	def test_a_dunning_in_english_gets_the_english_template(self):
		document = two_invoice_dunning(invoice(), invoice(), language="en")
		sent = api.send("Dunning", document.name, rule=self.rule.name)
		self.assertEqual(sent.email_template, "Versandbote: Dunning by E-Mail")
		self.assertTrue(sent.subject.startswith("Outstanding invoices"))
		german = two_invoice_dunning(invoice(), invoice(), language="de")
		self.assertEqual(
			api.send("Dunning", german.name, rule=self.rule.name).email_template,
			"Versandbote: Mahnung per E-Mail",
		)


class DispatchesTest(IntegrationTestCase):
	def setUp(self):
		for patcher in (
			mock.patch("frappe.enqueue"),
			mock.patch("frappe.attach_print", side_effect=helpers.rendered_print),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_the_dispatches_of_a_document_newest_first_for_who_may_read_it(self):
		rule = presets.load("dunning_email", "de", COMPANY, helpers.ACCOUNT)["rule"]
		document = dunning(invoice())
		self.assertEqual(api.dispatches("Dunning", document.name), [])
		first = api.send("Dunning", document.name, rule=rule)
		frappe.db.set_value("Dispatch", first.name, "status", "Sent")
		again = api.send_again(first.name, "The customer asks for the letter again.")
		found = api.dispatches("Dunning", document.name)
		self.assertEqual(
			[(row["name"], row["status"]) for row in found],
			[(again.name, again.status), (first.name, "Sent")],
		)
		self.assertEqual(
			(found[1]["rule"], found[1]["rule_title"], found[1]["origin"], found[1]["channel"]),
			(rule, RULE_GERMAN, "Rule", "email"),
		)
		self.assertTrue(found[0]["modified"])
		stranger = helpers.make_user("versandbote-stranger@example.com", ["Projects User"])
		with helpers.as_user(stranger):
			with self.assertRaises(frappe.PermissionError):
				api.dispatches("Dunning", document.name)
			self.assertEqual(len(api.dispatches("Dunning", document.name, ignore_permissions=True)), 2)


class CancelTest(IntegrationTestCase):
	def setUp(self):
		for patcher in (
			mock.patch("frappe.enqueue"),
			mock.patch("frappe.attach_print", side_effect=helpers.rendered_print),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_cancelling_stops_the_queued_e_mail_and_ends_the_dispatch(self):
		rule = presets.load("dunning_email", "de", COMPANY, helpers.ACCOUNT)["rule"]
		document = dunning(invoice())
		sent = api.send("Dunning", document.name, rule=rule)
		queue = sent.attempts[-1].reference_name
		self.assertEqual(frappe.db.get_value("Email Queue", queue, "status"), "Not Sent")
		document.reload()
		document.cancel()
		self.assertEqual(
			frappe.db.get_value("Dispatch", sent.name, ["status", "error"]),
			("Not Sent", "The document is cancelled."),
		)
		self.assertEqual(frappe.db.get_value("Email Queue", queue, "status"), "Error")

	def test_cancelling_a_partly_sent_mail_keeps_who_got_it(self):
		rule = presets.load("dunning_email", "de", COMPANY, helpers.ACCOUNT, "archive@example.com")["rule"]
		document = dunning(invoice())
		sent = api.send("Dunning", document.name, rule=rule)
		queue = sent.attempts[-1].reference_name
		frappe.db.set_value("Email Queue", queue, "status", "Partially Sent")
		frappe.db.set_value(
			"Email Queue Recipient", {"parent": queue, "recipient": helpers.CONTACT}, "status", "Sent"
		)
		document.reload()
		document.cancel()
		ended = frappe.get_doc("Dispatch", sent.name)
		self.assertEqual(ended.status, "Not Sent")
		self.assertEqual(
			{row.address: row.status for row in ended.recipients},
			{helpers.CONTACT: "Sent", "archive@example.com": "Not Sent"},
		)
		self.assertIn("archive@example.com", ended.attempts[-1].error)
		self.assertNotIn(helpers.CONTACT, ended.attempts[-1].error)

	def test_cancelling_ends_a_waiting_dispatch_and_leaves_a_sent_one(self):
		helpers.rule()
		waiting = invoice()
		(name,) = frappe.get_all("Dispatch", filters={"document_name": waiting.name}, pluck="name")
		waiting.reload()
		waiting.cancel()
		self.assertEqual(frappe.db.get_value("Dispatch", name, "status"), "Not Sent")
		sent_invoice = invoice()
		store_pdf(sent_invoice)
		(sent,) = frappe.get_all("Dispatch", filters={"document_name": sent_invoice.name}, pluck="name")
		dispatching.process(sent)
		queue = frappe.get_doc("Dispatch", sent).attempts[-1].reference_name
		frappe.db.set_value("Email Queue", queue, "status", "Sent")
		sent_invoice.reload()
		sent_invoice.cancel()
		self.assertEqual(frappe.db.get_value("Dispatch", sent, "status"), "Queued")
