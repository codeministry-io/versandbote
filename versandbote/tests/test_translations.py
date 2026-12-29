"""Every text of the app a user reads has its German row in translations/de.csv: the texts of the block Über
Versandbote, the labels of the menu, the names, labels, descriptions and options of the DocTypes and the texts of the
scripts of the desk, and every message of the server. The app's own name reads the same in both languages."""

import csv
import json
import re
from pathlib import Path
from unittest import TestCase

from versandbote import about, hooks, messages
from versandbote.core import presets

APP = Path(__file__).resolve().parents[1]
TRANSLATIONS = APP / "translations" / "de.csv"
MENU = (
	*APP.glob("versandbote/sidebar/*/*.json"),
	*APP.glob("versandbote/workspace/*/*.json"),
	*APP.glob("dock/*/*.json"),
)
DOCTYPES = APP / "versandbote" / "doctype"
# A text the scripts of the desk translate: __("...") with a literal in double quotes.
SCRIPT_TEXT = re.compile(r'__\(\s*"((?:[^"\\]|\\.)*)"')


def definitions() -> list[dict]:
	found = (json.loads(path.read_text(encoding="utf-8")) for path in DOCTYPES.glob("*/*.json"))
	return [definition for definition in found if definition.get("doctype") == "DocType"]


def doctype_texts() -> set[str]:
	texts = set()
	for definition in definitions():
		texts |= {definition["name"], definition.get("description") or ""}
		for field in definition["fields"]:
			texts |= {field.get("label") or "", field.get("description") or ""}
			if field["fieldtype"] == "Select":
				texts |= set((field.get("options") or "").split("\n"))
	return texts - {""}


def script_texts() -> set[str]:
	return {
		match.encode().decode("unicode_escape")
		for path in APP.rglob("*.js")
		for match in SCRIPT_TEXT.findall(path.read_text(encoding="utf-8"))
	}


def preset_texts() -> set[str]:
	"""The titles of the presets and the label of the field the stored PDF of an invoice lies in."""
	return set(presets.TITLES.values()) | {presets.STORED_FIELD_LABEL}


def rows() -> list[list[str]]:
	with TRANSLATIONS.open(encoding="utf-8", newline="") as file:
		return list(csv.reader(file))


def translations() -> dict[str, str]:
	"""The rows without a context: the text everywhere the app shows it."""
	return {row[0]: row[1] for row in rows() if len(row) == 2}


def in_context() -> dict[tuple[str, str], str]:
	"""The rows with a context, by text and context: Frappe takes them before a row of any app without one."""
	return {(row[0], row[2]): row[1] for row in rows() if len(row) == 3}


def field_labels() -> set[tuple[str, str]]:
	"""Each label of a field of the app's DocTypes with its DocType, the context the desk translates it in."""
	return {
		(field["label"], definition["name"])
		for definition in definitions()
		for field in definition["fields"]
		if field.get("label")
	}


def menu_texts() -> set[str]:
	texts = set()
	for path in MENU:
		document = json.loads(path.read_text(encoding="utf-8"))
		texts |= {document.get("title") or "", document.get("label") or ""}
		texts |= {item.get("label") or item.get("title") or "" for item in document.get("items", [])}
		texts |= {shortcut["label"] for shortcut in document.get("shortcuts", [])}
		texts |= {link["label"] for link in document.get("links", [])}
	return texts - {"", hooks.app_title}


def known() -> set[str]:
	"""Every text of the app that a row may translate."""
	return (
		set(about.TEXTS)
		| menu_texts()
		| doctype_texts()
		| script_texts()
		| set(messages.TEXTS)
		| preset_texts()
	)


class TranslationsTest(TestCase):
	def setUp(self):
		self.german = translations()

	def test_every_text_of_the_block(self):
		self.assertEqual(sorted(set(about.TEXTS) - self.german.keys()), [])

	def test_every_label_of_the_menu(self):
		self.assertTrue(MENU)
		self.assertEqual(sorted(menu_texts() - self.german.keys()), [])

	def test_every_name_label_description_and_option_of_the_doctypes(self):
		self.assertEqual(sorted(doctype_texts() - self.german.keys()), [])

	def test_every_text_of_the_scripts_of_the_desk(self):
		self.assertEqual(sorted(script_texts() - self.german.keys()), [])

	def test_every_message_of_the_server(self):
		self.assertTrue(messages.TEXTS)
		self.assertEqual(sorted(set(messages.TEXTS) - self.german.keys()), [])

	def test_every_title_of_a_preset_and_the_label_of_the_stored_field(self):
		self.assertEqual(sorted(preset_texts() - self.german.keys()), [])

	def test_the_names_of_the_doctypes_in_german(self):
		self.assertEqual(
			[self.german[name] for name in ("Dispatch Rule", "Dispatch")], ["Versandregel", "Versand"]
		)

	def test_every_label_of_a_field_has_a_row_in_the_context_of_its_doctype(self):
		"""The desk translates the label of a field in the context of its DocType; a row there wins over a row without
		context of any other app installed beside this one."""
		self.assertEqual(sorted(field_labels() - in_context().keys()), [])
		self.assertEqual(sorted(in_context().keys() - field_labels()), [])

	def test_no_row_is_empty_or_twice(self):
		found = rows()
		self.assertEqual(
			[row for row in found if len(row) not in (2, 3) or not all(part.strip() for part in row)], []
		)
		self.assertEqual(len(found), len({(row[0], row[2] if len(row) == 3 else "") for row in found}))

	def test_every_row_translates_a_text_of_the_app(self):
		"""A row whose English text the app no longer has is removed with it."""
		self.assertEqual(sorted(self.german.keys() - known()), [])

	def test_a_placeholder_survives_the_translation(self):
		for english, german in self.german.items():
			with self.subTest(text=english):
				for placeholder in ("{0}", "{1}", "{2}"):
					self.assertEqual(english.count(placeholder), german.count(placeholder))
				self.assertEqual(
					sorted(re.findall(r"\{[a-z_]+\}", german)), sorted(re.findall(r"\{[a-z_]+\}", english))
				)

	def test_the_title_of_the_block_is_its_name(self):
		self.assertEqual(self.german[about.TITLE], about.BLOCK)
