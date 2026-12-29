"""The scripts of the desk, read without a bench: they use only the public API of Frappe's forms and dialogs, never
the internals of the e-mail dialog that a minor release may change."""

import re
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
