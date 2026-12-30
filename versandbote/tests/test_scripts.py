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
INTERNALS = ("CommunicationComposer", "selected_attachments", "email_doc", "data-file-name", "cscript")


class ScriptsTest(TestCase):
	def test_no_script_reaches_into_the_internals_of_the_desk(self):
		for path in APP.rglob("*.js"):
			with self.subTest(script=str(path.relative_to(APP))):
				source = path.read_text(encoding="utf-8")
				self.assertEqual([name for name in INTERNALS if name in source], [])

	def test_the_form_script_listens_to_the_refresh_of_every_form_and_calls_only_the_app(self):
		source = FORM.read_text(encoding="utf-8")
		self.assertIn('$(document).on("form-refresh"', source)
		self.assertEqual(
			sorted(set(re.findall(r'"(versandbote\.[a-z_.]+)"', source))),
			["versandbote.desk.retry", "versandbote.desk.rules_for", "versandbote.desk.send_by_rule"],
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
