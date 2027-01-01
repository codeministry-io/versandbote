"""Sending a document and keeping the record of it.

A rule with the event Submit records a Dispatch with the status Waiting in the transaction of the submit and schedules
its sending for after the commit, so that the submit never waits for a channel and never fails because of one; the
unique rule key of the Dispatch lets a rule record one dispatch per document only. Every hand-over checks the rule and
the document again: a disabled rule, a rule that no longer holds, a cancelled document or a draft end the dispatch as
Not Sent with the reason. The job hands the message to the channel inside a savepoint: what the channel queued and the
new status of the Dispatch are written together, and a failure of the channel is rolled back to the savepoint and
recorded as Failed. Each hand-over is one attempt of the Dispatch; sending a failed dispatch again goes only to the
recipients the channel has not reported as sent. The sweep every five minutes hands over what waits and follows the
status of what the channels queued, one dispatch per transaction. A channel that hands over only once, because what it
sends has left the site when it returns, always runs in a job of its own, and its dispatch is Unknown and committed
before the channel is asked (begin)."""

import json
from contextlib import contextmanager
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import now_datetime, strip_html

from versandbote import messages
from versandbote.channels import contract, registry
from versandbote.core import (
	einvoice,
	filetypes,
	fingerprint,
	photos,
	rules,
	targets,
	texts,
	waiting,
	wording,
)
from versandbote.core import status as dispatch_status
from versandbote.core.addresses import invalid_emails, split
from versandbote.files import file_content, is_photo

DISPATCH = "Dispatch"
RULE = "Dispatch Rule"
JOB = "versandbote.dispatching.process"
SWEEP_BATCH = 200
ERROR_TITLE = "Versandbote"
# The check Forderungsbote adds to ERPNext's Mode of Payment that declares a mode collected by SEPA direct debit, and
# the mandate it adds to Sales Invoice; both read by name, only when the field exists (docs/en/interfaces.md). With
# Forderungsbote installed, its own function answers whether a mode is collected by direct debit.
DIRECT_DEBIT_FIELD = "sepa_direct_debit"
MANDATE_FIELD = "sepa_mandate"
DIRECT_DEBIT_FUNCTION = "forderungsbote.api.is_sepa_direct_debit"
# How often a job may start to hand over a dispatch without finishing, for example because a stored PDF stops the
# reader of PDFs or the worker, before the dispatch fails instead of blocking the sweep.
INTERRUPTED_HANDOVERS = 3
RULE_ORIGIN = "Rule"
REQUEST_ORIGIN = "Request"
SEND_AGAIN_ORIGIN = "Send Again"
ELSEWHERE_ORIGIN = "Sent Elsewhere"
# Where the document types with an enabled rule of the event Insert are kept, so that the insert of any other document
# asks the database nothing.
INSERT_RULES = "versandbote:insert_rules"
KINDS = (("To", "recipients"), ("CC", "cc"), ("BCC", "bcc"))


class NotReady(Exception):
	"""The stored file a rule attaches is not attached to the document yet."""


class Ended(Exception):
	"""The rule or the document no longer allows the sending; `code` is a key of messages.SEND_PROBLEMS, `detail`
	what the attempt adds to it, such as the dispatch that sent the file before."""

	def __init__(self, code: str, detail: str | None = None):
		super().__init__(code)
		self.code = code
		self.detail = detail


def refusal(code: str, *arguments) -> frappe.ValidationError:
	error = frappe.ValidationError(_(messages.SEND_PROBLEMS[code]).format(*arguments))
	error.code = code
	return error


def values_of(document) -> frappe._dict:
	"""A copy of the values of a document, which a condition reads; changing it changes nothing of the document."""
	values = frappe._dict(document.as_dict(no_nulls=False))
	for key, value in values.items():
		if isinstance(value, list):
			values[key] = [frappe._dict(row) for row in value]
	return values


def rule_holds(rule, document) -> bool:
	if rule.company and document.get("company") != rule.company:
		return False
	if document.get("is_return") and not rule.include_returns:
		return False
	condition = (rule.condition or "").strip()
	return not condition or bool(frappe.safe_eval(condition, None, {"doc": values_of(document)}))


def date_of(rule, document):
	"""The date of a document a rule compares with its start."""
	fields = (rule.date_field,) if rule.date_field else rules.DATE_FIELDS
	found = next((document.get(field) for field in fields if document.get(field)), None)
	return frappe.utils.getdate(found or document.creation)


def before_start(rule, document) -> bool:
	return bool(rule.start_on) and date_of(rule, document) < frappe.utils.getdate(rule.start_on)


def rule_sends(rule, document) -> bool:
	"""Whether a rule holds for a document and has started by its date."""
	return rule_holds(rule, document) and not before_start(rule, document)


def end_reason(document, rule) -> str | None:
	"""Why a dispatch must not be handed over any more, or None."""
	if document.docstatus == 2:
		return "document_cancelled"
	if document.meta.is_submittable and document.docstatus == 0:
		return "document_draft"
	if rule is not None:
		if rule.disabled:
			return "rule_disabled"
		if not rule_holds(rule, document):
			return "rule_does_not_apply"
		if before_start(rule, document):
			return "document_before_start"
	return None


def upfront_problem(rule, document) -> str | None:
	"""Why a sending by a rule is refused before any Dispatch is made, or None."""
	if rule.document_type != document.doctype:
		return "rule_other_doctype"
	return end_reason(document, rule)


def template_for(rule, document) -> str | None:
	"""The e-mail template of a rule for a document: the one of the document's language, else the default."""
	language = (document.get("language") or "") if document is not None else ""
	rows = rule.get("templates") or []
	for wanted in dict.fromkeys(code for code in (language, language.split("-")[0]) if code):
		for row in rows:
			if row.language == wanted:
				return row.email_template
	return rule.email_template


def template_problem(rule, doctype: str, document=None) -> str | None:
	"""Why an e-mail template of a rule cannot give the texts of a document of a type, or None: for a document the
	template of its language, without one every template of the rule."""
	names = (
		[template_for(rule, document)]
		if document is not None
		else [rule.email_template, *(row.email_template for row in rule.get("templates") or [])]
	)
	for name in names:
		if not name:
			continue
		use_html, reference_doctype = frappe.db.get_value(
			"Email Template", name, ["use_html", "reference_doctype"]
		) or (None, None)
		if not use_html:
			return "template_not_html"
		if reference_doctype and reference_doctype != doctype:
			return "template_other_doctype"
	return None


def recipient_problem(recipients, cc, bcc, channel) -> str | None:
	if not contract.uses_recipients(channel):
		return None
	if not recipients:
		return "no_recipient"
	if channel.name == rules.EMAIL and invalid_emails(list(recipients) + list(cc) + list(bcc)):
		return "recipient_invalid"
	return None


def stored_problem(
	document, field: str, content: bytes, require_einvoice, accepted: str | None = None
) -> str | None:
	"""Why a stored file in a field of a document may not go out, or None: it is not the file a dispatch of the
	document and field handed over before, unless accepted; or it must carry an e-invoice and is too large to open
	or carries none. Reads only."""
	if not stored_file_allowed(document, field, fingerprint.digest(content), accepted):
		return "stored_file_changed"
	if require_einvoice:
		if len(content) > einvoice.LARGEST_PDF:
			return "stored_pdf_too_large"
		if not einvoice.embedded_einvoice(content):
			return "einvoice_missing"
	return None


def largest_of(rule) -> int:
	return frappe.utils.cint(rule.largest_file) * 1024 * 1024


def accepted_problem(rule, content: bytes) -> str | None:
	"""Why a rule does not accept a stored file, or None, judged by its content before anything is made of it; a
	photo the rule sends as a PDF counts as one."""
	types = filetypes.accepted(rule.accepted_types)
	if rule.photos_as_pdf and "PDF" in types:
		types = (*types, *photos.KINDS)
	problem = filetypes.problem(content, types, largest_of(rule))
	if problem == "file_type_not_accepted":
		return "file_type_not_accepted"
	return "file_too_large" if problem else None


def linked_refusal(linked) -> str | None:
	"""Why a linked document may not be attached, or None: it is cancelled, or the sender may not read it."""
	if linked.docstatus == 2:
		return "linked_document_cancelled"
	if not frappe.has_permission(linked.doctype, "read", linked):
		return "linked_document_not_readable"
	return None


def holds_or_unknown(rule, document) -> bool:
	"""Whether a rule holds for a document, counting a condition that cannot be evaluated as one that may hold."""
	try:
		return rule_sends(rule, document)
	except Exception:
		return True


def rules_sending_by_itself(rule, document=None) -> list[str]:
	"""The enabled rules of the rule's document type that send by themselves on submit and can send the same
	documents: of no company or of the rule's, and, for a document, holding for it as far as they can be judged."""
	found = []
	for other in frappe.get_all(
		RULE,
		filters={
			"document_type": rule.document_type,
			"disabled": 0,
			"event": ("in", list(rules.SENDING_BY_ITSELF)),
		},
		pluck="name",
		order_by="name asc",
	):
		if other == rule.name:
			continue
		candidate = frappe.get_doc(RULE, other)
		if rule.company and candidate.company and candidate.company != rule.company:
			continue
		if document is not None and not holds_or_unknown(candidate, document):
			continue
		found.append(other)
	return found


def rule_problem(rule, doctype: str, document=None) -> str | None:
	"""The refusal code a sending by the rule would meet, for a type or for one document, without making or sending
	anything: the checks before a Dispatch is made, then those of the hand-over that read the site, through the
	functions the sending runs. What only the sending can meet, such as a template that renders an empty value, a
	refusal of the channel or a change between the check and the sending, it cannot foresee."""
	if rule.event in rules.SENDING_BY_ITSELF:
		return "rule_sends_by_itself"
	if rule.document_type == doctype and rules_sending_by_itself(rule, document):
		return "another_rule_sends_by_itself"
	if document is None:
		if rule.disabled:
			return "rule_disabled"
		if rule.document_type != doctype:
			return "rule_other_doctype"
		return template_problem(rule, doctype)
	try:
		problem = upfront_problem(rule, document)
	except Exception:
		return "condition_error"
	problem = problem or template_problem(rule, doctype, document)
	if problem:
		return problem
	if rule.channel not in registry.channels():
		return "channel_unknown"
	channel = registry.channel(rule.channel)
	problem = recipient_problem(**addresses_of(rule, document, channel), channel=channel)
	if problem:
		return problem
	try:
		files = stored_files(rule, document)
		linked = linked_documents(rule, document, checked=False)
		linked_stored = [
			(row, item, stored_file_in(item, row.file_field))
			for row, item in linked
			if row.source == rules.STORED_FILE
		]
	except NotReady:
		return "stored_file_missing"
	for _row, item in linked:
		problem = linked_refusal(item)
		if problem:
			return problem
	contents = []
	if rule.attachment_source == rules.STORED_FILE and files:
		content = file_content(files[0])
		problem = stored_problem(document, rule.attachment_field, content, rule.require_einvoice)
		if problem:
			return problem
		contents.append(content)
	for row, item, file in linked_stored:
		content = file_content(file)
		problem = stored_problem(item, row.file_field, content, row.require_einvoice)
		if problem:
			return problem
		contents.append(content)
	if rule.attachment_source == rules.ALL_FILES:
		contents += [file_content(file) for file in files]
	for content in contents:
		problem = accepted_problem(rule, content)
		if problem:
			return problem
	if sum(len(content) for content in contents) > LARGEST_MAIL:
		return "attachments_too_large"
	return None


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
			**values,
		}
	)


def existing(rule: str, document, file: str | None = None) -> str | None:
	return frappe.db.get_value(
		DISPATCH, {"rule_key": fingerprint.rule_key(rule, document.doctype, document.name, file)}
	)


def lock_rule(rule: str) -> None:
	"""Locks the row of a rule, which no sending changes, so that two sendings by the same rule take turns."""
	frappe.db.get_value(RULE, rule, "name", for_update=True)


def record_for_rule(rule, document, print_format: str | None = None, file: str | None = None):
	"""The Waiting Dispatch of a rule for a document; None when the rule made one before. The unique rule key refuses a
	second one even when another transaction made the first one meanwhile; the submit relies on it alone and takes no
	lock, so that submits of documents a rule sends do not wait for each other."""
	if existing(rule.name, document, file):
		return None
	dispatch = new_record(
		document,
		rule.channel,
		rule=rule.name,
		rule_key=fingerprint.rule_key(rule.name, document.doctype, document.name, file),
		origin=RULE_ORIGIN,
		file=file,
		target=rule.target or None,
		print_format=print_format or None,
	)
	savepoint = f"versandbote_{frappe.generate_hash(length=8)}"
	frappe.db.savepoint(savepoint)
	try:
		write(dispatch)
	except frappe.DuplicateEntryError, frappe.UniqueValidationError:
		frappe.db.rollback(save_point=savepoint)
		return None
	return dispatch


def record_each(rule, document) -> list:
	"""The new dispatches of a rule for a document: one, or, for a rule with one dispatch per attachment, one for each
	file attached to it that has none yet, and one that waits for a file where none is attached."""
	files = attached_files(document) if rule.split_attachments else []
	made = [record_for_rule(rule, document, file=file) for file in files or [None]]
	return [dispatch for dispatch in made if dispatch]


def waiting_for_a_file(rule, document) -> str | None:
	"""The dispatch of a rule with one dispatch per attachment that was made when the document had no file, still
	waiting or failed since because none came."""
	return frappe.db.get_value(
		DISPATCH,
		{
			"rule_key": fingerprint.rule_key(rule.name, document.doctype, document.name),
			"status": ("in", (dispatch_status.WAITING, dispatch_status.FAILED)),
		},
		"name",
		for_update=True,
	)


def claim(dispatch, file: str) -> None:
	"""Makes a dispatch that waited for a file the one of that file."""
	dispatch.file = file
	dispatch.rule_key = fingerprint.rule_key(
		dispatch.rule, dispatch.document_type, dispatch.document_name, file
	)


def record_file(rule, document, file: str):
	"""The dispatch of a file that was just attached to a document a rule with one dispatch per attachment sends: the
	one that waits for a file takes it, else it gets one of its own; None when it has one."""
	if existing(rule.name, document, file):
		return None
	waiting_name = waiting_for_a_file(rule, document)
	if not waiting_name:
		return record_for_rule(rule, document, file=file)
	dispatch = frappe.get_doc(DISPATCH, waiting_name)
	claim(dispatch, file)
	dispatch.update({"status": dispatch_status.WAITING, "error": None, "waiting_since": None})
	write(dispatch)
	return dispatch


def take_files(dispatch, rule, document) -> None:
	"""A dispatch without a file at its hand-over takes a file that was attached without an event of its own, and
	every further one gets a dispatch of its own."""
	files = attached_files(document)
	for file in files:
		if existing(rule.name, document, file):
			continue
		if not dispatch.file:
			claim(dispatch, file)
			continue
		further = record_for_rule(rule, document, file=file)
		if further:
			schedule(further.name)
	if files and not dispatch.file:
		raise Ended("every_file_dispatched")


def schedule(dispatch: str) -> None:
	frappe.enqueue(JOB, queue="short", enqueue_after_commit=True, dispatch=dispatch)


def insert_rules() -> list[str]:
	"""The document types with an enabled rule of the event Insert."""
	found = frappe.cache.get_value(INSERT_RULES)
	if found is None:
		if not frappe.db.table_exists(RULE):
			return []
		filters = {"event": rules.INSERT, "disabled": 0}
		found = sorted(set(frappe.get_all(RULE, filters=filters, pluck="document_type")))
		frappe.cache.set_value(INSERT_RULES, found)
	return found


def forget_insert_rules() -> None:
	frappe.cache.delete_value(INSERT_RULES)


def on_insert(document, method=None) -> None:
	"""The hook on the insert of any document: a Waiting Dispatch for each rule of its type with the event Insert that
	holds for it, for documents that cannot be submitted. It never fails the insert, not even while the app itself is
	being installed or removed."""
	try:
		wanted = document.doctype in insert_rules()
	except Exception:
		frappe.logger("versandbote").exception("The rules of the event Insert could not be read.")
		return
	if wanted:
		record_event(document, rules.INSERT)


def on_submit(document, method=None) -> None:
	"""The hook on the submit of any document: a Waiting Dispatch for each rule of its type with the event Submit that
	holds for it. A rule that cannot be evaluated is logged and never fails the submit."""
	record_event(document, rules.SUBMIT)


def on_cancel(document, method=None) -> None:
	"""The hook on the cancel of any document: its dispatches that are waiting or failed end as Not Sent, and those
	whose e-mail is still in Frappe's queue have that entry stopped before it goes out and end as Not Sent too. It
	never fails the cancel."""
	savepoint = f"versandbote_{frappe.generate_hash(length=8)}"
	frappe.db.savepoint(savepoint)
	try:
		stop_dispatches_of(document)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		frappe.log_error(title=ERROR_TITLE, reference_doctype=document.doctype, reference_name=document.name)


# The statuses of an entry of Frappe's e-mail queue that the queue would still send.
UNSENT_QUEUE = ("Not Sent", "Partially Sent")


def stop_dispatches_of(document) -> None:
	for name in frappe.get_all(
		DISPATCH,
		filters={
			"document_type": document.doctype,
			"document_name": document.name,
			"status": ("in", (dispatch_status.WAITING, dispatch_status.FAILED, dispatch_status.QUEUED)),
		},
		pluck="name",
		order_by="creation asc, name asc",
	):
		dispatch = frappe.get_doc(DISPATCH, name)
		detail = None
		if dispatch.status == dispatch_status.QUEUED:
			stopped = stop_queued(dispatch)
			if stopped is None:
				continue
			detail = _(messages.QUEUE_STOPPED).format(", ".join(stopped))
		end(dispatch, "document_cancelled", detail)


def stop_queued(dispatch) -> list[str] | None:
	"""Stops the queue entry of the last attempt of a Queued dispatch while the queue has not sent it to everyone:
	the recipients the queue sent to stay Sent, and the addresses it was stopped for are returned; None when there
	was nothing to stop."""
	attempt = dispatch.attempts[-1] if dispatch.attempts else None
	if not attempt or attempt.reference_type != "Email Queue" or not attempt.reference_name:
		return None
	queue = frappe.db.get_value("Email Queue", attempt.reference_name, "status", for_update=True)
	if queue not in UNSENT_QUEUE:
		return None
	states = frappe.get_all(
		"Email Queue Recipient",
		filters={"parent": attempt.reference_name, "parenttype": "Email Queue"},
		fields=["recipient", "status"],
	)
	sent = {(row.recipient or "").lower() for row in states if row.status == "Sent"}
	for row in dispatch.recipients:
		if (row.address or "").lower() in sent:
			row.status = dispatch_status.SENT
	frappe.db.set_value(
		"Email Queue",
		attempt.reference_name,
		{"status": "Error", "error": _(messages.SEND_PROBLEMS["document_cancelled"])},
	)
	return [row.recipient for row in states if (row.recipient or "").lower() not in sent]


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
			if not rule_sends(rule, document):
				continue
			made = record_each(rule, document)
		except Exception:
			frappe.db.rollback(save_point=savepoint)
			frappe.log_error(
				title=ERROR_TITLE, reference_doctype=document.doctype, reference_name=document.name
			)
			continue
		for dispatch in made:
			schedule(dispatch.name)
			recorded.append(dispatch.name)
	return recorded


def process(dispatch: str) -> None:
	"""The job: hands a Waiting Dispatch to its channel. A Dispatch in any other status, such as one a second job
	handled before, is left alone; the row lock keeps two jobs from handing over the same Dispatch. Before the
	hand-over the job counts it as started and commits that, so that a hand-over that never finishes, because a PDF
	stops its reader or the worker, moves the dispatch to the back of the sweep and fails it after a few starts."""
	if frappe.db.get_value(DISPATCH, dispatch, "status", for_update=True) != dispatch_status.WAITING:
		return
	started = (frappe.db.get_value(DISPATCH, dispatch, "handovers_started") or 0) + 1
	if started > INTERRUPTED_HANDOVERS:
		fail(frappe.get_doc(DISPATCH, dispatch), refusal("handover_interrupted", INTERRUPTED_HANDOVERS))
		return
	frappe.db.set_value(DISPATCH, dispatch, "handovers_started", started)
	shared = shared_by(dispatch)
	if getattr(frappe.local, "job", None):
		# Only in a job of its own: a call inside another transaction leaves the commit to its caller.
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the start must outlive a hand-over that never finishes
		if frappe.db.get_value(DISPATCH, dispatch, "status", for_update=True) != dispatch_status.WAITING:
			return
	for doctype, name in shared:
		# Before anything else is read, so that what is read next knows what a hand-over that held the lock sent.
		frappe.db.get_value(doctype, name, "name", for_update=True)
	record = frappe.get_doc(DISPATCH, dispatch)
	hand_over(record)
	frappe.db.set_value(DISPATCH, dispatch, "handovers_started", 0)


def shared_by(dispatch: str) -> list[tuple[str, str]]:
	"""What two dispatches that may send the same file have in common, so that their hand-overs take turns: the rule
	of a dispatch of one attachment, and a target that takes each file only once."""
	row = frappe.db.get_value(DISPATCH, dispatch, ["rule", "file", "target"], as_dict=True)
	found = [(RULE, row.rule)] if row.rule and row.file else []
	if row.target and frappe.db.get_value("Dispatch Target", row.target, "once_per_file"):
		found.append(("Dispatch Target", row.target))
	return found


def on_file_updated(file, method=None) -> None:
	"""A file moved to another document counts as attached to it now; any other change of a file sends nothing."""
	before = file.get_doc_before_save()
	if before and (before.attached_to_doctype, before.attached_to_name) != (
		file.attached_to_doctype,
		file.attached_to_name,
	):
		on_file_inserted(file)


def file_attached(file) -> None:
	"""A file attached to a document after its event, for each rule with one dispatch per attachment that sends the
	document. It never fails the upload, not even while the database lacks the columns a new version brings; the
	savepoint keeps the transaction of the upload usable after a query that failed."""
	savepoint = f"versandbote_{frappe.generate_hash(length=8)}"
	frappe.db.savepoint(savepoint)
	try:
		names = frappe.get_all(
			RULE,
			filters={
				"document_type": file.attached_to_doctype,
				"disabled": 0,
				"split_attachments": 1,
				"event": ("in", list(rules.SENDING_BY_ITSELF)),
			},
			pluck="name",
			order_by="name asc",
		)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		frappe.logger("versandbote").exception(
			"The rules with one dispatch per attachment could not be read."
		)
		return
	for name in names:
		savepoint = f"versandbote_{frappe.generate_hash(length=8)}"
		frappe.db.savepoint(savepoint)
		try:
			document = frappe.get_doc(file.attached_to_doctype, file.attached_to_name)
			rule = frappe.get_doc(RULE, name)
			dispatch = None if end_reason(document, rule) else record_file(rule, document, file.name)
		except Exception:
			frappe.db.rollback(save_point=savepoint)
			frappe.log_error(
				title=ERROR_TITLE,
				reference_doctype=file.attached_to_doctype,
				reference_name=file.attached_to_name,
			)
			continue
		if dispatch:
			schedule(dispatch.name)


def on_file_inserted(file, method=None) -> None:
	"""A file attached to a document gets its dispatch from a rule with one dispatch per attachment, and one attached
	to a field may be the stored file a Waiting Dispatch of the document waits for."""
	if not (file.attached_to_doctype and file.attached_to_name) or file.is_folder:
		return
	file_attached(file)
	if not file.attached_to_field:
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


@contextmanager
def masking():
	"""The scope in which values a channel registers with api.mask are masked: the outermost scope, such as one
	dispatch of the sweep, forgets them at its end; an inner one, such as its hand-over, keeps them for it."""
	outermost = getattr(frappe.local, "versandbote_masked", None) is None
	if outermost:
		frappe.local.versandbote_masked = []
	try:
		yield
	finally:
		if outermost:
			frappe.local.versandbote_masked = None


def _each_on_its_own(names: list[str], step) -> None:
	"""Runs a step for each dispatch in a transaction of its own, so that one dispatch that fails or waits for a lock
	neither holds the locks of the others nor stops them."""
	for name in names:
		with masking():
			try:
				step(name)
				frappe.db.commit()  # nosemgrep: frappe-manual-commit -- one dispatch per transaction in the sweep
			except Exception:
				frappe.db.rollback()
				target = frappe.db.get_value(DISPATCH, name, "target")
				frappe.log_error(
					title=ERROR_TITLE,
					message=without_secrets(frappe.get_traceback(), target),
					reference_doctype=DISPATCH,
					reference_name=name,
				)


def sweep() -> None:
	"""Every five minutes: the Waiting dispatches once more, and the status of what the channels queued."""
	_each_on_its_own(waiting_to_hand_over(), swept)
	_each_on_its_own(
		frappe.get_all(
			DISPATCH,
			filters={"status": dispatch_status.QUEUED},
			pluck="name",
			order_by="modified asc",
			limit=SWEEP_BATCH,
		),
		follow,
	)


def swept(name: str) -> None:
	"""A waiting dispatch in the sweep: handed over at once, or, where its channel hands over only once, in a job of
	its own, so that a slow service never lets the time of the sweep run out in the middle of a hand-over."""
	channel = registry.channels().get(frappe.db.get_value(DISPATCH, name, "channel"))
	if channel is not None and contract.hands_over_once(channel):
		schedule(name)
	else:
		process(name)


def waiting_to_hand_over() -> list[str]:
	return frappe.get_all(
		DISPATCH,
		filters={"status": dispatch_status.WAITING},
		pluck="name",
		order_by="modified asc",
		limit=SWEEP_BATCH,
	)


def follow(name: str) -> None:
	"""The status the channel reports for the last attempt of a Queued dispatch, for it and for its recipients; what
	the channel registers with api.mask meanwhile is masked in the error."""
	with masking():
		followed(name)


def followed(name: str) -> None:
	if frappe.db.get_value(DISPATCH, name, "status", for_update=True) != dispatch_status.QUEUED:
		return
	dispatch = frappe.get_doc(DISPATCH, name)
	attempt = dispatch.attempts[-1] if dispatch.attempts else None
	if attempt is None:
		return
	found = contract.check_status(
		registry.channel(dispatch.channel).status(attempt.reference_type, attempt.reference_name)
	)
	if found is None or found["status"] == dispatch_status.QUEUED:
		return
	for row in dispatch.recipients:
		state = found["recipients"].get((row.address or "").lower())
		if state and row.status != dispatch_status.SENT:
			row.status = state
	dispatch.error = without_secrets(found["error"], dispatch.target) or None
	status = settle_recipients(dispatch, found["status"])
	attempt.status = status
	attempt.error = dispatch.error
	dispatch.status = status
	if status == dispatch_status.SENT:
		dispatch.sent_on = now_datetime()
	write(dispatch)


def stored_file(rule, document):
	"""The file stored in the attach field of the rule, attached to the document; NotReady while there is none."""
	return stored_file_in(document, rule.attachment_field)


def stored_file_in(document, field: str):
	"""The file stored in an attach field of a document, attached to it; NotReady while there is none."""
	url = document.get(field)
	found = url and frappe.get_all(
		"File",
		filters={"file_url": url, "attached_to_doctype": document.doctype, "attached_to_name": document.name},
		pluck="name",
		order_by="creation desc, name desc",
		limit=1,
	)
	if not found:
		raise NotReady
	return frappe.get_doc("File", found[0])


def attached_files(document) -> list[str]:
	"""The names of the files attached to a document, oldest first."""
	return frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": document.doctype,
			"attached_to_name": document.name,
			"is_folder": 0,
		},
		pluck="name",
		order_by="creation asc, name asc",
	)


def file_of(dispatch, document) -> list:
	"""The one file of a dispatch of one attachment, still attached to the document; NotReady while it has none."""
	if not dispatch.file:
		raise NotReady
	if dispatch.file not in attached_files(document):
		raise refusal("file_no_longer_attached")
	return [frappe.get_doc("File", dispatch.file)]


def stored_files(rule, document) -> list:
	source = rule.attachment_source
	if source == rules.STORED_FILE:
		return [stored_file(rule, document)]
	if source == rules.ALL_FILES:
		return [frappe.get_doc("File", name) for name in attached_files(document)]
	return []


def default_print_format(doctype: str) -> str:
	"""The print format the desk prints a document of the type in when none is chosen."""
	return frappe.get_meta(doctype).default_print_format or "Standard"


def print_file_name(document) -> str:
	"""The name Frappe gives the PDF of a document; a Dispatch keeps one print per document under it."""
	return str(document.name).replace(" ", "").replace("/", "-") + ".pdf"


def print_file(document, print_format: str, dispatch):
	"""The PDF of the document in a print format, kept as a private file of the Dispatch; a Dispatch sent again sends
	the PDF it rendered first."""
	kept = frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": DISPATCH,
			"attached_to_name": dispatch.name,
			"file_name": print_file_name(document),
		},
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


def photo_file(file, dispatch):
	"""The PDF of one page made from a photo of the document, kept as a private file of the Dispatch."""
	content = file_content(file)
	try:
		made = photos.as_pdf(content)
	except photos.UnreadablePhoto:
		raise refusal("photo_unreadable", file.file_name) from None
	kept = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": (file.file_name or file.name).rsplit(".", 1)[0] + ".pdf",
			"content": made,
			"is_private": 1,
			"attached_to_doctype": DISPATCH,
			"attached_to_name": dispatch.name,
		}
	).insert(ignore_permissions=True)
	kept.flags.source_sha256 = fingerprint.digest(content)
	return kept


def accepted_files(rule, files: list, dispatch) -> list:
	"""The files of a sending as the recipient takes them: photos as PDF where the rule says so, everything else as it
	is; a file that does not fit the rule is refused by its name and never changed to fit."""
	found = [photo_file(file, dispatch) if rule.photos_as_pdf and is_photo(file) else file for file in files]
	types = filetypes.accepted(rule.accepted_types)
	for file in found:
		problem = filetypes.problem(file_content(file), types, largest_of(rule))
		if problem:
			detail = rule.largest_file if problem == "file_too_large" else ", ".join(types)
			raise refusal(problem, file.file_name, detail)
	return found


def recipients_of(rule, document, channel) -> tuple[str, ...]:
	if rule.recipient_source == rules.FIXED:
		return split(rule.recipients)
	if rule.recipient_source == rules.FROM_FIELD:
		return split(document.get(rule.recipient_field))
	return contract.check_contact(channel.contact(document))


def addresses_of(rule, document, channel) -> dict:
	"""The recipients of a rule for a document, by kind; none for a channel that sends to its target only."""
	if not contract.uses_recipients(channel):
		return {"recipients": (), "cc": (), "bcc": ()}
	return {
		"recipients": recipients_of(rule, document, channel),
		"cc": split(rule.cc),
		"bcc": split(rule.bcc),
	}


def formatted_of(document) -> dict:
	"""The values of the document as the desk shows them, such as an amount with its currency."""
	found = {}
	for field in document.meta.fields:
		if field.fieldtype in frappe.model.table_fields or field.fieldtype in frappe.model.no_value_fields:
			continue
		try:
			found[field.fieldname] = document.get_formatted(field.fieldname)
		except Exception:
			found[field.fieldname] = document.get(field.fieldname)
	found["name"] = document.name
	return found


def forderungsbote_installed() -> bool:
	return "forderungsbote" in frappe.get_installed_apps()


def declared_direct_debit():
	"""The check of the field on Mode of Payment, read without regard to the rights of the person sending: the wording
	of payment discloses no record of a mode. None when the field does not exist."""
	if not frappe.get_meta("Mode of Payment").has_field(DIRECT_DEBIT_FIELD):
		return None
	collected = set(frappe.get_all("Mode of Payment", filters={DIRECT_DEBIT_FIELD: 1}, pluck="name"))
	return lambda mode: mode in collected


def asked_with_fallback(function, fallback):
	"""Forderungsbote's own answer, or the field's when that function refuses the person sending; its refusal leaves
	no message for the person."""

	def collected(mode) -> bool:
		messages_before = len(frappe.local.message_log)
		try:
			return bool(function(mode))
		except frappe.PermissionError:
			del frappe.local.message_log[messages_before:]
			return bool(fallback and fallback(mode))

	return collected


def direct_debit_check():
	"""Whether a mode of payment is collected by SEPA direct debit, as a function; None when the site has no such
	declaration. With Forderungsbote installed and offering its function, the function answers; an installed state
	without it uses the field."""
	fallback = declared_direct_debit()
	if forderungsbote_installed():
		try:
			function = frappe.get_attr(DIRECT_DEBIT_FUNCTION)
		except AttributeError, ImportError:
			function = None
		if function is not None:
			return asked_with_fallback(function, fallback)
	return fallback


def payment_wording_of(document) -> str:
	rows = [
		(row.get("mode_of_payment"), Decimal(str(row.get("payment_amount") or 0)))
		for row in document.get("payment_schedule") or []
	]
	mandate = document.get(MANDATE_FIELD) if document.meta.has_field(MANDATE_FIELD) else None
	outstanding = Decimal(str(document.get("outstanding_amount") or 0))
	return wording.payment_wording(rows, direct_debit_check(), mandate=mandate, outstanding=outstanding)


def template_context(document) -> dict:
	"""What a template may use: the values of the document by their names, as Frappe's e-mail dialog offers them,
	and also as `doc`; `formatted`, the same values formatted; `payment_wording`, which says whether the document is
	settled, collected by direct debit, asks for a transfer, or is neither known to be collected nor to be paid by
	transfer; and `email_signature` and `email_footer` as empty texts, because the e-mail queue adds both."""
	values = values_of(document)
	return {
		**texts.frozen(values),
		"email_signature": "",
		"email_footer": "",
		"doc": texts.frozen(values, "doc"),
		"formatted": texts.frozen(formatted_of(document), "formatted"),
		"payment_wording": payment_wording_of(document),
	}


def template_texts(rule, document) -> tuple[str, str]:
	"""Subject and body of the e-mail template of a rule, which must still be in HTML mode and meant for the rule's
	document type. A rule without a template, of a channel other than e-mail, has the title of the document as its
	subject and no text."""
	if not rule.email_template:
		return document.get_title() or document.name, ""
	problem = template_problem(rule, document.doctype, document)
	if problem:
		raise refusal(problem)
	template = frappe.get_doc("Email Template", template_for(rule, document))
	return template.subject or "", template.response_html or ""


def rendered(rule, document) -> tuple[str, str]:
	"""Subject and text rendered by Versandbote's own strict rendering, not by the template's methods."""
	subject_template, body_template = template_texts(rule, document)
	try:
		context = template_context(document)
		return texts.render(subject_template, context, html=False), texts.render(
			body_template, context, html=True
		)
	except texts.TextError as error:
		raise frappe.ValidationError(_(messages.TEXT_PROBLEMS[error.code]).format(error.detail)) from error


# The largest sum of the attachments of one message; a larger one is refused before it reaches the channel.
LARGEST_MAIL = 20 * 1024 * 1024
# The statuses of a dispatch whose content reached its channel; only such a dispatch fixes the stored file.
HANDED_OVER = (dispatch_status.QUEUED, dispatch_status.SENT, dispatch_status.UNKNOWN)


def stored_reference(document, field: str) -> str | None:
	"""The SHA-256 of the stored file in a field of a document that the last dispatch handed over to its channel, or
	None while no dispatch handed one over; a failed attempt fixes nothing."""
	found = frappe.get_all(
		DISPATCH,
		filters={
			"document_type": document.doctype,
			"document_name": document.name,
			"stored_field": field,
			"stored_sha256": ("is", "set"),
			"status": ("in", HANDED_OVER),
		},
		pluck="stored_sha256",
		order_by="creation desc, name desc",
		limit=1,
	)
	return found[0] if found else None


def stored_file_allowed(document, field: str, digest: str, accepted: str | None = None) -> bool:
	"""Whether a stored file may go out: it is the one handed over before, or none was, or a manager accepted it."""
	reference = stored_reference(document, field)
	return reference in (None, digest) or accepted == digest


def accept_stored_file(record, reason: str) -> None:
	"""Accepts the file now stored in the field of a failed dispatch in place of the one handed over before, with
	the reason, the earlier and the new SHA-256 and who accepted it recorded on the dispatch; the caller sends it
	again."""
	document = frappe.get_doc(record.document_type, record.document_name)
	document.check_permission("email")
	if not (reason or "").strip():
		raise refusal("accept_reason_missing")
	if record.status != dispatch_status.FAILED or not record.stored_field or not record.rule:
		raise refusal("accept_only_failed")
	try:
		(file,) = stored_files(frappe.get_doc(RULE, record.rule), document)
	except NotReady:
		raise refusal("stored_file_missing") from None
	record.update(
		{
			"previous_sha256": stored_reference(document, record.stored_field),
			"accepted_sha256": fingerprint.digest(file_content(file)),
			"accepted_by": frappe.session.user,
			"accepted_on": now_datetime(),
			"accepted_reason": reason.strip(),
			"handovers_started": 0,
		}
	)
	write(record)


def check_stored(dispatch, rule, document, files: list) -> None:
	"""The stored file in a field of a document is the one an earlier dispatch handed over: a field pointed at
	another file since is refused, unless a manager accepted the new file on this dispatch. A stored PDF that must
	carry an e-invoice is refused when it is too large to open or has none."""
	if rule.attachment_source != rules.STORED_FILE or not files:
		return
	(file,) = files
	content = file_content(file)
	digest = fingerprint.digest(content)
	dispatch.stored_field, dispatch.stored_file, dispatch.stored_sha256 = (
		rule.attachment_field,
		file.name,
		digest,
	)
	problem = stored_problem(
		document, rule.attachment_field, content, rule.require_einvoice, dispatch.get("accepted_sha256")
	)
	if problem:
		raise refusal(problem)


def linked_documents(rule, document, checked: bool = True) -> list:
	"""Each enabled row of the linked attachments of a rule with each document it links, in the order of the rows
	and of the table, each document once per row; checked, a linked document that is cancelled or that the sender may
	not read is refused."""
	found = []
	for row in rule.get("linked_attachments") or []:
		if not row.enabled:
			continue
		rows = (document.get(row.table_field) or []) if row.table_field else [document]
		meta = frappe.get_meta(rows[0].doctype) if rows else None
		link = meta.get_field(row.link_field) if meta else None
		for name in dict.fromkeys(item.get(row.link_field) for item in rows if item.get(row.link_field)):
			linked = frappe.get_doc(link.options, name)
			problem = linked_refusal(linked) if checked else None
			if problem:
				raise refusal(problem)
			found.append((row, linked))
	return found


def linked_files(dispatch, rule, document) -> list:
	"""The attachments of the linked documents: the stored file of a field, with the same checks as the stored file
	of the document itself for that linked document and field, or a print in a print format."""
	files = []
	for row, linked in linked_documents(rule, document):
		if row.source == rules.STORED_FILE:
			file = stored_file_in(linked, row.file_field)
			problem = stored_problem(linked, row.file_field, file_content(file), row.require_einvoice)
			if problem:
				raise refusal(problem)
			files.append(file)
		else:
			files.append(
				print_file(linked, row.print_format or default_print_format(linked.doctype), dispatch)
			)
	return files


def request_of(rule, document, files: list) -> dict | None:
	"""The path and the fields of the request a rule of the channel HTTP Request makes, rendered from the document
	and its first file; a field whose value is empty is left out. None for a rule of any other channel."""
	if rule.channel != rules.HTTP:
		return None
	context = template_context(document)
	if files:
		name = files[0].file_name or files[0].name
		context["attachment"] = texts.frozen({"file_name": name}, "attachment")
	try:
		fields = [
			[row.field_name, texts.render(row.value, context, html=False)] for row in rule.get("http_fields")
		]
		return {
			"path": texts.render_path(rule.http_path, context),
			"body": rule.http_body,
			"file_field": rule.http_file_field or None,
			"fields": [field for field in fields if field[1]],
		}
	except texts.TextError as error:
		raise frappe.ValidationError(_(messages.TEXT_PROBLEMS[error.code]).format(error.detail)) from error


def compose_from_rule(dispatch, rule, document, channel) -> tuple[dict, list]:
	files = file_of(dispatch, document) if rule.split_attachments else stored_files(rule, document)
	check_stored(dispatch, rule, document, files)
	addresses = addresses_of(rule, document, channel)
	if rule.attachment_source == rules.PRINT_FORMAT:
		print_format = (
			dispatch.get("print_format") or rule.print_format or default_print_format(document.doctype)
		)
		files.append(print_file(document, print_format, dispatch))
	for file in linked_files(dispatch, rule, document):
		if file.name not in {found.name for found in files}:
			files.append(file)
	files = accepted_files(rule, files, dispatch)
	subject, body = rendered(rule, document)
	values = {
		"request": request_of(rule, document, files),
		**addresses,
		"email_template": template_for(rule, document) or None,
		"subject": subject,
		"message": body,
		"sender_account": rule.sender_account or None,
		"sender_name": rule.sender_name or None,
	}
	return values, files


def compose_from_record(dispatch) -> tuple[dict, list]:
	addresses = {
		field: tuple(row.address for row in dispatch.recipients if row.kind == kind) for kind, field in KINDS
	}
	values = {
		**addresses,
		"request": json.loads(dispatch.request) if dispatch.get("request") else None,
		"email_template": dispatch.email_template or None,
		"subject": dispatch.subject or "",
		"message": dispatch.message or "",
		"sender_account": dispatch.sender_account or None,
		"sender_name": None,
	}
	return values, [frappe.get_doc("File", row.file) for row in dispatch.attachments]


def refuse_sent_before(dispatch, rule, attachments: list[dict]) -> None:
	"""Ends a dispatch whose file went out before, or may have: to the same target, where the target takes each file
	only once, or for the same document by the same rule, where that rule sends each attachment by itself. A file is
	told by its content, a photo by the photo and not by the PDF made from it. A dispatch a person sent again on
	purpose is not held back."""
	if dispatch.origin == SEND_AGAIN_ORIGIN or not attachments:
		return
	scopes = []
	if dispatch.target and frappe.db.get_value("Dispatch Target", dispatch.target, "once_per_file"):
		scopes.append({"target": dispatch.target})
	if rule is not None and rule.split_attachments:
		scopes.append(
			{
				"rule": rule.name,
				"document_type": dispatch.document_type,
				"document_name": dispatch.document_name,
			}
		)
	if not scopes:
		return
	digests = {attachment["source_sha256"] for attachment in attachments}
	rows = frappe.get_all(
		"Dispatch Attachment",
		filters={"parenttype": DISPATCH, "parent": ("!=", dispatch.name)},
		or_filters={"source_sha256": ("in", list(digests)), "sha256": ("in", list(digests))},
		fields=["parent", "sha256", "source_sha256"],
	)
	before = {
		name
		for scope in scopes
		for counted in ({"status": ("in", HANDED_OVER)}, {"origin": ELSEWHERE_ORIGIN})
		for name in frappe.get_all(
			DISPATCH,
			filters={
				**scope,
				"name": ("in", [row.parent for row in rows] or [""]),
				**counted,
			},
			pluck="name",
		)
	}
	sent = {digest for row in rows if row.parent in before for digest in (row.sha256, row.source_sha256)}
	if digests <= sent:
		raise Ended("file_already_sent", ", ".join(sorted(before)))
	if digests & sent:
		raise refusal("some_files_already_sent")


def already_sent(dispatch) -> set[str]:
	return {(row.address or "").lower() for row in dispatch.recipients if row.status == dispatch_status.SENT}


def checked_target(channel, target: str | None) -> str | None:
	"""The target a channel sends to: one of its own and enabled for a channel that uses one, none for any other."""
	if not channel.uses_target:
		if target:
			raise refusal("target_not_used")
		return None
	if not target:
		raise refusal("target_missing")
	row = frappe.db.get_value("Dispatch Target", target, ["channel", "disabled"], as_dict=True)
	if row is None:
		raise frappe.DoesNotExistError(target)
	if row.channel != channel.name:
		raise refusal("target_other_channel")
	if row.disabled:
		raise frappe.ValidationError(_(messages.TARGET_DISABLED))
	return target


def masked_values(target: str | None) -> list[str]:
	"""What no error text may repeat: every form of the secret of the target a dispatch uses, its secret address as
	it was entered and in lower case, and every value a channel registered while it handed the dispatch over
	(api.mask), such as a token its provider handed back."""
	found = list(getattr(frappe.local, "versandbote_masked", None) or ())
	if target and frappe.db.exists("Dispatch Target", target):
		from frappe.utils.password import get_decrypted_password

		secret = get_decrypted_password("Dispatch Target", target, "secret", raise_exception=False) or ""
		username = frappe.db.get_value("Dispatch Target", target, "username")
		found += targets.forms_of(secret, username)
		address = (
			get_decrypted_password("Dispatch Target", target, "secret_address", raise_exception=False) or ""
		)
		found += [address, address.lower()]
	return found


def without_secrets(text: str | None, target: str | None) -> str:
	return targets.redact(text, masked_values(target))


def message_for(dispatch, channel, values: dict, files: list) -> dict:
	problem = recipient_problem(values["recipients"], values["cc"], values["bcc"], channel)
	if problem:
		raise refusal(problem)
	if sum(len(file_content(file)) for file in files) > LARGEST_MAIL:
		raise refusal("attachments_too_large")
	attachments = []
	for file in files:
		content = file_content(file)
		digest = fingerprint.digest(content)
		attachments.append(
			{
				"file": file.name,
				"file_name": file.file_name,
				"sha256": digest,
				"source_sha256": file.flags.get("source_sha256") or digest,
				"size": len(content),
			}
		)
	return {
		"dispatch": dispatch.name,
		"document_type": dispatch.document_type,
		"document_name": dispatch.document_name,
		"key": fingerprint.dispatch_key(frappe.local.site, dispatch.name, str(dispatch.creation)),
		"target": checked_target(channel, dispatch.target),
		"attachments": attachments,
		**values,
	}


def keep_message(dispatch, message: dict, sent: set[str]) -> None:
	"""What the Dispatch keeps of the message: recipients, text and attachments exactly as composed."""
	digests = [attachment["sha256"] for attachment in message["attachments"]]
	dispatch.subject = message["subject"]
	dispatch.message = message["message"]
	dispatch.request = json.dumps(message["request"], ensure_ascii=False) if message["request"] else None
	dispatch.email_template = message.get("email_template")
	dispatch.sender_account = message["sender_account"]
	dispatch.content_hash = fingerprint.content_hash(
		message["subject"], dispatch.request or message["message"], digests
	)
	dispatch.set("recipients", [])
	for kind, field in KINDS:
		for address in message[field]:
			state = dispatch_status.SENT if address.lower() in sent else dispatch_status.QUEUED
			dispatch.append("recipients", {"kind": kind, "address": address, "status": state})
	dispatch.set("attachments", [])
	for attachment in message["attachments"]:
		dispatch.append(
			"attachments",
			{key: attachment[key] for key in ("file", "file_name", "sha256", "source_sha256", "size")},
		)


def without(message: dict, sent: set[str]) -> dict:
	"""The message without the recipients the channel reported as sent in an earlier attempt."""
	return message | {
		field: tuple(a for a in message[field] if a.lower() not in sent) for _kind, field in KINDS
	}


def record_attempt(dispatch, status: str, **values) -> None:
	"""One attempt with what it handed over: subject, text, recipients and attachments as the Dispatch holds them now,
	so that a later attempt, which replaces them on the Dispatch, leaves this one as it was."""
	dispatch.append(
		"attempts",
		{
			"attempted_on": now_datetime(),
			"status": status,
			"content_hash": dispatch.content_hash,
			"subject": dispatch.subject,
			"message": dispatch.message,
			"recipients": "\n".join(f"{row.kind}: {row.address}" for row in dispatch.recipients),
			"attachments": "\n".join(f"{row.sha256}  {row.file_name}" for row in dispatch.attachments),
			**values,
		},
	)


def follow_attempt(dispatch, status: str) -> None:
	"""Each recipient the channel has not reported as sent takes the outcome of the attempt, so that no row says
	Queued for a mail that never went into a queue."""
	for row in dispatch.recipients:
		if row.status != dispatch_status.SENT:
			row.status = status


def tried(dispatch) -> None:
	"""Ends a dispatch of a rule in test mode with everything it would have sent. It gives its key back, so that the
	document can still be sent by the rule once a person asks for it."""
	note = _(messages.TEST_MODE_NOTE)
	follow_attempt(dispatch, dispatch_status.NOT_SENT)
	dispatch.update({"status": dispatch_status.NOT_SENT, "error": note, "test_mode": 1, "rule_key": None})
	record_attempt(dispatch, dispatch_status.NOT_SENT, error=note)
	write(dispatch)


def mark_as_sent(rule, document, reason: str) -> list[str]:
	"""Records that a document, or each of its files for a rule with one dispatch per attachment, was sent by other
	means, so that the rule never sends it. A dispatch that waits or failed becomes that record; one that was handed
	over stays as it is. The files are kept with their hashes, so that a target that takes each file once knows
	them."""
	names = attached_files(document) if rule.split_attachments else [None]
	if not names:
		raise refusal("nothing_to_mark")
	found = []
	for name in names:
		key = existing(rule.name, document, name)
		dispatch = frappe.get_doc(DISPATCH, key) if key else record_for_rule(rule, document, file=name)
		if dispatch is None:
			raise frappe.QueryDeadlockError(_(messages.SEND_PROBLEMS["sending_concurrent"]))
		if dispatch.status in (dispatch_status.WAITING, dispatch_status.FAILED):
			mark(dispatch, rule, document, reason)
		found.append(dispatch.name)
	return found


def mark(dispatch, rule, document, reason: str) -> None:
	try:
		files = [frappe.get_doc("File", dispatch.file)] if dispatch.file else stored_files(rule, document)
	except NotReady:
		files = []
	note = _(messages.SENT_ELSEWHERE_NOTE).format(reason)
	dispatch.set("attachments", [])
	for file in files:
		content = file_content(file)
		digest = fingerprint.digest(content)
		dispatch.append(
			"attachments",
			{
				"file": file.name,
				"file_name": file.file_name,
				"sha256": digest,
				"source_sha256": digest,
				"size": len(content),
			},
		)
	follow_attempt(dispatch, dispatch_status.NOT_SENT)
	dispatch.update({"status": dispatch_status.NOT_SENT, "origin": ELSEWHERE_ORIGIN, "error": note})
	record_attempt(dispatch, dispatch_status.NOT_SENT, error=note)
	write(dispatch)


def end(dispatch, code: str, detail: str | None = None) -> None:
	reason = _(messages.SEND_PROBLEMS[code])
	follow_attempt(dispatch, dispatch_status.NOT_SENT)
	dispatch.status = dispatch_status.NOT_SENT
	dispatch.error = reason
	record_attempt(dispatch, dispatch_status.NOT_SENT, error=f"{reason} {detail}" if detail else reason)
	write(dispatch)


def fail(dispatch, error: Exception) -> None:
	text = (
		dispatch_status.short_error(without_secrets(strip_html(str(error)), dispatch.target))
		or type(error).__name__
	)
	follow_attempt(dispatch, dispatch_status.FAILED)
	# A print rendered in the attempt was rolled back with it; the attempt keeps only the files that remain.
	dispatch.set(
		"attachments",
		[row for row in dispatch.attachments if not row.file or frappe.db.exists("File", row.file)],
	)
	dispatch.status = dispatch_status.FAILED
	dispatch.error = text
	record_attempt(dispatch, dispatch_status.FAILED, error=text)
	write(dispatch)


def unsubscribed() -> str:
	return _(messages.SEND_PROBLEMS["unsubscribed"])


def settle_recipients(dispatch, status: str) -> str:
	"""The status of a dispatch once each recipient has its own: a recipient that failed fails the dispatch, which is
	never Sent while a recipient was left out."""
	if any(row.status == dispatch_status.FAILED for row in dispatch.recipients):
		dispatch.error = dispatch.error or unsubscribed()
		if status == dispatch_status.SENT or all(
			row.status == dispatch_status.FAILED for row in dispatch.recipients
		):
			return dispatch_status.FAILED
	return status


def wait(dispatch, rule) -> None:
	"""A dispatch whose stored file is not there yet waits, until the hours of its rule have passed; then it fails,
	and can be sent again once the file is there."""
	moment = now_datetime()
	since = dispatch.waiting_since or moment
	if waiting.waited_too_long(frappe.utils.get_datetime(since), rule.wait_hours if rule else None, moment):
		fail(dispatch, refusal("stored_file_never_arrived"))
		return
	dispatch.status = dispatch_status.WAITING
	dispatch.waiting_since = since
	write(dispatch)


def document_and_rule(dispatch):
	document = frappe.get_doc(dispatch.document_type, dispatch.document_name)
	rule = frappe.get_doc(RULE, dispatch.rule) if dispatch.rule else None
	return document, rule


def hand_over(dispatch) -> None:
	"""Hands a Dispatch to its channel and records the outcome as one attempt: Queued or Sent with the channel's
	reference, Waiting for a stored file, Not Sent when the rule or the document no longer allows it, or Failed with
	the error. It never raises for a failure of the channel or of the document. What a channel registers with
	api.mask during the hand-over is masked in its error and forgotten after it, or after the step of the sweep
	that runs it."""
	with masking():
		handed_over(dispatch)


def start(dispatch) -> None:
	"""Hands a Dispatch over in the transaction of the caller, or, where its channel hands over only once, leaves it
	Waiting for a job of its own: that hand-over commits before it begins, which only a job may do."""
	channel = registry.channels().get(dispatch.channel)
	if channel is not None and contract.hands_over_once(channel):
		dispatch.status = dispatch_status.WAITING
		write(dispatch)
		schedule(dispatch.name)
	else:
		hand_over(dispatch)


def begin(dispatch) -> None:
	"""Records a hand-over that cannot be taken back before it begins: the dispatch and its attempt are Unknown and
	committed, so that whatever happens from here on, a stopped worker included, never makes it go out twice; only
	the answer of the channel makes them Sent or Failed."""
	dispatch.status = dispatch_status.UNKNOWN
	dispatch.error = _(messages.HAND_OVER_OPEN)
	dispatch.queued_on = now_datetime()
	follow_attempt(dispatch, dispatch_status.UNKNOWN)
	record_attempt(dispatch, dispatch_status.UNKNOWN, error=dispatch.error)
	write(dispatch)
	if getattr(frappe.local, "job", None):
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the record must outlive a hand-over that never comes back


def handed_over_once(dispatch, channel, message: dict) -> None:
	"""The one hand-over of a channel that cannot take it back. An answer decides; an error of the channel says
	nothing about what arrived, so the dispatch stays Unknown with that error."""
	begin(dispatch)
	attempt = dispatch.attempts[-1]
	try:
		sent = contract.check_sent(channel.send(message))
	except Exception as error:
		sent = {"status": dispatch_status.UNKNOWN, "error": strip_html(str(error)) or type(error).__name__}
	status = sent["status"]
	error = dispatch_status.short_error(without_secrets(sent.get("error"), dispatch.target)) or None
	follow_attempt(dispatch, status)
	attempt.update(
		{
			"status": status,
			"error": error,
			"response": without_secrets(sent.get("response"), dispatch.target) or None,
			"reference_type": sent.get("reference_type"),
			"reference_name": sent.get("reference_name"),
		}
	)
	dispatch.update(
		{
			"status": status,
			"error": error,
			"sent_on": now_datetime() if status == dispatch_status.SENT else None,
		}
	)
	write(dispatch)


def without_file_left(dispatch) -> bool:
	"""Lets a dispatch that waits for a file take one, in a savepoint of its own, so that the dispatches made for
	further files stay when this one fails; whether none is left for it. What goes wrong here the hand-over meets
	again and records."""
	savepoint = f"versandbote_{frappe.generate_hash(length=8)}"
	frappe.db.savepoint(savepoint)
	try:
		document, rule = document_and_rule(dispatch)
		open_for_one = (
			rule is not None and rule.split_attachments and not (dispatch.file or dispatch.from_record)
		)
		if open_for_one and not end_reason(document, rule):
			take_files(dispatch, rule, document)
	except Ended as ended:
		end(dispatch, ended.code, ended.detail)
		return True
	except Exception:
		frappe.db.rollback(save_point=savepoint)
	return False


def handed_over(dispatch) -> None:
	if without_file_left(dispatch):
		return
	savepoint = f"versandbote_{frappe.generate_hash(length=8)}"
	frappe.db.savepoint(savepoint)
	try:
		document, rule = document_and_rule(dispatch)
		if dispatch.from_record:
			rule = None
		reason = end_reason(document, rule)
		if reason:
			raise Ended(reason)
		channel = registry.channel(dispatch.channel)
		if rule is not None:
			values, files = compose_from_rule(dispatch, rule, document, channel)
		else:
			values, files = compose_from_record(dispatch)
		message = message_for(dispatch, channel, values, files)
		refuse_sent_before(dispatch, rule, message["attachments"])
		sent_before = already_sent(dispatch)
		keep_message(dispatch, message, sent_before)
		remaining = without(message, sent_before)
		left = not contract.uses_recipients(channel) or any(remaining[field] for _kind, field in KINDS)
		once = contract.hands_over_once(channel)
		trial = rule is not None and bool(rule.test_mode)
		sent = contract.check_sent(channel.send(remaining)) if left and not once and not trial else None
	except NotReady:
		frappe.db.rollback(save_point=savepoint)
		wait(dispatch, rule)
		return
	except Ended as ended:
		frappe.db.rollback(save_point=savepoint)
		end(dispatch, ended.code, ended.detail)
		return
	except Exception as error:
		frappe.db.rollback(save_point=savepoint)
		fail(dispatch, error)
		return
	if trial:
		tried(dispatch)
		return
	if once and left:
		handed_over_once(dispatch, channel, remaining)
		return
	moment = now_datetime()
	status = sent["status"] if sent else dispatch_status.SENT
	dropped = {address for address, state in (sent or {}).get("recipients", {}).items() if state == "Failed"}
	dispatch.error = None
	for row in dispatch.recipients:
		if (row.address or "").lower() in dropped:
			row.status = dispatch_status.FAILED
		elif status != dispatch_status.QUEUED:
			row.status = status
	if sent and sent.get("error"):
		dispatch.error = dispatch_status.short_error(without_secrets(sent["error"], dispatch.target))
	status = settle_recipients(dispatch, status)
	dispatch.update(
		{
			"status": status,
			"sender_account": (sent and sent["sender_account"]) or dispatch.sender_account,
			"communication": (sent and sent["communication"]) or dispatch.communication,
			"queued_on": moment,
			"sent_on": moment if status == dispatch_status.SENT else None,
		}
	)
	record_attempt(
		dispatch,
		status,
		reference_type=sent and sent["reference_type"],
		reference_name=sent and sent["reference_name"],
		error=dispatch.error,
		response=without_secrets((sent or {}).get("response"), dispatch.target) or None,
	)
	write(dispatch)
