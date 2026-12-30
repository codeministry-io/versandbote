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
# dialog with the options given, and prints what happened: the options the composer got, or the message shown.
COMPOSER = """
const vm = require("node:vm");
const fs = require("node:fs");
const [path, opts, state] = process.argv.slice(1);
const seen = [];
class Composer { constructor(options) { seen.push({ composer: options }); } }
const context = {
	frappe: {
		provide: () => {},
		utils: { escape_html: (text) => String(text) },
		boot: { versandbote_dialog_doctypes: ["Sales Invoice"] },
		views: { CommunicationComposer: Composer },
		xcall: (method, args) => { seen.push({ asked: [method, args] }); return Promise.resolve(JSON.parse(state)); },
		msgprint: (message) => seen.push({ message: message.message || message }),
	},
	__: (text) => text,
	$: () => ({ on: () => {} }),
	document: {},
	versandbote: {},
	Set,
};
vm.runInNewContext(fs.readFileSync(path, "utf8"), context);
context.versandbote.wrap_composer();
const parsed = JSON.parse(opts);
parsed.frm = parsed.frm && { doctype: parsed.frm.doctype, docname: parsed.frm.docname, doc: parsed.frm.doc };
new context.frappe.views.CommunicationComposer(parsed);
setTimeout(() => {
	const out = seen.map((entry) => entry.composer
		? { composer: { ...entry.composer, frm: undefined, selected_attachments: entry.composer.selected_attachments && [...entry.composer.selected_attachments] } }
		: entry);
	process.stdout.write(JSON.stringify(out));
}, 0);
"""

INVOICE_FORM = {
	"doctype": "Sales Invoice",
	"docname": "RE-0001",
	"doc": {"contact_email": "buyer@example.com"},
}


def open_dialog(opts: dict, state: dict | None = None) -> list:
	node = shutil.which("node")
	if node is None:
		raise AssertionError("the test runs the form script with node")
	output = subprocess.run(  # noqa: S603 -- node runs the app's own script with a fixed program
		[node, "-e", COMPOSER, str(FORM), json.dumps(opts), json.dumps(state or {})],
		capture_output=True,
		text=True,
		check=True,
	).stdout
	return json.loads(output)


class ComposerTest(TestCase):
	def test_a_governed_document_gets_its_stored_pdf_the_rule_s_recipients_and_no_print(self):
		state = {
			"governed": True,
			"state": "ready",
			"file": "FILE-1",
			"recipients": ["billing-box@example.com"],
		}
		seen = open_dialog({"frm": INVOICE_FORM, "recipients": "buyer@example.com"}, state)
		self.assertEqual(
			seen[0],
			{"asked": ["versandbote.desk.dialog_state", {"doctype": "Sales Invoice", "name": "RE-0001"}]},
		)
		composer = seen[1]["composer"]
		self.assertEqual(
			(composer["attach_document_print"], composer["selected_attachments"], composer["recipients"]),
			(False, ["FILE-1"], "billing-box@example.com"),
		)

	def test_a_draft_or_a_missing_pdf_shows_the_message_and_opens_no_dialog(self):
		for state in ("draft", "stored_file_missing", "stored_file_changed"):
			with self.subTest(state=state):
				seen = open_dialog(
					{"frm": INVOICE_FORM}, {"governed": True, "state": state, "message": f"Not {state}"}
				)
				self.assertEqual(seen[1:], [{"message": f"Not {state}"}])

	def test_an_ungoverned_document_a_reply_and_another_type_keep_frappe_s_dialog(self):
		ungoverned = open_dialog(
			{"frm": INVOICE_FORM, "recipients": "buyer@example.com"}, {"governed": False}
		)
		self.assertEqual([list(entry) for entry in ungoverned], [["asked"], ["composer"]])
		self.assertEqual(ungoverned[1]["composer"]["recipients"], "buyer@example.com")
		self.assertNotIn("attach_document_print", ungoverned[1]["composer"])
		reply = open_dialog({"frm": INVOICE_FORM, "is_a_reply": True, "recipients": "buyer@example.com"})
		self.assertEqual(len(reply), 1)
		self.assertNotIn("asked", reply[0])
		self.assertEqual(reply[0]["composer"]["recipients"], "buyer@example.com")
		other = open_dialog({"frm": {"doctype": "Quotation", "docname": "Q-1", "doc": {}}})
		self.assertEqual([list(entry) for entry in other], [["composer"]])
		without_form = open_dialog({"recipients": "x@example.com"})
		self.assertEqual([list(entry) for entry in without_form], [["composer"]])
