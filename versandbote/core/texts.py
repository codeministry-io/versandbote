"""The subject and the text of a sending, rendered from the templates of a rule, without Frappe.

The templates are Jinja in a sandbox. In the text, which is HTML, every value of the document is escaped, so that a
customer name with an ampersand or a bracket reaches the recipient as written and never as markup; the subject is
plain text and one line. A placeholder the document does not have fails the sending rather than reaching the
recipient as an empty gap or as "{{ x }}", and so does a value that is empty, unless the template gives it a default,
such as {{ doc.contact_display | default("", true) }}, or asks for it with {% if %}. The values are a read-only copy of the document's values, never the
document itself, so that a template cannot call its methods or change it."""

from collections.abc import Mapping
from types import MappingProxyType
from urllib.parse import quote

from jinja2 import StrictUndefined, TemplateSyntaxError, UndefinedError
from jinja2.sandbox import SandboxedEnvironment, SecurityError


class TextError(ValueError):
	"""A template that cannot be rendered; `code` says why, for messages.py, `detail` names the place."""

	def __init__(self, code: str, detail: str = ""):
		super().__init__(f"{code}: {detail}" if detail else code)
		self.code = code
		self.detail = detail


class Empty:
	"""An empty value of the document, which knows its name: false in a condition and for the filter default, and
	refused with its name when a template puts it out."""

	__slots__ = ("name",)

	def __init__(self, name: str):
		self.name = name

	def __bool__(self) -> bool:
		return False

	def __eq__(self, other) -> bool:
		return other is None or isinstance(other, Empty)

	def __hash__(self) -> int:
		return hash(None)


def _filled(value):
	"""Every value a template puts out, refused when it is empty: an empty field of the document would reach the
	recipient as "None"."""
	if isinstance(value, Empty):
		raise TextError("text_empty", value.name)
	if value is None:
		raise TextError("text_empty", "None")
	return value


def _segment(value) -> str:
	"""A value put into the path of an address: one segment of it, whatever characters it has."""
	return quote(str(_filled(value)), safe="")


_ENVIRONMENTS = {
	html: SandboxedEnvironment(
		autoescape=html, undefined=StrictUndefined, keep_trailing_newline=False, finalize=_filled
	)
	for html in (True, False)
}
_PATH = SandboxedEnvironment(undefined=StrictUndefined, finalize=_segment)


def frozen(value, name: str = ""):
	"""A read-only copy: mappings become read-only mappings, lists become tuples, and an empty value an Empty that
	names where it lies, such as doc.contact_email."""
	if isinstance(value, Mapping):
		return MappingProxyType(
			{key: frozen(item, f"{name}.{key}" if name else str(key)) for key, item in value.items()}
		)
	if isinstance(value, list | tuple):
		return tuple(frozen(item, f"{name}[{index}]") for index, item in enumerate(value))
	if value is None and name:
		return Empty(name)
	return value


def problem(template: str | None) -> str | None:
	"""Why a template cannot be parsed, or None; an empty template is none."""
	try:
		_ENVIRONMENTS[True].parse(template or "")
	except TemplateSyntaxError:
		return "text_syntax"
	return None


def render(template: str | None, context: Mapping, *, html: bool) -> str:
	rendered = _rendered(_ENVIRONMENTS[html], template, context)
	return rendered if html else " ".join(rendered.split())


def render_path(template: str | None, context: Mapping) -> str:
	"""A path from its template, each value escaped to one segment, so that no document leads a request elsewhere."""
	return _rendered(_PATH, template, context).strip()


def _rendered(environment: SandboxedEnvironment, template: str | None, context: Mapping) -> str:
	try:
		return environment.from_string(template or "").render(**context)
	except UndefinedError as error:
		raise TextError("text_undefined", str(error)) from error
	except TemplateSyntaxError as error:
		raise TextError("text_syntax", str(error)) from error
	except SecurityError as error:
		raise TextError("text_unsafe", str(error)) from error
