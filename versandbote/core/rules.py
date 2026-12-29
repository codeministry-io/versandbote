"""What a Dispatch Rule may say, without Frappe: the choices of its fields and the problems a rule can have, each as a
code that messages.py words. The controller of the DocType gives it the facts of the site."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from versandbote.core.addresses import invalid_emails, split

SUBMIT = "Submit"
MANUAL = "Manual"
EVENTS = (SUBMIT, MANUAL)

FROM_CONTACT = "Contact of the Document"
FROM_FIELD = "Document Field"
FIXED = "Fixed Addresses"
RECIPIENT_SOURCES = (FROM_CONTACT, FROM_FIELD, FIXED)

STORED_FILE = "Stored File from Field"
ALL_FILES = "All Stored Attachments"
PRINT_FORMAT = "Print Format"
NO_ATTACHMENT = "None"
ATTACHMENT_SOURCES = (STORED_FILE, ALL_FILES, PRINT_FORMAT, NO_ATTACHMENT)

EMAIL = "email"
# The fields of a document that hold addresses, and those that hold a stored file.
ADDRESS_FIELDTYPES = frozenset({"Data", "Small Text", "Read Only"})
FILE_FIELDTYPES = frozenset({"Attach", "Attach Image"})


@dataclass(frozen=True)
class Facts:
	"""What the site says about the DocType of a rule and the channels it has."""

	fieldtypes: Mapping[str, str]
	submittable: bool
	channels: frozenset[str]


def condition_problem(condition: str | None) -> bool:
	"""Whether a condition is no Python expression; an empty one is none and holds for every document."""
	if not (condition or "").strip():
		return False
	try:
		compile(condition.strip(), "<condition>", "eval")
	except SyntaxError:
		return True
	return False


def problems(rule: Mapping, facts: Facts) -> list[str]:
	"""The codes of what is wrong with a rule, in the order of its form."""
	found: list[str] = []
	if rule.get("event") == SUBMIT and not facts.submittable:
		found.append("submit_not_submittable")
	if condition_problem(rule.get("condition")):
		found.append("condition_invalid")
	channel = rule.get("channel") or ""
	if channel not in facts.channels:
		found.append("channel_unknown")
	found += _recipient_problems(rule, facts)
	if channel == EMAIL:
		if not rule.get("sender_account"):
			found.append("sender_account_missing")
		if not rule.get("email_template"):
			found.append("email_template_missing")
	found += _attachment_problems(rule, facts)
	return found


def _recipient_problems(rule: Mapping, facts: Facts) -> Iterable[str]:
	source = rule.get("recipient_source")
	if (
		source == FROM_FIELD
		and facts.fieldtypes.get(rule.get("recipient_field") or "") not in ADDRESS_FIELDTYPES
	):
		yield "recipient_field_invalid"
	if source == FIXED and not split(rule.get("recipients")):
		yield "recipients_missing"
	email = rule.get("channel") == EMAIL
	if email and source == FIXED and invalid_emails(split(rule.get("recipients"))):
		yield "recipients_invalid"
	if email and invalid_emails(split(rule.get("bcc"))):
		yield "bcc_invalid"


def _attachment_problems(rule: Mapping, facts: Facts) -> Iterable[str]:
	source = rule.get("attachment_source")
	if (
		source == STORED_FILE
		and facts.fieldtypes.get(rule.get("attachment_field") or "") not in FILE_FIELDTYPES
	):
		yield "attachment_field_invalid"
	if source == PRINT_FORMAT and not rule.get("print_format"):
		yield "print_format_missing"


def fields_of(fields: Iterable[tuple[str, str]], fieldtypes: frozenset[str]) -> list[str]:
	"""The names of the fields of the given types, in the order of the DocType, for the choices of the form."""
	return [fieldname for fieldname, fieldtype in fields if fieldtype in fieldtypes]
