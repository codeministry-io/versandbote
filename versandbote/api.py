"""The functions other apps may call (docs/en/interfaces.md). Another app looks them up at call time with
frappe.get_attr("versandbote.api.send") once "versandbote" is among the installed apps; none of them commits."""

import frappe

from versandbote import dispatching
from versandbote.channels import contract, registry
from versandbote.core import status as dispatch_status
from versandbote.core.addresses import lines, split
from versandbote.dispatching import DISPATCH, RULE, refusal


def send(
	doctype: str,
	name: str,
	*,
	rule: str | None = None,
	channel: str | None = None,
	recipients: list[str] | None = None,
	bcc: list[str] | None = None,
	subject: str | None = None,
	message: str | None = None,
	attachments: list[str] | None = None,
	print_format: str | None = None,
	sender_account: str | None = None,
	ignore_permissions: bool = False,
):
	"""Sends one document now, by a rule or through a channel, and returns its Dispatch document."""
	if (rule is None) == (channel is None):
		raise refusal("rule_or_channel")
	document = frappe.get_doc(doctype, name)
	if not ignore_permissions:
		document.check_permission("email")
	if rule is not None:
		explicit = (recipients, bcc, subject, message, attachments, print_format, sender_account)
		if any(value is not None for value in explicit):
			raise refusal("rule_with_arguments")
		return _send_by_rule(document, frappe.get_doc(RULE, rule))
	return _send_through_channel(
		document,
		registry.channel(channel),
		recipients=recipients,
		bcc=bcc,
		subject=subject,
		message=message,
		attachments=attachments,
		print_format=print_format,
		sender_account=sender_account,
	)


def _send_by_rule(document, rule):
	if rule.disabled:
		raise refusal("rule_disabled")
	if rule.document_type != document.doctype:
		raise refusal("rule_other_doctype")
	if not dispatching.rule_applies(rule, document):
		raise refusal("rule_does_not_apply")
	existing = _existing(rule, document)
	if existing:
		return existing
	savepoint = f"versandbote_{frappe.generate_hash(length=8)}"
	frappe.db.savepoint(savepoint)
	try:
		dispatch = dispatching.record_for_rule(rule, document)
	except frappe.DuplicateEntryError, frappe.UniqueValidationError:
		frappe.db.rollback(save_point=savepoint)
		dispatch = None
	if dispatch is None:
		return _existing(rule, document)
	dispatching.hand_over(dispatch)
	return dispatch


def _existing(rule, document):
	from versandbote.core.fingerprint import rule_key

	found = frappe.db.get_value(DISPATCH, {"rule_key": rule_key(rule.name, document.doctype, document.name)})
	return frappe.get_doc(DISPATCH, found) if found else None


def _send_through_channel(document, channel, **arguments):
	if channel.uses_target:
		raise refusal("target_missing")
	addresses = split("\n".join(arguments["recipients"] or [])) or contract.check_contact(
		channel.contact(document)
	)
	if not addresses:
		raise refusal("no_recipient")
	files = list(arguments["attachments"] or [])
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
		recipients=lines(addresses),
		bcc=lines(split("\n".join(arguments["bcc"] or []))),
		subject=arguments["subject"] or "",
		message=arguments["message"] or "",
		sender_account=arguments["sender_account"],
	)
	dispatching.write(dispatch)
	if arguments["print_format"]:
		try:
			files.append(dispatching.print_file(document, arguments["print_format"], dispatch).name)
		except Exception as error:
			dispatching.fail(dispatch, error)
			return dispatch
	dispatch.files = "\n".join(files)
	dispatching.hand_over(dispatch)
	return dispatch


def retry(dispatch: str, *, ignore_permissions: bool = False):
	"""Sends a failed Dispatch again, as the same Dispatch; any other Dispatch is returned unchanged."""
	record = frappe.get_doc(DISPATCH, dispatch)
	if not ignore_permissions:
		frappe.get_doc(record.document_type, record.document_name).check_permission("email")
	if frappe.db.get_value(DISPATCH, dispatch, "status", for_update=True) != dispatch_status.FAILED:
		return record
	record.reload()
	record.status = dispatch_status.WAITING
	record.error = None
	dispatching.hand_over(record)
	return record
