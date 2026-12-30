"""The scripts of the desk, read without a bench: they use only the public API of Frappe's forms and dialogs, never
the internals of the e-mail dialog that a minor release may change."""

import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import TestCase

APP = Path(__file__).resolve().parents[1]
FORM = APP / "public" / "js" / "versandbote.js"
# Internals of Frappe's e-mail dialog (frappe/public/js/frappe/views/communication.js) and of the form.
INTERNALS = ("email_doc", "data-file-name", "cscript", "compose_mail")
# The one part of Frappe's e-mail dialog the form script uses, wrapped in one place: its constructor and the
# options it takes, since Frappe offers no hook before the dialog opens.
COMPOSER_PARTS = ("CommunicationComposer", "selected_attachments")


class ScriptsTest(TestCase):
	def test_no_script_reaches_into_the_internals_of_the_desk(self):
		for path in APP.rglob("*.js"):
			with self.subTest(script=str(path.relative_to(APP))):
				source = path.read_text(encoding="utf-8")
				self.assertEqual([name for name in INTERNALS if name in source], [])

	def test_only_the_form_script_touches_the_constructor_of_the_dialog(self):
		for path in APP.rglob("*.js"):
			source = path.read_text(encoding="utf-8")
			with self.subTest(script=str(path.relative_to(APP))):
				used = [name for name in COMPOSER_PARTS if name in source]
				self.assertEqual(used, list(COMPOSER_PARTS) if path == FORM else [])

	def test_the_form_script_listens_to_the_refresh_of_every_form_and_calls_only_the_app(self):
		source = FORM.read_text(encoding="utf-8")
		self.assertIn('$(document).on("form-refresh"', source)
		self.assertEqual(
			sorted(set(re.findall(r'"(versandbote\.[a-z_.]+)"', source))),
			[
				"versandbote.desk.dialog_state",
				"versandbote.desk.retry",
				"versandbote.desk.rules_for",
				"versandbote.desk.send_by_rule",
			],
		)
		self.assertIn("frappe.boot.versandbote_doctypes", source)

	def test_every_method_a_script_calls_is_whitelisted(self):
		desk = (APP / "desk.py").read_text(encoding="utf-8")
		for path in APP.rglob("*.js"):
			for method in re.findall(r'"versandbote\.desk\.([a-z_]+)"', path.read_text(encoding="utf-8")):
				with self.subTest(method=method):
					self.assertRegex(desk, rf"@frappe\.whitelist\([^)]*\)\ndef {method}\(")


# Runs the form script with the few parts of the desk it touches stubbed, and prints the note line of a dispatch.
NOTE_LINE = """
const vm = require("node:vm");
const fs = require("node:fs");
const [path, rule] = process.argv.slice(1);
const escape = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const context = {
	frappe: { provide: () => {}, utils: { escape_html: escape } },
	__: (text, args) => (args || []).reduce((out, arg, i) => out.replace(`{${i}}`, arg), text),
	$: () => ({ on: () => {} }),
	document: {},
	versandbote: {},
};
vm.runInNewContext(fs.readFileSync(path, "utf8"), context);
process.stdout.write(context.versandbote.dispatch_line(JSON.parse(rule)));
"""


class NoteTest(TestCase):
	def test_each_dispatch_in_the_note_is_an_escaped_link_to_it(self):
		node = shutil.which("node")
		self.assertIsNotNone(node, "the test runs the form script with node")
		rule = {"title": 'Invoice <b>"A&B"</b>', "dispatch": "DSP 1/<x>", "status": "Failed"}
		line = subprocess.run(  # noqa: S603 -- node runs the app's own script with a fixed program
			[node, "-e", NOTE_LINE, str(FORM), json.dumps(rule)], capture_output=True, text=True, check=True
		).stdout
		self.assertEqual(
			line,
			'<a href="/app/dispatch/DSP%201%2F%3Cx%3E">Invoice &#60;b&#62;&#34;A&#38;B&#34;&#60;/b&#62;</a>: Failed',
		)


# Runs the form script with a stand-in for Frappe's composer and the few parts of the desk it touches, opens the
# dialog once or more with the options given, and prints a log: what the server was asked, what each constructor
# call returned at once, and what the composer and its dialog looked like before and after the server answered.
COMPOSER = """
const vm = require("node:vm");
const fs = require("node:fs");
const [path, opts, state, times] = process.argv.slice(1);
const log = [];
class Dialog {
	constructor() { this.values = {}; this.display = true; this.send = true; this.alert = null; }
	set_value(field, value) { this.values[field] = value; }
	get_value(field) { return this.values[field]; }
	disable_primary_action() { this.send = false; }
	enable_primary_action() { this.send = true; }
	hide() { this.display = false; }
	show() { this.display = true; }
	set_alert(text) { this.alert = text; }
}
class Composer {
	constructor(options) {
		Object.assign(this, options);
		this.dialog = new Dialog();
		this.dialog.values.recipients = options.recipients;
		this.dialog.values.attach_document_print = options.attach_document_print === false ? 0 : 1;
		this.selected_attachments = new Set();
		log.push({ built: true });
	}
	render_attachment_rows() { this.rendered = true; }
	as_recipient_list(value) { return String(value || "").split(",").map((v) => v.trim()).filter(Boolean); }
}
const answer = JSON.parse(state);
const context = {
	frappe: {
		provide: () => {},
		utils: { escape_html: (text) => String(text) },
		boot: { versandbote_dialog_doctypes: ["Sales Invoice"] },
		views: { CommunicationComposer: Composer },
		xcall: (method, args) => {
			log.push({ asked: [method, args] });
			return answer.fail ? Promise.reject(new Error("offline")) : Promise.resolve(answer);
		},
		msgprint: (message) => log.push({ message: message.message || message }),
	},
	__: (text) => text,
	$: () => ({ on: () => {} }),
	document: {},
	versandbote: {},
	Set,
	Promise,
};
vm.runInNewContext(fs.readFileSync(path, "utf8"), context);
const parsed = JSON.parse(opts);
const snapshot = (composer) => ({
	dialog: composer && Boolean(composer.dialog),
	send: composer && composer.dialog && composer.dialog.send,
	display: composer && composer.dialog && composer.dialog.display,
	print: composer && composer.dialog && composer.dialog.values.attach_document_print,
	recipients: composer && composer.dialog && composer.dialog.values.recipients,
	selected: composer && composer.selected_attachments && [...composer.selected_attachments],
	alert: composer && composer.dialog && composer.dialog.alert,
});
const made = [];
for (let i = 0; i < Number(times || 1); i++) {
	const options = { ...parsed };
	options.frm = parsed.frm && { doctype: parsed.frm.doctype, docname: parsed.frm.docname, doc: parsed.frm.doc };
	const composer = new context.frappe.views.CommunicationComposer(options);
	made.push(composer);
	log.push({ returned: snapshot(composer) });
}
setTimeout(() => {
	log.push({ after: snapshot(made[0]), same: made.every((composer) => composer === made[0]) });
	process.stdout.write(JSON.stringify(log));
}, 0);
"""

INVOICE_FORM = {
	"doctype": "Sales Invoice",
	"docname": "RE-0001",
	"doc": {"contact_email": "buyer@example.com"},
}
READY = {"governed": True, "state": "ready", "file": "FILE-1", "recipients": ["billing-box@example.com"]}


def open_dialog(opts: dict, state: dict | None = None, times: int = 1) -> list:
	node = shutil.which("node")
	if node is None:
		raise AssertionError("the test runs the form script with node")
	output = subprocess.run(  # noqa: S603 -- node runs the app's own script with a fixed program
		[node, "-e", COMPOSER, str(FORM), json.dumps(opts), json.dumps(state or {}), str(times)],
		capture_output=True,
		text=True,
		check=True,
	).stdout
	return json.loads(output)


def entries(log: list, kind: str) -> list:
	return [entry[kind] for entry in log if kind in entry]


class ComposerTest(TestCase):
	def test_the_composer_is_built_at_once_and_gets_the_stored_pdf_once_the_server_answers(self):
		log = open_dialog({"frm": INVOICE_FORM, "recipients": "buyer@example.com"}, READY)
		self.assertEqual(
			entries(log, "asked"),
			[["versandbote.desk.dialog_state", {"doctype": "Sales Invoice", "name": "RE-0001"}]],
		)
		(returned,) = entries(log, "returned")
		self.assertEqual((returned["dialog"], returned["send"]), (True, False))
		(after,) = entries(log, "after")
		self.assertEqual(
			(after["print"], after["selected"], after["recipients"], after["send"], after["display"]),
			(0, ["FILE-1"], ["billing-box@example.com"], True, True),
		)

	def test_recipients_a_caller_set_are_kept(self):
		log = open_dialog({"frm": INVOICE_FORM, "recipients": "chosen@example.com"}, READY)
		(after,) = entries(log, "after")
		self.assertEqual((after["recipients"], after["selected"]), ("chosen@example.com", ["FILE-1"]))

	def test_a_draft_or_a_missing_pdf_closes_the_dialog_and_shows_the_message(self):
		for state in ("draft", "stored_file_missing", "stored_file_changed", "channel_unknown"):
			with self.subTest(state=state):
				log = open_dialog(
					{"frm": INVOICE_FORM}, {"governed": True, "state": state, "message": f"Not {state}"}
				)
				(after,) = entries(log, "after")
				self.assertEqual((after["display"], after["send"]), (False, False))
				self.assertEqual(entries(log, "message"), [f"Not {state}"])

	def test_a_failed_answer_says_so_in_the_dialog_and_keeps_sending_blocked(self):
		log = open_dialog({"frm": INVOICE_FORM}, {"fail": True})
		(after,) = entries(log, "after")
		self.assertEqual((after["display"], after["send"]), (True, False))
		self.assertTrue(after["alert"])

	def test_two_quick_clicks_open_one_dialog(self):
		log = open_dialog({"frm": INVOICE_FORM}, READY, times=2)
		self.assertEqual(len(entries(log, "built")), 1)
		self.assertEqual(len(entries(log, "asked")), 1)
		self.assertTrue(log[-1]["same"])

	def test_undo_send_a_reply_another_type_and_an_uncovered_document_keep_frappe_s_dialog(self):
		undo = open_dialog(
			{"frm": INVOICE_FORM, "recipients": "a@example.com", "attachments": ["FILE-9"]}, READY
		)
		self.assertEqual(entries(undo, "asked"), [])
		self.assertEqual(entries(undo, "after")[0]["recipients"], "a@example.com")
		reply = open_dialog({"frm": INVOICE_FORM, "is_a_reply": True, "recipients": "buyer@example.com"})
		self.assertEqual(entries(reply, "asked"), [])
		other = open_dialog({"frm": {"doctype": "Quotation", "docname": "Q-1", "doc": {}}})
		self.assertEqual(entries(other, "asked"), [])
		uncovered = open_dialog({"frm": INVOICE_FORM, "recipients": "buyer@example.com"}, {"governed": False})
		(after,) = entries(uncovered, "after")
		self.assertEqual((after["print"], after["send"], after["recipients"]), (1, True, "buyer@example.com"))
