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
	"fixtures",
	"after_uninstall",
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
		self.assertEqual(hooks.after_uninstall, ["versandbote.install.after_uninstall"])

	def test_the_app_ships_no_custom_field_property_setter_or_role_file(self):
		"""Custom fields and roles are made by code the tests can see, never shipped as records."""
		for path in APP.rglob("*.json"):
			with self.subTest(file=str(path.relative_to(APP))):
				content = json.loads(path.read_text(encoding="utf-8"))
				for document in content if isinstance(content, list) else [content]:
					self.assertNotIn(document.get("doctype"), {"Custom Field", "Property Setter", "Role"})
					if document.get("doctype") == "DocType":
						self.assertEqual(path.parent.parent, MODULE / "doctype")
