"""The subject and the text of a sending, rendered from the templates of a rule, without Frappe.

The templates are Jinja in a sandbox. In the text, which is HTML, every value of the document is escaped, so that a
customer name with an ampersand or a bracket reaches the recipient as written and never as markup; the subject is
plain text and one line. A placeholder the document does not have fails the sending rather than reaching the
recipient as an empty gap or as "{{ x }}". The values are a read-only copy of the document's values, never the
document itself, so that a template cannot call its methods or change it."""

from collections.abc import Mapping
from types import MappingProxyType

from jinja2 import StrictUndefined, TemplateSyntaxError, UndefinedError
from jinja2.sandbox import SandboxedEnvironment, SecurityError

_ENVIRONMENTS = {
	html: SandboxedEnvironment(autoescape=html, undefined=StrictUndefined, keep_trailing_newline=False)
	for html in (True, False)
}


class TextError(ValueError):
	"""A template that cannot be rendered; `code` says why, for messages.py, `detail` names the place."""

	def __init__(self, code: str, detail: str = ""):
		super().__init__(f"{code}: {detail}" if detail else code)
		self.code = code
		self.detail = detail


def frozen(value):
	"""A read-only copy: mappings become read-only mappings, lists become tuples."""
	if isinstance(value, Mapping):
		return MappingProxyType({key: frozen(item) for key, item in value.items()})
	if isinstance(value, list | tuple):
		return tuple(frozen(item) for item in value)
	return value


def problem(template: str | None) -> str | None:
	"""Why a template cannot be parsed, or None; an empty template is none."""
	try:
		_ENVIRONMENTS[True].parse(template or "")
	except TemplateSyntaxError:
		return "text_syntax"
	return None


def render(template: str | None, context: Mapping, *, html: bool) -> str:
	try:
		rendered = _ENVIRONMENTS[html].from_string(template or "").render(**context)
	except UndefinedError as error:
		raise TextError("text_undefined", str(error)) from error
	except TemplateSyntaxError as error:
		raise TextError("text_syntax", str(error)) from error
	except SecurityError as error:
		raise TextError("text_unsafe", str(error)) from error
	return rendered if html else " ".join(rendered.split())
