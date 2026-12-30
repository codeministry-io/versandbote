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


# Runs the form script with a stand-in for Frappe's composer that models its structure: the dialog's primary button
# is hidden and calls send_action when clicked, whether disabled or not, and the composer's own Send button clicks
# it; set_values restores the last unsent draft asynchronously. The script opens the dialog once or more, clicks the
# composer's Send at the moments asked for, and prints a log.
COMPOSER = """
const vm = require("node:vm");
const fs = require("node:fs");
const [path, opts, state, times, plan] = process.argv.slice(1);
const log = [];
const answer = JSON.parse(state);
const steps = JSON.parse(plan || "{}");
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
// Frappe's dialog is a Bootstrap modal: hide() is ignored while the modal is still being shown, and shown.bs.modal
// fires once the showing ends, after steps.shown milliseconds.
class Wrapper {
	constructor(dialog) { this.dialog = dialog; this.handlers = {}; this.modal = { _isTransitioning: true }; }
	data(key) { return key === "bs.modal" ? this.modal : undefined; }
	one(event, handler) { (this.handlers[event] = this.handlers[event] || []).push(handler); return this; }
	trigger(event) { const handlers = this.handlers[event] || []; this.handlers[event] = []; handlers.forEach((h) => h()); }
}
class Dialog {
	constructor(composer) {
		this.values = {};
		this.display = false;
		this.primary_disabled = false;
		this.alert = null;
		this.primary_action = () => composer.send_action();
		this.$wrapper = new Wrapper(this);
		setTimeout(() => {
			this.$wrapper.modal._isTransitioning = false;
			this.display = true;
			this.$wrapper.trigger("shown.bs.modal");
		}, steps.shown || 0);
	}
	set_value(field, value) { this.values[field] = value; return Promise.resolve(); }
	get_value(field) { return this.values[field]; }
	disable_primary_action() { this.primary_disabled = true; }
	enable_primary_action() { this.primary_disabled = false; }
	hide() {
		if (this.$wrapper.modal._isTransitioning) { log.push({ hide_ignored: true }); return; }
		this.display = false;
		this.$wrapper.trigger("hidden.bs.modal");
	}
	show() { this.display = true; }
	set_alert(text) { this.alert = text; }
}
class SendButton {
	constructor() { this.disabled = false; }
	prop(name, value) { if (name === "disabled") this.disabled = value; return this; }
}
class Composer {
	constructor(options) {
		Object.assign(this, options);
		this.dialog = new Dialog(this);
		this.dialog.values.recipients = options.recipients;
		this.dialog.values.attach_document_print = options.attach_document_print === false ? 0 : 1;
		this.selected_attachments = new Set();
		this.send_buttons = new SendButton();
		this.$composer = { find: () => this.send_buttons };
		log.push({ built: true });
		this.set_values();
	}
	async set_values() {
		await wait(steps.restore || 0);
		if (steps.restored) {
			this.dialog.values.attach_document_print = 1;
			this.dialog.values.recipients = steps.restored;
		}
		log.push({ restored: true });
	}
	render_attachment_rows() {}
	clear_cache() { log.push({ cache_cleared: true }); }
	as_recipient_list(value) { return String(value || "").split(",").map((v) => v.trim()).filter(Boolean); }
	send_action() {
		log.push({ sent: { print: this.dialog.values.attach_document_print, recipients: this.dialog.values.recipients, selected: [...this.selected_attachments] } });
	}
	click_send() { this.dialog.primary_action(); }
}
const context = {
	frappe: {
		provide: () => {},
		utils: { escape_html: (text) => String(text) },
		boot: { versandbote_dialog_doctypes: ["Sales Invoice"] },
		views: { CommunicationComposer: Composer },
		xcall: async (method, args) => {
			log.push({ asked: [method, args] });
			await wait(answer.delay || 0);
			if (answer.fail) throw new Error("offline");
			return answer;
		},
		msgprint: (message) => log.push({ message: message.message || message }),
	},
	__: (text) => text,
	$: () => ({ on: () => {} }),
	document: {},
	versandbote: {},
	Set,
	Promise,
	setTimeout,
};
vm.runInNewContext(fs.readFileSync(path, "utf8"), context);
const parsed = JSON.parse(opts);
const snapshot = (composer) => ({
	dialog: Boolean(composer && composer.dialog),
	sendable: composer.versandbote_state === undefined ? true : composer.versandbote_state === "ready",
	buttons_disabled: composer.send_buttons.disabled,
	display: composer.dialog.display,
	print: composer.dialog.values.attach_document_print,
	recipients: composer.dialog.values.recipients,
	selected: [...composer.selected_attachments],
	alert: composer.dialog.alert,
});
(async () => {
	const made = [];
	for (let i = 0; i < Number(times || 1); i++) {
		const options = { ...parsed };
		options.frm = parsed.frm && { doctype: parsed.frm.doctype, docname: parsed.frm.docname, doc: parsed.frm.doc };
		const composer = new context.frappe.views.CommunicationComposer(options);
		made.push(composer);
		log.push({ returned: snapshot(composer) });
	}
	if (steps.click_before) made[0].click_send();
	await wait(Math.max(answer.delay || 0, steps.restore || 0, steps.shown || 0) + 20);
	if (steps.click_after) made[0].click_send();
	log.push({
		after: snapshot(made[0]),
		same: made.every((composer) => composer === made[0]),
		kept: Object.keys(context.versandbote.open_composers).length,
	});
	if (steps.reopen) {
		const again = new context.frappe.views.CommunicationComposer({ ...parsed, frm: made[0].frm });
		log.push({ reopened: again !== made[0] });
	}
	process.stdout.write(JSON.stringify(log));
})();
"""

INVOICE_FORM = {
	"doctype": "Sales Invoice",
	"docname": "RE-0001",
	"doc": {"contact_email": "buyer@example.com"},
}
READY = {"governed": True, "state": "ready", "file": "FILE-1", "recipients": ["billing-box@example.com"]}


def open_dialog(opts: dict, state: dict | None = None, times: int = 1, plan: dict | None = None) -> list:
	node = shutil.which("node")
	if node is None:
		raise AssertionError("the test runs the form script with node")
	output = subprocess.run(  # noqa: S603 -- node runs the app's own script with a fixed program
		[
			node,
			"-e",
			COMPOSER,
			str(FORM),
			json.dumps(opts),
			json.dumps(state or {}),
			str(times),
			json.dumps(plan or {}),
		],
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
		self.assertEqual(
			(returned["dialog"], returned["sendable"], returned["buttons_disabled"]), (True, False, True)
		)
		(after,) = entries(log, "after")
		self.assertEqual(
			(
				after["print"],
				after["selected"],
				after["recipients"],
				after["sendable"],
				after["buttons_disabled"],
			),
			(0, ["FILE-1"], ["billing-box@example.com"], True, False),
		)

	def test_the_composer_s_own_send_refuses_before_the_answer_and_sends_after_it(self):
		log = open_dialog(
			{"frm": INVOICE_FORM, "recipients": "buyer@example.com"},
			READY | {"delay": 30},
			plan={"click_before": True, "click_after": True},
		)
		sent = entries(log, "sent")
		self.assertEqual(
			sent, [{"print": 0, "recipients": ["billing-box@example.com"], "selected": ["FILE-1"]}]
		)
		self.assertEqual(len(entries(log, "message")), 1)

	def test_the_composer_s_own_send_refuses_after_a_failed_check_and_after_a_closing_answer(self):
		failed = open_dialog({"frm": INVOICE_FORM}, {"fail": True}, plan={"click_after": True})
		self.assertEqual(entries(failed, "sent"), [])
		(after,) = entries(failed, "after")
		self.assertEqual(
			(after["display"], after["sendable"], after["buttons_disabled"]), (True, False, True)
		)
		self.assertTrue(after["alert"])
		closed = open_dialog(
			{"frm": INVOICE_FORM},
			{"governed": True, "state": "draft", "message": "Not a draft"},
			plan={"click_after": True},
		)
		self.assertEqual(entries(closed, "sent"), [])

	def test_the_answer_wins_over_a_restored_draft_whichever_comes_last(self):
		for answer_delay, restore_delay in ((0, 30), (30, 0)):
			with self.subTest(answer=answer_delay, restore=restore_delay):
				log = open_dialog(
					{"frm": INVOICE_FORM, "recipients": "buyer@example.com"},
					READY | {"delay": answer_delay},
					plan={"restore": restore_delay, "restored": "restored@example.com"},
				)
				(after,) = entries(log, "after")
				self.assertEqual(
					(after["print"], after["recipients"], after["selected"]),
					(0, ["billing-box@example.com"], ["FILE-1"]),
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
				self.assertEqual((after["display"], after["sendable"]), (False, False))
				self.assertEqual(entries(log, "message"), [f"Not {state}"])

	def test_a_not_ready_answer_closes_the_panel_also_while_it_is_still_being_shown(self):
		for shown in (0, 40):
			with self.subTest(shown=shown):
				log = open_dialog(
					{"frm": INVOICE_FORM},
					{"governed": True, "state": "stored_file_missing", "message": "The PDF is missing."},
					plan={"shown": shown, "reopen": True},
				)
				(after,) = entries(log, "after")
				self.assertEqual((after["display"], after["sendable"]), (False, False))
				self.assertEqual(entries(log, "message"), ["The PDF is missing."])
				self.assertEqual(entries(log, "cache_cleared"), [True])
				self.assertEqual(next(entry["kept"] for entry in log if "after" in entry), 0)
				self.assertEqual(entries(log, "reopened"), [True])

	def test_two_quick_clicks_open_one_dialog(self):
		log = open_dialog({"frm": INVOICE_FORM}, READY, times=2, plan={"shown": 40})
		self.assertEqual(len(entries(log, "built")), 1)
		self.assertEqual(len(entries(log, "asked")), 1)
		self.assertTrue(log[-1]["same"])

	def test_undo_send_a_reply_another_type_and_an_uncovered_document_keep_frappe_s_dialog(self):
		undo = open_dialog(
			{"frm": INVOICE_FORM, "recipients": "a@example.com", "attachments": ["FILE-9"]},
			READY,
			plan={"click_after": True},
		)
		self.assertEqual(entries(undo, "asked"), [])
		self.assertEqual(entries(undo, "sent")[0]["recipients"], "a@example.com")
		reply = open_dialog({"frm": INVOICE_FORM, "is_a_reply": True, "recipients": "buyer@example.com"})
		self.assertEqual(entries(reply, "asked"), [])
		other = open_dialog({"frm": {"doctype": "Quotation", "docname": "Q-1", "doc": {}}})
		self.assertEqual(entries(other, "asked"), [])
		uncovered = open_dialog(
			{"frm": INVOICE_FORM, "recipients": "buyer@example.com"},
			{"governed": False},
			plan={"click_after": True},
		)
		(after,) = entries(uncovered, "after")
		self.assertEqual(
			(after["print"], after["sendable"], after["recipients"]), (1, True, "buyer@example.com")
		)
		self.assertEqual(
			entries(uncovered, "sent"), [{"print": 1, "recipients": "buyer@example.com", "selected": []}]
		)
