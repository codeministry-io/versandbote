"""What the desk shows of the app on a site: the workspace with its block Über Versandbote, the sidebar and the
entry on the rail of ERPNext, in English and in German."""

import csv
import json
from pathlib import Path

import frappe
from frappe import _
from frappe.desk.desktop import get_desktop_page
from frappe.desk.doctype.dock.dock import resolve_app_dock
from frappe.desk.doctype.sidebar.sidebar import resolve_sidebar
from frappe.tests import IntegrationTestCase
from frappe.utils.change_log import get_versions

from versandbote import about, about_block
from versandbote.tests.helpers import in_german, make_user, site_guard

setUpModule, tearDownModule = site_guard()

MODULE = "Versandbote"
READER = "versandbote-reader@example.com"
TRANSLATIONS = Path(__file__).resolve().parents[1] / "translations" / "de.csv"
SIDEBAR = Path(__file__).resolve().parents[1] / "versandbote" / "sidebar" / "versandbote" / "versandbote.json"


def german_rows() -> dict[str, str]:
	"""The rows of the German translation without a context."""
	with TRANSLATIONS.open(encoding="utf-8", newline="") as file:
		return {row[0]: row[1] for row in csv.reader(file) if len(row) == 2}


class WorkspaceTest(IntegrationTestCase):
	def test_the_workspace_is_installed_with_the_block(self):
		workspace = frappe.get_doc("Workspace", MODULE)
		self.assertEqual((workspace.module, workspace.public), (MODULE, 1))
		page = get_desktop_page(json.dumps({"name": MODULE, "title": MODULE, "public": 1}))
		self.assertIn(about.BLOCK, [block.label for block in page["custom_blocks"]["items"]])

	def test_the_sidebar_of_the_module_is_installed_and_shown(self):
		sidebar = frappe.get_doc("Sidebar", MODULE)
		self.assertEqual((sidebar.module, sidebar.app, sidebar.standard), (MODULE, "versandbote", 1))
		resolved = resolve_sidebar(MODULE, frappe.session.user)
		self.assertFalse(resolved.computed)
		self.assertEqual(resolved.header_icon, "versandbote-soft")
		shipped = json.loads(SIDEBAR.read_text(encoding="utf-8"))["items"]
		self.assertEqual(
			[(item["link_type"], item["link_to"]) for item in resolved.items],
			[(item["link_type"], item["link_to"]) for item in shipped],
		)

	def test_the_app_brings_its_doctypes_and_role_and_no_custom_field(self):
		self.assertEqual(
			sorted(frappe.get_all("DocType", filters={"module": MODULE}, pluck="name")),
			[
				"Dispatch",
				"Dispatch Attachment",
				"Dispatch Attempt",
				"Dispatch Recipient",
				"Dispatch Rule",
				"Dispatch Rule Field",
				"Dispatch Rule Linked Attachment",
				"Dispatch Rule Template",
				"Dispatch Target",
			],
		)
		self.assertEqual(frappe.get_all("Custom Field", filters={"module": MODULE}, pluck="name"), [])
		self.assertTrue(frappe.db.exists("Role", "Versandbote Manager"))

	def test_every_list_of_the_module_reads_in_german(self):
		with in_german():
			self.assertEqual([_(name) for name in ("Dispatch", "Dispatch Rule")], ["Versand", "Versandregel"])

	def test_the_rail_of_erpnext_leads_to_the_sidebar(self):
		rail = resolve_app_dock("erpnext")
		self.assertIn(("Sidebar", MODULE), [(item.get("link_type"), item.get("link_to")) for item in rail])


class AboutBlockTest(IntegrationTestCase):
	def test_the_endpoint_shows_the_installed_version_and_the_links(self):
		markup = about_block.render()
		self.assertIn(f"Versandbote {get_versions()['versandbote']['version']}", markup)
		for _label, url in about.links("en"):
			with self.subTest(url=url):
				self.assertIn(f'href="{url}"', markup)
		self.assertIn('href="https://encircle360.com/?ref=versandbote"', markup)

	def test_the_endpoint_speaks_the_language_of_the_user(self):
		with in_german():
			markup = about_block.render()
		self.assertIn("Versandbote ist freie Software (AGPL-3.0) der encircle360 GmbH", markup)
		self.assertIn("Ohne Gewähr. Wer sie betreibt", markup)
		for _label, url in about.links("de"):
			with self.subTest(url=url):
				self.assertIn(f'href="{url}"', markup)

	def test_every_text_of_the_block_reads_in_german_on_the_site(self):
		with in_german():
			translated = {text: _(text) for text in about.TEXTS}
		self.assertEqual(translated, {text: german_rows()[text] for text in about.TEXTS})
		self.assertEqual(translated[about.TITLE], about.BLOCK)

	def test_the_block_is_installed_and_open_to_every_user_of_the_desk(self):
		block = frappe.get_doc("Custom HTML Block", about.BLOCK)
		self.assertEqual((block.private, block.roles), (0, []))
		self.assertIn("versandbote.about_block.render", block.script)
		make_user(READER, ["Accounts User"])
		self.assertTrue(frappe.has_permission("Custom HTML Block", "read", about.BLOCK, user=READER))
