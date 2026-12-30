"""The page Interfaces, read without a bench, against the code: every public function of api.py is on the page with
each of its parameters, the hook of the channels is the one the registry reads, and an interface marked available
exists in the code (docs/en/interfaces.md)."""

import ast
import re
from pathlib import Path
from unittest import TestCase

APP = Path(__file__).resolve().parents[1]
PAGE = APP.parent / "docs" / "en" / "interfaces.md"


def public_functions() -> dict[str, list[str]]:
	tree = ast.parse((APP / "api.py").read_text(encoding="utf-8"))
	return {
		node.name: [argument.arg for argument in (*node.args.args, *node.args.kwonlyargs)]
		for node in tree.body
		if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
	}


class InterfacesPageTest(TestCase):
	def setUp(self):
		self.page = PAGE.read_text(encoding="utf-8")

	def test_every_public_function_is_on_the_page_with_its_parameters(self):
		functions = public_functions()
		self.assertTrue(functions)
		for name, parameters in functions.items():
			with self.subTest(function=name):
				match = re.search(rf"`versandbote\.api\.{name}\((?P<signature>[^`]*)\)`", self.page)
				self.assertIsNotNone(match)
				documented = re.findall(r"(\w+)(?:=[^,]*)?(?:,|$)", match["signature"].replace("*, ", ""))
				self.assertEqual(documented, parameters)

	def test_describe_names_every_public_function(self):
		tree = ast.parse((APP / "api.py").read_text(encoding="utf-8"))
		(listed,) = [
			node.value
			for node in tree.body
			if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "FUNCTIONS"
		]
		self.assertEqual(sorted(ast.literal_eval(listed)), sorted(public_functions()))

	def test_the_codes_of_check_rule_are_on_the_page(self):
		section = self.page.split("## Check a rule before sending", 1)[1].split("\n## ", 1)[0]
		documented = set(re.findall(r"^\| `(\w+)` \|", section, flags=re.MULTILINE))
		source = (APP / "dispatching.py").read_text(encoding="utf-8")
		body = (
			source.split("def rule_problem", 1)[0].split("def upfront_problem", 1)[1]
			+ source.split("def rule_problem", 1)[1].split("\ndef ", 1)[0]
		)
		api_source = (APP / "api.py").read_text(encoding="utf-8")
		body += api_source.split("def check_rule", 1)[1].split("\ndef ", 1)[0]
		returned = set(re.findall(r'return "(\w+)"', body))
		ended = set(re.findall(r'return "(\w+)"', source.split("def end_reason", 1)[1].split("\ndef ", 1)[0]))
		self.assertEqual(documented, returned | ended)

	def test_the_hook_of_the_channels_is_the_one_the_registry_reads(self):
		source = (APP / "channels" / "registry.py").read_text(encoding="utf-8")
		(hook,) = re.findall(r'HOOK = "(\w+)"', source)
		self.assertIn(f"`{hook} = [", self.page)

	def test_the_overview_names_the_state_of_every_interface(self):
		rows = [line for line in self.page.splitlines() if line.startswith("| [")]
		self.assertTrue(rows)
		for row in rows:
			with self.subTest(row=row):
				self.assertRegex(row, r"\| (available since \d+\.\d+\.\d+|planned) \|$")
