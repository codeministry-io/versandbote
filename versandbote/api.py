"""The functions other apps may call (docs/en/interfaces.md). Another app looks them up at call time with
frappe.get_attr("versandbote.api.send") once "versandbote" is among the installed apps; none of them commits."""

import frappe
from frappe import _

from versandbote import __version__, dispatching, messages
from versandbote.channels import contract, registry
from versandbote.core import rules
from versandbote.core import status as dispatch_status
from versandbote.core.addresses import split
from versandbote.dispatching import DISPATCH, RULE, refusal

# The version of this interface (docs/en/interfaces.md); it changes only with an incompatible change.
INTERFACE = 1
DUNNING = "Dunning"


def send(
	doctype: str,
	name: str,
	*,
	rule: str | None = None,
	channel: str | None = None,
	recipients: list[str] | None = None,
	cc: list[str] | None = None,
	bcc: list[str] | None = None,
	subject: str | None = None,
	message: str | None = None,
	attachments: list[str] | None = None,
	print_format: str | None = None,
	sender_account: str | None = None,
	target: str | None = None,
	ignore_permissions: bool = False,
):
	"""Sends one document now, by a rule or through a channel, and returns its Dispatch document."""
	if (rule is None) == (channel is None):
		raise refusal("rule_or_channel")
	if rule is not None:
		# Before anything else is read, so that a second request that waited here reads what the first committed.
		dispatching.lock_rule(rule)
	document = frappe.get_doc(doctype, name)
	if not ignore_permissions:
		document.check_permission("email")
	if rule is not None:
		explicit = (recipients, cc, bcc, subject, message, attachments, sender_account, target)
		found = frappe.get_doc(RULE, rule)
		if any(value is not None for value in explicit) or (
			print_format is not None and found.attachment_source != rules.PRINT_FORMAT
		):
			raise refusal("rule_with_arguments")
		return _send_by_rule(document, found, print_format)
	return _send_through_channel(
		document,
		registry.channel(channel),
		addresses={"To": recipients, "CC": cc, "BCC": bcc},
		subject=subject,
		message=message,
		attachments=attachments,
		print_format=print_format,
		sender_account=sender_account,
		target=target,
	)


def _send_by_rule(document, rule, print_format: str | None = None):
	reason = dispatching.upfront_problem(rule, document)
	if reason:
		raise refusal(reason)
	if rule.split_attachments:
		return _send_each_attachment(document, rule)
	found = dispatching.existing(rule.name, document)
	if found:
		return frappe.get_doc(DISPATCH, found)
	dispatch = dispatching.record_for_rule(rule, document, print_format)
	if dispatch is None:
		found = dispatching.existing(rule.name, document)
		if not found:
			raise frappe.QueryDeadlockError(_(messages.SEND_PROBLEMS["sending_concurrent"]))
		return frappe.get_doc(DISPATCH, found)
	dispatching.start(dispatch)
	return dispatch


def _send_each_attachment(document, rule):
	"""The dispatches of the attachments that have none yet, handed over; the first of them, or, where each has one,
	the first the rule made for the document."""
	made = dispatching.record_each(rule, document)
	for dispatch in made:
		dispatching.start(dispatch)
	if made:
		return made[0]
	files = dispatching.attached_files(document)
	return frappe.get_doc(DISPATCH, dispatching.existing(rule.name, document, files[0] if files else None))


def _send_through_channel(
	document, channel, *, addresses, subject, message, attachments, print_format, sender_account, target
):
	if channel.name == rules.HTTP:
		raise refusal("channel_needs_rule")
	dispatching.checked_target(channel, target)
	reason = dispatching.end_reason(document, None)
	if reason:
		raise refusal(reason)
	to = ()
	if contract.uses_recipients(channel):
		to = split("\n".join(addresses["To"] or [])) or contract.check_contact(channel.contact(document))
		if not to:
			raise refusal("no_recipient")
	elif any(addresses.values()):
		raise refusal("recipients_not_used")
	files = list(attachments or [])
	attached = set(
		frappe.get_all(
			"File",
			filters={"attached_to_doctype": document.doctype, "attached_to_name": document.name},
			pluck="name",
		)
	)
	if any(file not in attached for file in files):
		raise refusal("attachment_not_of_document")
	dispatch = dispatching.new_record(
		document,
		channel.name,
		origin=dispatching.REQUEST_ORIGIN,
		target=target,
		subject=subject or "",
		message=message or "",
		sender_account=sender_account,
	)
	for kind, given in (
		("To", to),
		("CC", split("\n".join(addresses["CC"] or []))),
		("BCC", split("\n".join(addresses["BCC"] or []))),
	):
		for address in given:
			dispatch.append(
				"recipients", {"kind": kind, "address": address, "status": dispatch_status.QUEUED}
			)
	dispatching.write(dispatch)
	if print_format:
		try:
			files.append(dispatching.print_file(document, print_format, dispatch).name)
		except Exception as error:
			dispatching.fail(dispatch, error)
			return dispatch
	for file in files:
		dispatch.append("attachments", {"file": file})
	dispatching.start(dispatch)
	return dispatch


def retry(dispatch: str, *, ignore_permissions: bool = False):
	"""Sends a failed Dispatch again, as the same Dispatch and only to the recipients the channel did not report as
	sent; any other Dispatch is returned unchanged."""
	record = frappe.get_doc(DISPATCH, dispatch)
	if not ignore_permissions:
		frappe.get_doc(record.document_type, record.document_name).check_permission("email")
	if frappe.db.get_value(DISPATCH, dispatch, "status", for_update=True) != dispatch_status.FAILED:
		return record
	record.reload()
	record.status = dispatch_status.WAITING
	record.error = None
	record.waiting_since = None
	record.handovers_started = 0
	dispatching.start(record)
	return record


def send_again(dispatch: str, reason: str, *, ignore_permissions: bool = False):
	"""Sends a document once more on request, after a dispatch of it reached its end: a new Dispatch with the reason,
	linked to the first. A dispatch a rule made is composed anew from the rule; any other, such as one from the e-mail
	dialog, is sent again as it was recorded, with its rule only as a reference."""
	first = frappe.get_doc(DISPATCH, dispatch)
	document = frappe.get_doc(first.document_type, first.document_name)
	if not ignore_permissions:
		document.check_permission("email")
	if not (reason or "").strip():
		raise refusal("reason_missing")
	if first.status in (dispatch_status.WAITING, dispatch_status.QUEUED):
		raise refusal("not_sent_again")
	ended = dispatching.end_reason(document, None)
	if ended:
		raise refusal(ended)
	again = dispatching.new_record(
		document,
		first.channel,
		origin=dispatching.SEND_AGAIN_ORIGIN,
		target=first.target,
		rule=first.rule,
		file=first.file,
		from_record=int(first.origin not in OF_A_RULE or bool(first.from_record)),
		previous=first.name,
		reason=reason.strip(),
		email_template=first.email_template,
		subject=first.subject,
		message=first.message,
		sender_account=first.sender_account,
	)
	for row in first.recipients:
		again.append(
			"recipients", {"kind": row.kind, "address": row.address, "status": dispatch_status.QUEUED}
		)
	for row in first.attachments:
		again.append("attachments", {"file": row.file})
	dispatching.write(again)
	dispatching.start(again)
	return again


# The origins of a dispatch that has a rule to compose it from; what is marked as sent elsewhere has no texts itself.
OF_A_RULE = (dispatching.RULE_ORIGIN, dispatching.ELSEWHERE_ORIGIN)


def mark_as_sent(
	rule: str, doctype: str, name: str, reason: str, *, ignore_permissions: bool = False
) -> list[str]:
	"""Records that a document was sent by other means, such as the system used before, so that the rule never sends
	it; returns the names of the dispatches that say so."""
	dispatching.lock_rule(rule)
	document = frappe.get_doc(doctype, name)
	if not ignore_permissions:
		document.check_permission("email")
	if not (reason or "").strip():
		raise refusal("mark_reason_missing")
	found = frappe.get_doc(RULE, rule)
	if found.document_type != doctype:
		raise refusal("rule_other_doctype")
	if document.docstatus == 2:
		raise refusal("document_cancelled")
	return dispatching.mark_as_sent(found, document, reason.strip())


def mask(value: str | None) -> None:
	"""Registers a value no error text of the current hand-over or status check may repeat, such as a token a
	channel's provider handed back; it holds until that step of the dispatch ends, and is ignored outside one."""
	masked = getattr(frappe.local, "versandbote_masked", None)
	if value and masked is not None:
		masked.append(str(value))


def target_endpoint(name: str) -> dict:
	"""The endpoint of an enabled Dispatch Target for the channel that sends to it: base URL, kind of authentication,
	its fields and the decrypted secret. For the server only; it is no method of the desk, and nothing of it belongs in
	a log."""
	target = frappe.get_doc("Dispatch Target", name)
	if target.disabled:
		raise frappe.ValidationError(frappe._(messages.TARGET_DISABLED))
	return {
		"base_url": target.base_url,
		"authentication": target.authentication,
		"header_name": target.header_name or None,
		"username": target.username or None,
		"token_url": target.token_url or None,
		"client_id": target.client_id or None,
		"scope": target.scope or None,
		"secret": target.get_password("secret", raise_exception=False) or None,
	}


def check_rule(
	rule: str, doctype: str, name: str | None = None, *, ignore_permissions: bool = False
) -> str | None:
	"""The refusal code a sending by the rule would meet, for a document type or, with a name, for that document;
	None when nothing stands in its way. Makes and sends nothing, and raises for none of its inputs."""
	if not rule or not frappe.db.exists(RULE, rule):
		return "rule_unknown"
	if not doctype or not frappe.db.exists("DocType", doctype):
		return "document_unknown"
	found = frappe.get_doc(RULE, rule)
	document = None
	if name is not None:
		if not frappe.db.exists(doctype, name):
			return "document_unknown"
		if not ignore_permissions and not frappe.has_permission(doctype, "email", name):
			return "not_permitted"
		document = frappe.get_doc(doctype, name)
	return dispatching.rule_problem(found, doctype, document)


def dunning_rule_options(dunning_type: str | None = None) -> list[dict]:
	"""The rules of dunning_rules whose title the person may see (rule_title), as the options of a field:
	{"value": name, "label": title}."""
	found = []
	for name in dunning_rules(dunning_type):
		title = rule_title(name)
		if title is not None:
			found.append({"value": name, "label": title})
	return found


def rules_sending_by_itself(
	rule: str, doctype: str | None = None, name: str | None = None, *, ignore_permissions: bool = False
) -> list[dict]:
	"""The other enabled rules that send the documents of a rule by themselves on submit and whose title the person
	may see, as {"name", "title"}, for one document when doctype and name are given: the detail of the code
	another_rule_sends_by_itself. An unknown rule, document type or document gives an empty list, and so does a
	document the person may not read, since whether a condition holds tells something about it."""
	if not rule or not frappe.db.exists(RULE, rule):
		return []
	document = None
	if doctype or name:
		if not (
			doctype and name and frappe.db.exists("DocType", doctype) and frappe.db.exists(doctype, name)
		):
			return []
		if not ignore_permissions and not frappe.has_permission(doctype, "read", name):
			return []
		document = frappe.get_doc(doctype, name)
	found = []
	for other in dispatching.rules_sending_by_itself(frappe.get_doc(RULE, rule), document):
		title = rule_title(other)
		if title is not None:
			found.append({"name": other, "title": title})
	return found


def describe() -> dict:
	"""The app, its version, the version of this interface and the functions it offers, so that a caller checks
	instead of probing signatures."""
	return {
		"app": "versandbote",
		"version": __version__,
		"interface": INTERFACE,
		"functions": list(FUNCTIONS),
	}


def dunning_rules(dunning_type: str | None = None) -> list[str]:
	"""The names of the enabled rules for Dunning that send on request, for the hook forderungsbote_dispatch_rules: a
	rule that sends by itself on submit would bypass a level that sends by confirmation. With a Dunning Type,
	only the rules that can hold for a Dunning of it: those without a company or of its company. A condition is judged
	per Dunning (check_rule with its name), so a rule with a condition stays in the list."""
	filters = {"document_type": DUNNING, "disabled": 0, "event": rules.MANUAL}
	found = frappe.get_all(RULE, filters=filters, fields=["name", "company"], order_by="name asc")
	company = frappe.db.get_value("Dunning Type", dunning_type, "company") if dunning_type else None
	return [row.name for row in found if not company or not row.company or row.company == company]


def dispatches(doctype: str, name: str, *, ignore_permissions: bool = False) -> list[dict]:
	"""The dispatches of a document, newest first: name, rule and its title, channel, origin, status and the time of
	the last change of each, for a caller who may read the document."""
	if not ignore_permissions:
		frappe.get_doc(doctype, name).check_permission("read")
	found = frappe.get_all(
		DISPATCH,
		filters={"document_type": doctype, "document_name": name},
		fields=["name", "rule", "channel", "origin", "status", "modified"],
		order_by="creation desc, name desc",
	)
	titles = dict(
		frappe.get_all(
			RULE,
			filters={"name": ("in", [row.rule for row in found if row.rule] or [""])},
			fields=["name", "title"],
			as_list=True,
		)
	)
	return [{**row, "rule_title": titles.get(row.rule)} for row in found]


def rule_title(rule: str | None) -> str | None:
	"""The readable name of a rule, its field title, for a sister app to show instead of its hash name, to anyone who
	may read the rule, or who may read documents of its document type and, where the rule names a company, that
	company; None for an unknown rule, a rule whose document type no longer exists, or anyone else. Raises nothing."""
	if not rule or not frappe.db.exists(RULE, rule):
		return None
	title, document_type, company = frappe.db.get_value(RULE, rule, ["title", "document_type", "company"])
	if frappe.has_permission(RULE, "read", rule):
		return title
	if not document_type or not frappe.db.exists("DocType", document_type):
		return None
	if not frappe.has_permission(document_type, "read"):
		return None
	if company and not frappe.has_permission("Company", "read", company):
		return None
	return title


FUNCTIONS = (
	"send",
	"retry",
	"send_again",
	"mark_as_sent",
	"check_rule",
	"describe",
	"dispatches",
	"dunning_rules",
	"dunning_rule_options",
	"rules_sending_by_itself",
	"rule_title",
	"target_endpoint",
	"mask",
)
