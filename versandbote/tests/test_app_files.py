"""The app as bench installs it, read from the files without a bench: its package data, its version and its hooks."""

import json
import re
import tomllib
from pathlib import Path
from unittest import TestCase

from versandbote import __version__, hooks

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent
MODULE = APP / "versandbote"
BREAKS = {"Section Break", "Column Break", "Tab Break"}
# PEP 440: a release X.Y.Z, or the development version X.Y.Z.devN before it.
VERSION = re.compile(r"\d+\.\d+\.\d+(?:\.dev\d+)?")
# The hooks the app sets. Every other hook would change what a user sees beyond the app's own menu and DocTypes.
HOOKS = {
	"app_name",
	"app_title",
	"app_publisher",
	"app_description",
	"app_email",
	"app_license",
	"required_apps",
	"app_include_icons",
	"app_include_js",
	"extend_bootinfo",
	"override_whitelisted_methods",
	"forderungsbote_dispatch_channels",
	"forderungsbote_dispatch_rules",
	"fixtures",
	"after_install",
	"after_migrate",
	"has_permission",
	"permission_query_conditions",
	"before_uninstall",
	"after_uninstall",
	"doc_events",
	"scheduler_events",
	"versandbote_channels",
}


class PackageTest(TestCase):
	def setUp(self):
		self.project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

	def test_names_the_app_its_licence_and_the_versions_of_frappe_and_erpnext(self):
		project = self.project["project"]
		self.assertEqual(project["name"], "versandbote")
		self.assertEqual(project["license"], "AGPL-3.0-or-later")
		self.assertEqual(project["dynamic"], ["version"])
		self.assertEqual(project["requires-python"], ">=3.14")
		self.assertEqual(project["dependencies"], [])
		self.assertEqual(
			self.project["tool"]["bench"]["frappe-dependencies"],
			{"frappe": ">=16.0.0,<17.0.0", "erpnext": ">=16.0.0,<17.0.0"},
		)
		self.assertEqual(self.project["build-system"]["build-backend"], "flit_core.buildapi")

	def test_the_version_is_a_pep_440_version(self):
		self.assertIsNotNone(VERSION.fullmatch(__version__))

	def test_the_package_is_the_only_python_package_of_the_repository(self):
		"""flit builds the package named like the project."""
		packages = sorted(path.parent.name for path in ROOT.glob("*/__init__.py"))
		self.assertEqual(packages, ["versandbote"])

	def test_every_test_file_without_frappe_runs_without_a_bench(self):
		"""A test module that imports no Frappe is listed in testpaths, so that `pytest --cov` runs it."""
		listed = set(self.project["tool"]["pytest"]["ini_options"]["testpaths"])
		without_frappe = {
			f"versandbote/tests/{path.name}"
			for path in (APP / "tests").glob("test_*.py")
			if not re.search(r"^(?:import frappe|from frappe\b)", path.read_text(encoding="utf-8"), re.M)
		}
		self.assertEqual(sorted(without_frappe - listed), [])
		self.assertEqual(sorted(listed - without_frappe), [])


class HooksTest(TestCase):
	def test_name_the_app_and_need_erpnext(self):
		self.assertEqual((hooks.app_name, hooks.app_title), ("versandbote", "Versandbote"))
		self.assertEqual(hooks.app_publisher, "encircle360 GmbH")
		self.assertEqual(hooks.app_license, "AGPL-3.0-or-later")
		self.assertEqual(hooks.required_apps, ["frappe/erpnext"])
		self.assertEqual((APP / "modules.txt").read_text(encoding="utf-8"), "Versandbote\n")

	def test_the_app_sets_only_the_hooks_it_needs(self):
		names = {name for name in vars(hooks) if not name.startswith("_")}
		self.assertEqual(sorted(names - HOOKS), [])
		self.assertEqual(sorted(HOOKS - names), [])
		self.assertEqual(
			hooks.fixtures, [{"dt": "Custom HTML Block", "filters": [["name", "=", "Über Versandbote"]]}]
		)
		self.assertEqual(hooks.after_install, ["versandbote.install.after_install"])
		self.assertEqual(hooks.after_migrate, ["versandbote.install.after_migrate"])
		self.assertEqual(hooks.before_uninstall, ["versandbote.install.before_uninstall"])
		self.assertEqual(hooks.after_uninstall, ["versandbote.install.after_uninstall"])

	def test_the_submit_of_any_document_records_the_dispatches_of_its_rules(self):
		"""One hook on the submit and one on the cancel, never one before either, so that nothing of Versandbote can
		stop a submit or a cancel; and the file that brings a stored file."""
		self.assertEqual(
			hooks.doc_events,
			{
				"*": {
					"after_insert": "versandbote.dispatching.on_insert",
					"on_submit": "versandbote.dispatching.on_submit",
					"on_cancel": "versandbote.dispatching.on_cancel",
				},
				"File": {
					"after_insert": "versandbote.dispatching.on_file_inserted",
					"on_update": "versandbote.dispatching.on_file_updated",
				},
			},
		)

	def test_the_sweep_runs_every_five_minutes(self):
		self.assertEqual(hooks.scheduler_events, {"cron": {"*/5 * * * *": ["versandbote.dispatching.sweep"]}})

	def test_the_receivables_app_reads_the_channels_and_the_rules_for_dunning(self):
		self.assertEqual(hooks.forderungsbote_dispatch_channels, ["email"])
		self.assertEqual(hooks.forderungsbote_dispatch_rules, "versandbote.api.dunning_rules")

	def test_the_app_offers_its_channels_through_the_hook_other_apps_use(self):
		self.assertEqual(
			hooks.versandbote_channels,
			[
				"versandbote.channels.email.CHANNEL",
				"versandbote.channels.http.CHANNEL",
				"versandbote.channels.secret_email.CHANNEL",
			],
		)

	def test_the_e_mail_dialog_is_changed_only_through_the_public_hook_of_whitelisted_methods(self):
		self.assertEqual(
			hooks.override_whitelisted_methods,
			{"frappe.core.doctype.communication.email.make": "versandbote.dialog.make"},
		)

	def test_the_form_script_of_every_document_is_the_app_s_own_file(self):
		self.assertEqual(hooks.app_include_js, ["/assets/versandbote/js/versandbote.js"])
		self.assertTrue((APP / "public" / "js" / "versandbote.js").is_file())
		self.assertEqual(hooks.extend_bootinfo, ["versandbote.desk.boot"])

	def test_the_app_brings_the_doctypes_of_the_target_model(self):
		self.assertEqual(
			sorted(
				path.name
				for path in (MODULE / "doctype").iterdir()
				if path.is_dir() and path.name != "__pycache__"
			),
			[
				"dispatch",
				"dispatch_attachment",
				"dispatch_attempt",
				"dispatch_recipient",
				"dispatch_rule",
				"dispatch_rule_field",
				"dispatch_rule_linked_attachment",
				"dispatch_rule_template",
				"dispatch_target",
			],
		)

	def test_a_rule_sends_a_document_once_because_the_rule_key_is_unique(self):
		dispatch = json.loads((MODULE / "doctype" / "dispatch" / "dispatch.json").read_text(encoding="utf-8"))
		(key,) = [field for field in dispatch["fields"] if field["fieldname"] == "rule_key"]
		self.assertEqual((key["unique"], key["no_copy"], key["read_only"]), (1, 1, 1))
		self.assertTrue(dispatch["in_create"])
		for name in ("dispatch", "dispatch_recipient", "dispatch_attachment", "dispatch_attempt"):
			definition = json.loads((MODULE / "doctype" / name / f"{name}.json").read_text(encoding="utf-8"))
			with self.subTest(doctype=name):
				self.assertEqual(
					[
						field["fieldname"]
						for field in definition["fields"]
						if field.get("fieldtype") not in BREAKS and not field.get("read_only")
					],
					[],
				)

	def test_a_dispatch_is_written_by_nobody_and_read_through_its_document(self):
		dispatch = json.loads((MODULE / "doctype" / "dispatch" / "dispatch.json").read_text(encoding="utf-8"))
		self.assertEqual(
			sorted(permission["role"] for permission in dispatch["permissions"]),
			["Desk User", "System Manager", "Versandbote Manager"],
		)
		for permission in dispatch["permissions"]:
			with self.subTest(role=permission["role"]):
				self.assertFalse(
					any(permission.get(right) for right in ("create", "write", "delete", "submit"))
				)
		self.assertEqual(
			hooks.has_permission, {"Dispatch": "versandbote.permissions.has_dispatch_permission"}
		)
		self.assertEqual(
			hooks.permission_query_conditions, {"Dispatch": "versandbote.permissions.dispatch_query"}
		)

	def test_the_text_is_stored_as_handed_over_and_the_condition_written_only_by_a_system_manager(self):
		dispatch = json.loads((MODULE / "doctype" / "dispatch" / "dispatch.json").read_text(encoding="utf-8"))
		fields = {field["fieldname"]: field for field in dispatch["fields"]}
		self.assertEqual(fields["message"]["fieldtype"], "Code")
		self.assertEqual(fields["subject"].get("ignore_xss_filter"), 1)
		rule = json.loads(
			(MODULE / "doctype" / "dispatch_rule" / "dispatch_rule.json").read_text(encoding="utf-8")
		)
		rule_fields = {field["fieldname"]: field for field in rule["fields"]}
		self.assertEqual(rule_fields["condition"]["permlevel"], 1)
		self.assertEqual(
			(rule_fields["email_template"]["fieldtype"], rule_fields["email_template"]["options"]),
			("Link", "Email Template"),
		)
		self.assertNotIn("message", rule_fields)
		self.assertEqual(
			(rule_fields["recipient_field"]["fieldtype"], rule_fields["attachment_field"]["fieldtype"]),
			("Select", "Select"),
		)
		writers = sorted(p["role"] for p in rule["permissions"] if p["permlevel"] == 1 and p.get("write"))
		self.assertEqual(writers, ["System Manager"])

	def test_the_secret_of_a_target_is_a_password_field_and_shown_in_no_list(self):
		target = json.loads(
			(MODULE / "doctype" / "dispatch_target" / "dispatch_target.json").read_text(encoding="utf-8")
		)
		fields = {field["fieldname"]: field for field in target["fields"]}
		self.assertEqual(fields["secret"]["fieldtype"], "Password")
		self.assertFalse(fields["secret"].get("in_list_view") or fields["secret"].get("in_standard_filter"))
		address = fields["secret_address"]
		self.assertEqual(address["fieldtype"], "Password")
		self.assertFalse(address.get("in_list_view") or address.get("in_standard_filter"))
		self.assertEqual(
			fields["authentication"]["options"].split("\n"),
			["No Authentication", "Header Secret", "Basic", "OAuth2 Client Credentials"],
		)
		self.assertEqual(target["autoname"], "hash")
		self.assertEqual(
			sorted(permission["role"] for permission in target["permissions"]),
			["System Manager", "Versandbote Manager"],
		)
		self.assertFalse(any(permission.get("delete") for permission in target["permissions"]))

	def test_the_app_ships_no_custom_field_property_setter_or_role_file(self):
		"""Custom fields and roles are made by code the tests can see, never shipped as records."""
		for path in APP.rglob("*.json"):
			with self.subTest(file=str(path.relative_to(APP))):
				content = json.loads(path.read_text(encoding="utf-8"))
				for document in content if isinstance(content, list) else [content]:
					self.assertNotIn(document.get("doctype"), {"Custom Field", "Property Setter", "Role"})
					if document.get("doctype") == "DocType":
						self.assertEqual(path.parent.parent, MODULE / "doctype")
