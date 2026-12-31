"""What a Dispatch Rule may say, without Frappe: the choices of its fields and the problems a rule can have, each as a
code that messages.py words. The controller of the DocType gives it the facts of the site."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from versandbote.core import filetypes, http, texts
from versandbote.core.addresses import invalid_emails, split

SUBMIT = "Submit"
INSERT = "Insert"
MANUAL = "Manual"
EVENTS = (SUBMIT, INSERT, MANUAL)
# The events that send a document by themselves, without a person or an app asking for it.
SENDING_BY_ITSELF = frozenset({SUBMIT, INSERT})

# What a sending, its record or its error makes: a rule on the insert of one would send without end.
MADE_BY_A_SENDING = frozenset(
	{"Dispatch", "Email Queue", "Communication", "File", "Error Log", "Version", "Comment"}
)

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
HTTP = "http"
HIDDEN_EMAIL = "secret_email"
# The channels that send a mail from an e-mail account with the subject and the text of a template.
MAIL_CHANNELS = frozenset({EMAIL, HIDDEN_EMAIL})
# The fields of a document that hold addresses, and those that hold a stored file.
ADDRESS_FIELDTYPES = frozenset({"Data", "Small Text", "Read Only"})
FILE_FIELDTYPES = frozenset({"Attach", "Attach Image"})
# The date of a document a rule compares with its start: the field it names, or the first of these that has a value,
# or the moment the document was made.
DATE_FIELDTYPES = frozenset({"Date", "Datetime"})
DATE_FIELDS = ("posting_date", "transaction_date")
CREATION = "creation"
# The sources of an attachment of a linked document.
LINKED_SOURCES = (STORED_FILE, PRINT_FORMAT)


@dataclass(frozen=True)
class Facts:
	"""What the site says about the DocType of a rule and the channels it has."""

	fieldtypes: Mapping[str, str]
	submittable: bool
	channels: frozenset[str]
	# The e-mail template the rule names, as {"use_html", "reference_doctype", "subject", "body"}, or None.
	template: Mapping | None = None
	# The channels that send to a Dispatch Target, and each target by name with its channel.
	target_channels: frozenset[str] = frozenset()
	targets: Mapping[str, str] = field(default_factory=dict)
	# The channels that send to their target only, so that a rule of them names no recipient.
	recipientless: frozenset[str] = frozenset()
	# The e-mail templates the rows of the table of templates by language name, each as `template` above, or None.
	language_templates: Mapping[str, Mapping | None] = field(default_factory=dict)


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
	if rule.get("event") == INSERT and facts.submittable:
		found.append("insert_submittable")
	if rule.get("event") == INSERT and rule.get("document_type") in MADE_BY_A_SENDING:
		found.append("insert_of_a_sending")
	date_field = rule.get("date_field")
	if date_field and date_field != CREATION and facts.fieldtypes.get(date_field) not in DATE_FIELDTYPES:
		found.append("date_field_invalid")
	if condition_problem(rule.get("condition")):
		found.append("condition_invalid")
	channel = rule.get("channel") or ""
	if channel not in facts.channels:
		found.append("channel_unknown")
	found += target_problems(channel, rule.get("target"), facts)
	found += _recipient_problems(rule, facts)
	if channel in MAIL_CHANNELS:
		if not rule.get("sender_account"):
			found.append("sender_account_missing")
		if not rule.get("email_template"):
			found.append("email_template_missing")
	found += template_problems(rule, facts.template)
	found += _language_problems(rule, facts)
	found += _attachment_problems(rule, facts)
	if channel == HTTP:
		found += _http_problems(rule)
	return list(dict.fromkeys(found))


def _language_problems(rule: Mapping, facts: Facts) -> Iterable[str]:
	"""Each language names one e-mail template, which must pass the checks of the default template."""
	languages = [row.get("language") for row in rule.get("templates") or []]
	if len(set(languages)) != len(languages):
		yield "template_language_twice"
	for row in rule.get("templates") or []:
		yield from template_problems(
			{**rule, "email_template": row.get("email_template")},
			facts.language_templates.get(row.get("email_template") or ""),
		)


def linked_problem(
	row: Mapping,
	document_fields: Mapping[str, tuple[str, str | None]],
	child_fields: Mapping[str, Mapping[str, tuple[str, str | None]]],
	linked_fields: Mapping[str, Mapping[str, str]],
) -> str | None:
	"""What is wrong with a row of the linked attachments of a rule, or None. `document_fields` are the fields of the
	rule's document type as (fieldtype, options), `child_fields` those of its child tables by DocType, and
	`linked_fields` the field types of the linked DocTypes."""
	fields = document_fields
	if row.get("table_field"):
		fieldtype, options = document_fields.get(row["table_field"], ("", None))
		if fieldtype != "Table":
			return "linked_table_invalid"
		fields = child_fields.get(options or "", {})
	fieldtype, linked = fields.get(row.get("link_field") or "", ("", None))
	if fieldtype != "Link" or not linked:
		return "linked_field_invalid"
	if row.get("source") not in LINKED_SOURCES:
		return "linked_source_invalid"
	if row["source"] == STORED_FILE and linked_fields.get(linked, {}).get(
		row.get("file_field") or ""
	) not in (FILE_FIELDTYPES):
		return "linked_file_field_invalid"
	return None


def target_problems(channel: str, target: str | None, facts: Facts) -> list[str]:
	"""A channel that sends to a target needs one of its own; any other channel takes none."""
	if channel in facts.target_channels:
		if not target:
			return ["target_missing"]
		if facts.targets.get(target) != channel:
			return ["target_other_channel"]
	elif target:
		return ["target_not_used"]
	return []


def template_problems(rule: Mapping, template: Mapping | None) -> list[str]:
	"""An e-mail template must be in HTML mode, whose code field no rich-text editor changes, be meant for the rule's
	document type when it names one, and hold a subject and a body that are valid templates."""
	if not rule.get("email_template") or template is None:
		return []
	found = []
	if not template.get("use_html"):
		found.append("template_not_html")
	if template.get("reference_doctype") and template["reference_doctype"] != rule.get("document_type"):
		found.append("template_other_doctype")
	if texts.problem(template.get("subject")):
		found.append("subject_invalid")
	if texts.problem(template.get("body")):
		found.append("message_invalid")
	return found


def _recipient_problems(rule: Mapping, facts: Facts) -> Iterable[str]:
	if rule.get("channel") in facts.recipientless:
		if split(rule.get("cc")) or split(rule.get("bcc")):
			yield "copies_not_used"
		return
	source = rule.get("recipient_source")
	if (
		source == FROM_FIELD
		and facts.fieldtypes.get(rule.get("recipient_field") or "") not in ADDRESS_FIELDTYPES
	):
		yield "recipient_field_invalid"
	if source == FIXED and not split(rule.get("recipients")):
		yield "recipients_missing"
	if rule.get("channel") != EMAIL:
		return
	if source == FIXED and invalid_emails(split(rule.get("recipients"))):
		yield "recipients_invalid"
	if invalid_emails(split(rule.get("cc"))):
		yield "cc_invalid"
	if invalid_emails(split(rule.get("bcc"))):
		yield "bcc_invalid"


def _attachment_problems(rule: Mapping, facts: Facts) -> Iterable[str]:
	source = rule.get("attachment_source")
	if (
		source == STORED_FILE
		and facts.fieldtypes.get(rule.get("attachment_field") or "") not in FILE_FIELDTYPES
	):
		yield "attachment_field_invalid"
	if rule.get("split_attachments"):
		linked = any(row.get("enabled") for row in rule.get("linked_attachments") or [])
		if source != ALL_FILES or linked:
			yield "split_needs_all_files"
		if rule.get("event") not in SENDING_BY_ITSELF:
			yield "split_only_by_itself"
	if filetypes.unknown(rule.get("accepted_types")):
		yield "accepted_type_unknown"
	if (rule.get("largest_file") or 0) < 0:
		yield "largest_file_invalid"


def _http_problems(rule: Mapping) -> Iterable[str]:
	"""A request carries exactly one file, as a part of a form or as its body, or the fields alone as JSON."""
	body = rule.get("http_body")
	fields = rule.get("http_fields") or []
	if body not in http.BODIES:
		yield "http_body_invalid"
		return
	if texts.problem(rule.get("http_path")):
		yield "http_path_invalid"
	if any(
		not http.FIELD_NAME.fullmatch(row.get("field_name") or "") or texts.problem(row.get("value"))
		for row in fields
	):
		yield "http_field_invalid"
	linked = any(row.get("enabled") for row in rule.get("linked_attachments") or [])
	source = rule.get("attachment_source")
	if body == http.JSON:
		if source != NO_ATTACHMENT or linked:
			yield "http_no_file"
		names = [row.get("field_name") for row in fields]
		if not names:
			yield "http_fields_missing"
		if len(set(names)) != len(names):
			yield "http_field_twice"
		return
	if body == http.RAW and fields:
		yield "http_fields_not_used"
	if body == http.MULTIPART and not http.FIELD_NAME.fullmatch(rule.get("http_file_field") or ""):
		yield "http_file_field_invalid"
	if source == NO_ATTACHMENT and not linked:
		yield "http_file_missing"
	elif (source == ALL_FILES and not rule.get("split_attachments")) or linked:
		yield "http_one_file"


def fields_of(fields: Iterable[tuple[str, str]], fieldtypes: frozenset[str]) -> list[str]:
	"""The names of the fields of the given types, in the order of the DocType, for the choices of the form."""
	return [fieldname for fieldname, fieldtype in fields if fieldtype in fieldtypes]


def overlapping(rule: Mapping, others: Iterable[Mapping]) -> list[str]:
	"""The titles of the other enabled rules of the same document type and event that can hold for the same document:
	the companies are the same or one of them is empty. Their conditions are not compared, so this is a warning."""
	if rule.get("disabled"):
		return []
	return [
		other.get("title") or other.get("name")
		for other in others
		if other.get("name") != rule.get("name")
		and not other.get("disabled")
		and other.get("document_type") == rule.get("document_type")
		and other.get("event") == rule.get("event")
		and (
			not other.get("company") or not rule.get("company") or other.get("company") == rule.get("company")
		)
	]
