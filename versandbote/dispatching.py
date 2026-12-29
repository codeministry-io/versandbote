"""Sending a document and keeping the record of it.

A rule with the event Submit records a Dispatch with the status Waiting in the transaction of the submit and schedules
its sending for after the commit, so that the submit never waits for a channel and never fails because of one; the
unique rule key of the Dispatch lets a rule record one dispatch per document only. The job hands the message to the
channel inside a savepoint: what the channel queued and the new status of the Dispatch are written together, and a
failure of the channel is rolled back to the savepoint and recorded as Failed. A stored file that is not attached yet
leaves the Dispatch Waiting; the File that brings it, or the sweep every five minutes, schedules it again. The sweep
also follows the status of what the channels queued."""

import frappe
from frappe import _
from frappe.utils import now_datetime, strip_html

from versandbote import messages
from versandbote.channels import contract, registry
from versandbote.core import fingerprint, rules
from versandbote.core import status as dispatch_status
from versandbote.core.addresses import invalid_emails, lines, split

DISPATCH = "Dispatch"
RULE = "Dispatch Rule"
JOB = "versandbote.dispatching.process"
SWEEP_BATCH = 200
ERROR_TITLE = "Versandbote"


class NotReady(Exception):
	"""The stored file a rule attaches is not attached to the document yet."""


def refusal(code: str, *arguments) -> frappe.ValidationError:
	return frappe.ValidationError(_(messages.SEND_PROBLEMS[code]).format(*arguments))


def rule_applies(rule, document) -> bool:
	if rule.company and document.get("company") != rule.company:
		return False
	condition = (rule.condition or "").strip()
	return not condition or bool(frappe.safe_eval(condition, None, {"doc": document}))


def write(dispatch) -> None:
	dispatch.flags.written_by_versandbote = True
	if dispatch.is_new():
		dispatch.insert(ignore_permissions=True)
	else:
		dispatch.save(ignore_permissions=True)


def new_record(document, channel: str, **values):
	return frappe.get_doc(
		{
			"doctype": DISPATCH,
			"document_type": document.doctype,
			"document_name": document.name,
			"channel": channel,
			"status": dispatch_status.WAITING,
			"attempts": 0,
			**values,
		}
	)


def record_for_rule(rule, document):
	"""The Waiting Dispatch of a rule for a document; None when the rule made one before."""
	key = fingerprint.rule_key(rule.name, document.doctype, document.name)
	if frappe.db.exists(DISPATCH, {"rule_key": key}):
		return None
	dispatch = new_record(document, rule.channel, rule=rule.name, rule_key=key)
	write(dispatch)
	return dispatch


def schedule(dispatch: str) -> None:
	frappe.enqueue(JOB, queue="short", enqueue_after_commit=True, dispatch=dispatch)


def on_submit(document, method=None) -> None:
	"""The hook on the submit of any document: a Waiting Dispatch for each rule of its type with the event Submit whose
	condition holds. A rule that cannot be evaluated is logged and never fails the submit."""
	record_event(document, rules.SUBMIT)


def record_event(document, event: str) -> list[str]:
	recorded = []
	for name in frappe.get_all(
		RULE,
		filters={"document_type": document.doctype, "event": event, "disabled": 0},
		pluck="name",
		order_by="name asc",
	):
		savepoint = f"versandbote_{frappe.generate_hash(length=8)}"
		frappe.db.savepoint(savepoint)
		try:
			rule = frappe.get_doc(RULE, name)
			if not rule_applies(rule, document):
				continue
			dispatch = record_for_rule(rule, document)
		except Exception:
			frappe.db.rollback(save_point=savepoint)
			frappe.log_error(
				title=ERROR_TITLE, reference_doctype=document.doctype, reference_name=document.name
			)
			continue
		if dispatch:
			schedule(dispatch.name)
			recorded.append(dispatch.name)
	return recorded


def process(dispatch: str) -> None:
	"""The job: hands a Waiting Dispatch to its channel. A Dispatch in any other status, such as one a second job
	handled before, is left alone; the row lock keeps two jobs from handing over the same Dispatch."""
	if frappe.db.get_value(DISPATCH, dispatch, "status", for_update=True) != dispatch_status.WAITING:
		return
	hand_over(frappe.get_doc(DISPATCH, dispatch))


def on_file_inserted(file, method=None) -> None:
	"""A file attached to a field of a document may be the stored file a Waiting Dispatch of it waits for."""
	if not (file.attached_to_doctype and file.attached_to_name and file.attached_to_field):
		return
	for name in frappe.get_all(
		DISPATCH,
		filters={
			"status": dispatch_status.WAITING,
			"document_type": file.attached_to_doctype,
			"document_name": file.attached_to_name,
		},
		pluck="name",
	):
		schedule(name)


def sweep() -> None:
	"""Every five minutes: the Waiting dispatches once more, and the status of what the channels queued."""
	for name in frappe.get_all(
		DISPATCH,
		filters={"status": dispatch_status.WAITING},
		pluck="name",
		order_by="modified asc",
		limit=SWEEP_BATCH,
	):
		process(name)
	follow()


def follow() -> None:
	queued = frappe.get_all(
		DISPATCH,
		filters={"status": dispatch_status.QUEUED},
		fields=["name", "channel", "reference_type", "reference_name"],
		order_by="modified asc",
		limit=SWEEP_BATCH,
	)
	for row in queued:
		try:
			found = contract.check_status(
				registry.channel(row.channel).status(row.reference_type, row.reference_name)
			)
		except Exception:
			frappe.log_error(title=ERROR_TITLE, reference_doctype=DISPATCH, reference_name=row.name)
			continue
		if found is None or found["status"] == dispatch_status.QUEUED:
			continue
		dispatch = frappe.get_doc(DISPATCH, row.name)
		dispatch.status = found["status"]
		if found["status"] == dispatch_status.SENT:
			dispatch.sent_on = now_datetime()
		dispatch.error = found["error"]
		write(dispatch)


def file_content(file) -> bytes:
	content = file.get_content()
	return content.encode("utf-8") if isinstance(content, str) else content


def stored_files(rule, document) -> list:
	source = rule.attachment_source
	if source == rules.STORED_FILE:
		url = document.get(rule.attachment_field)
		found = url and frappe.get_all(
			"File",
			filters={
				"file_url": url,
				"attached_to_doctype": document.doctype,
				"attached_to_name": document.name,
			},
			pluck="name",
			order_by="creation desc, name desc",
			limit=1,
		)
		if not found:
			raise NotReady
		return [frappe.get_doc("File", found[0])]
	if source == rules.ALL_FILES:
		return [
			frappe.get_doc("File", name)
			for name in frappe.get_all(
				"File",
				filters={
					"attached_to_doctype": document.doctype,
					"attached_to_name": document.name,
					"is_folder": 0,
				},
				pluck="name",
				order_by="creation asc, name asc",
			)
		]
	return []


def print_file(document, print_format: str, dispatch):
	"""The PDF of the document in a print format, kept as a private file of the Dispatch; a Dispatch sent again sends
	the PDF it rendered first."""
	kept = frappe.get_all(
		"File",
		filters={"attached_to_doctype": DISPATCH, "attached_to_name": dispatch.name},
		pluck="name",
		limit=1,
	)
	if kept:
		return frappe.get_doc("File", kept[0])
	output = frappe.attach_print(
		document.doctype,
		document.name,
		print_format=print_format,
		doc=document,
		lang=document.get("language"),
	)
	return frappe.get_doc(
		{
			"doctype": "File",
			"file_name": output["fname"],
			"content": output["fcontent"],
			"is_private": 1,
			"attached_to_doctype": DISPATCH,
			"attached_to_name": dispatch.name,
		}
	).insert(ignore_permissions=True)


def recipients_of(rule, document, channel) -> tuple[str, ...]:
	if rule.recipient_source == rules.FIXED:
		return split(rule.recipients)
	if rule.recipient_source == rules.FROM_FIELD:
		return split(document.get(rule.recipient_field))
	return contract.check_contact(channel.contact(document))


def template_context(document) -> dict:
	"""The values a template may use besides the fields of the document: `doc` itself."""
	return {"doc": document}


def rendered(rule, document) -> tuple[str, str]:
	if not rule.email_template:
		return document.get_title() or document.name, ""
	template = frappe.get_doc("Email Template", rule.email_template)
	context = {**document.as_dict(), **template_context(document)}
	body = template.response_html if template.use_html else template.response
	return frappe.render_template(template.subject, context), frappe.render_template(body or "", context)


def compose_from_rule(dispatch, rule, document, channel) -> tuple[dict, list]:
	recipients = recipients_of(rule, document, channel)
	subject, body = rendered(rule, document)
	files = stored_files(rule, document)
	if rule.attachment_source == rules.PRINT_FORMAT:
		files.append(print_file(document, rule.print_format, dispatch))
	values = {
		"recipients": recipients,
		"bcc": split(rule.bcc),
		"subject": subject,
		"message": body,
		"sender_account": rule.sender_account or None,
	}
	return values, files


def compose_from_record(dispatch) -> tuple[dict, list]:
	values = {
		"recipients": split(dispatch.recipients),
		"bcc": split(dispatch.bcc),
		"subject": dispatch.subject or "",
		"message": dispatch.message or "",
		"sender_account": dispatch.sender_account or None,
	}
	return values, [frappe.get_doc("File", name) for name in (dispatch.files or "").split()]


def message_for(dispatch, channel, values: dict, files: list) -> dict:
	if not values["recipients"]:
		raise refusal("no_recipient")
	if channel.name == rules.EMAIL and invalid_emails(values["recipients"] + values["bcc"]):
		raise refusal("recipient_invalid")
	attachments = [
		{"file": file.name, "file_name": file.file_name, "sha256": fingerprint.digest(file_content(file))}
		for file in files
	]
	return {
		"dispatch": dispatch.name,
		"document_type": dispatch.document_type,
		"document_name": dispatch.document_name,
		"target": None,
		"attachments": attachments,
		**values,
	}


def keep_message(dispatch, message: dict) -> None:
	"""What the Dispatch keeps of the message it hands over."""
	digests = [attachment["sha256"] for attachment in message["attachments"]]
	dispatch.update(
		{
			"recipients": lines(message["recipients"]),
			"bcc": lines(message["bcc"]),
			"subject": message["subject"],
			"message": message["message"],
			"sender_account": message["sender_account"],
			"attachments": fingerprint.attachment_lines(
				(attachment["sha256"], attachment["file_name"]) for attachment in message["attachments"]
			),
			"files": "\n".join(attachment["file"] for attachment in message["attachments"]),
			"content_hash": fingerprint.content_hash(message["subject"], message["message"], digests),
		}
	)


def fail(dispatch, error: Exception) -> None:
	dispatch.status = dispatch_status.FAILED
	dispatch.error = dispatch_status.short_error(strip_html(str(error))) or type(error).__name__
	dispatch.attempts = (dispatch.attempts or 0) + 1
	write(dispatch)


def hand_over(dispatch) -> None:
	"""Hands a Dispatch to its channel and records the outcome: Queued or Sent with the channel's reference, Waiting
	for a stored file, or Failed with the error. It never raises for a failure of the channel or of the document."""
	savepoint = f"versandbote_{frappe.generate_hash(length=8)}"
	frappe.db.savepoint(savepoint)
	try:
		channel = registry.channel(dispatch.channel)
		if dispatch.rule:
			document = frappe.get_doc(dispatch.document_type, dispatch.document_name)
			values, files = compose_from_rule(
				dispatch, frappe.get_doc(RULE, dispatch.rule), document, channel
			)
		else:
			values, files = compose_from_record(dispatch)
		message = message_for(dispatch, channel, values, files)
		keep_message(dispatch, message)
		sent = contract.check_sent(channel.send(message))
	except NotReady:
		frappe.db.rollback(save_point=savepoint)
		dispatch.status = dispatch_status.WAITING
		write(dispatch)
		return
	except Exception as error:
		frappe.db.rollback(save_point=savepoint)
		fail(dispatch, error)
		return
	moment = now_datetime()
	dispatch.update(
		{
			"status": sent["status"],
			"reference_type": sent["reference_type"],
			"reference_name": sent["reference_name"],
			"sender_account": sent["sender_account"] or dispatch.sender_account,
			"queued_on": moment,
			"sent_on": moment if sent["status"] == dispatch_status.SENT else None,
			"error": None,
			"attempts": (dispatch.attempts or 0) + 1,
		}
	)
	write(dispatch)
