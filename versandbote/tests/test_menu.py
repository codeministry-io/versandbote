"""The menu of the module, read from the files without a bench: the sidebar links the workspace and every list of
the module, each with an icon the desk has; the workspace leads to the same lists; the rail of ERPNext gets one
entry for the sidebar.

ERPNext shapes the sidebar of a module (erpnext/accounts/sidebar/accounts/accounts.json) as links with an icon of
their own, the workspace first. An icon is a symbol of the sprites the desk loads: those of Frappe and ERPNext,
pinned in desk_symbols.txt, and the app's own (app_include_icons in hooks.py).
"""

import csv
import json
from collections import Counter
from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree

from versandbote import hooks

APP = Path(__file__).resolve().parents[1]
MODULE = APP / "versandbote"
SIDEBAR = MODULE / "sidebar" / "versandbote" / "versandbote.json"
WORKSPACE = MODULE / "workspace" / "versandbote" / "versandbote.json"
DOCK = APP / "dock" / "versandbote" / "versandbote.json"
TRANSLATIONS = APP / "translations" / "de.csv"
DESK_SYMBOLS = Path(__file__).with_name("desk_symbols.txt")
# Frappe serves the public folder of an app under this path.
ASSETS = "/assets/versandbote/"
SVG = "{http://www.w3.org/2000/svg}"
# The desk cuts a label after about 22 characters, in the sidebar as on a shortcut card.
LONGEST_LABEL = 20
BLOCK = "Über Versandbote"


def read_json(path: Path) -> dict:
	return json.loads(path.read_text(encoding="utf-8"))


def translations() -> dict[str, str]:
	"""The rows without a context; a row with one translates the label of a field of a DocType."""
	with TRANSLATIONS.open(encoding="utf-8", newline="") as file:
		return {row[0]: row[1] for row in csv.reader(file) if len(row) == 2}


def lists() -> set[str]:
	"""The DocTypes of the module that are not child tables."""
	definitions = (read_json(path) for path in (MODULE / "doctype").glob("*/*.json"))
	return {
		definition["name"]
		for definition in definitions
		if definition.get("doctype") == "DocType" and not definition.get("istable")
	}


def desk_symbols() -> set[str]:
	pinned = {
		line
		for line in DESK_SYMBOLS.read_text(encoding="utf-8").splitlines()
		if line and not line.startswith("#")
	}
	own = {
		symbol.get("id")
		for url in hooks.app_include_icons
		for symbol in ElementTree.parse(APP / "public" / url.removeprefix(ASSETS))
		.getroot()
		.iter(f"{SVG}symbol")
	}
	return pinned | own


def symbol(icon: str) -> str:
	"""The symbol the desk draws for an icon (frappe.utils.icon in frappe/public/js/frappe/utils/utils.js)."""
	return icon if icon.startswith("es-") else f"icon-{icon}"


class SidebarMenuTest(TestCase):
	def setUp(self):
		self.sidebar = read_json(SIDEBAR)
		self.items = self.sidebar["items"]

	def test_links_the_workspace_and_every_list_of_the_module(self):
		offered = {("Workspace", read_json(WORKSPACE)["name"])} | {("DocType", name) for name in lists()}
		linked = {(item["link_type"], item["link_to"]) for item in self.items if item["type"] == "Link"}
		self.assertEqual(sorted(offered - linked), [], "missing from the sidebar")
		self.assertEqual(sorted(linked - offered), [], "not of the app")

	def test_starts_with_the_workspace(self):
		self.assertEqual(
			(self.items[0]["link_type"], self.items[0]["link_to"]),
			("Workspace", read_json(WORKSPACE)["name"]),
		)
		self.assertEqual({item["type"] for item in self.items}, {"Link"})

	def test_names_each_entry_once_with_its_own_icon_the_desk_has(self):
		targets = Counter((item["link_type"], item["link_to"]) for item in self.items)
		self.assertEqual([target for target, count in targets.items() if count > 1], [])
		icons = Counter(item.get("icon") for item in self.items)
		self.assertEqual([icon for icon, count in icons.items() if count > 1], [])
		symbols = desk_symbols()
		self.assertEqual(
			[item["label"] for item in self.items if symbol(item.get("icon") or "") not in symbols],
			[],
			"no icon, or one that no sprite of the desk has",
		)

	def test_belongs_to_the_module_of_the_app(self):
		self.assertEqual(
			{key: self.sidebar[key] for key in ("name", "module", "app", "standard")},
			{"name": "Versandbote", "module": "Versandbote", "app": "versandbote", "standard": 1},
		)

	def test_every_label_reads_short_in_german(self):
		name = read_json(WORKSPACE)["name"]
		german = translations() | {name: name}
		labels = [item["label"] for item in self.items]
		self.assertEqual(
			sorted(label for label in labels if label not in german), [], "no German row in de.csv"
		)
		self.assertEqual([german[label] for label in labels if len(german[label]) > LONGEST_LABEL], [])


class DockTest(TestCase):
	def test_the_rail_of_erpnext_gets_one_entry_for_the_sidebar(self):
		dock = read_json(DOCK)
		self.assertEqual(
			{key: dock[key] for key in ("name", "app", "mount_on", "standard", "user")},
			{"name": "versandbote", "app": "versandbote", "mount_on": "erpnext", "standard": 1, "user": ""},
		)
		(entry,) = dock["items"]
		self.assertEqual((entry["link_type"], entry["link_to"]), ("Sidebar", read_json(SIDEBAR)["name"]))

	def test_the_header_of_the_sidebar_shows_the_icon_of_the_entry_on_the_rail(self):
		"""The desk draws the icon of the dock's entry in the header of the sidebar (frappe.get_module_icon)."""
		(entry,) = read_json(DOCK)["items"]
		self.assertEqual(read_json(SIDEBAR)["header_icon"], entry["icon"])
		self.assertIn(symbol(entry["icon"]), desk_symbols())


class WorkspaceMenuTest(TestCase):
	def setUp(self):
		self.workspace = read_json(WORKSPACE)
		self.blocks = json.loads(self.workspace["content"])

	def test_leads_to_the_list_of_each_doctype_of_the_module(self):
		shortcuts = {
			shortcut["link_to"]
			for shortcut in self.workspace["shortcuts"]
			if shortcut["type"] == "DocType" and shortcut.get("doc_view") == "List"
		}
		cards = {
			link["link_to"]
			for link in self.workspace["links"]
			if link["type"] == "Link" and link["link_type"] == "DocType"
		}
		self.assertEqual(shortcuts | cards, lists())
		self.assertEqual(shortcuts & cards, set())

	def test_every_row_fills_the_twelve_columns_of_the_desk(self):
		self.assertEqual(sum(block["data"]["col"] for block in self.blocks) % 12, 0)

	def test_shows_every_shortcut_and_card_it_defines(self):
		shown = {block["data"].get("shortcut_name") for block in self.blocks if block["type"] == "shortcut"}
		self.assertEqual(shown, {shortcut["label"] for shortcut in self.workspace["shortcuts"]})
		cards = {block["data"].get("card_name") for block in self.blocks if block["type"] == "card"}
		self.assertEqual(
			cards, {link["label"] for link in self.workspace["links"] if link["type"] == "Card Break"}
		)

	def test_the_links_of_a_card_carry_the_labels_and_icons_of_the_sidebar(self):
		sidebar = {item["link_to"]: item for item in read_json(SIDEBAR)["items"]}
		links = self.workspace["links"]
		for index, card in enumerate(links):
			if card["type"] != "Card Break":
				continue
			entries = links[index + 1 : index + 1 + card["link_count"]]
			self.assertEqual({link["type"] for link in entries}, {"Link"})
			for link in entries:
				with self.subTest(link=link["link_to"]):
					self.assertEqual(
						(link["label"], link["icon"]),
						(sidebar[link["link_to"]]["label"], sidebar[link["link_to"]]["icon"]),
					)

	def test_is_a_public_workspace_of_the_module_with_an_icon_the_desk_has(self):
		self.assertEqual(
			{key: self.workspace[key] for key in ("name", "label", "title", "module", "public", "standard")},
			{
				"name": "Versandbote",
				"label": "Versandbote",
				"title": "Versandbote",
				"module": "Versandbote",
				"public": 1,
				"standard": 1,
			},
		)
		self.assertIn(symbol(self.workspace["icon"]), desk_symbols())

	def test_the_block_about_the_app_stays_at_the_bottom(self):
		self.assertEqual(self.blocks[-1]["type"], "custom_block")
		self.assertEqual(self.blocks[-1]["data"]["custom_block_name"], BLOCK)

	def test_every_label_reads_in_german(self):
		labels = [shortcut["label"] for shortcut in self.workspace["shortcuts"]]
		labels += [link["label"] for link in self.workspace["links"]]
		self.assertEqual(sorted(set(labels) - translations().keys()), [])
