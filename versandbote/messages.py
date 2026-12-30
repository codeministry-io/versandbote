"""Every message of the server, in English; translations/de.csv has the German. A message names no address, secret
or text of a document beyond what the person already sees on the form."""

RULE_PROBLEMS = {
	"submit_not_submittable": "The event Submit needs a document type that can be submitted.",
	"condition_invalid": "The condition is no Python expression.",
	"channel_unknown": "No installed app offers this channel.",
	"recipient_field_invalid": "Choose a text field of the document type that holds the recipient.",
	"recipients_missing": "Enter at least one fixed recipient.",
	"recipients_invalid": "A fixed recipient is no e-mail address.",
	"cc_invalid": "A CC address is no e-mail address.",
	"bcc_invalid": "A BCC address is no e-mail address.",
	"sender_account_missing": "Choose the e-mail account that sends.",
	"email_template_missing": "Choose the e-mail template of subject and text.",
	"template_not_html": (
		"The e-mail template must use HTML, because the rich-text editor can change placeholders and control blocks: "
		"tick Use HTML in the template and put the text into its field Response (HTML)."
	),
	"template_other_doctype": "The e-mail template is meant for another document type.",
	"subject_invalid": "The subject of the e-mail template is no valid template.",
	"message_invalid": "The text of the e-mail template is no valid template.",
	"attachment_field_invalid": "Choose an attach field of the document type that holds the stored file.",
	"print_format_missing": "Choose the print format of the attachment.",
}
RULES_OVERLAP = "Other enabled rules of this document type and event can send the same document: {0}"

SEND_PROBLEMS = {
	"rule_or_channel": "Name either a rule or a channel.",
	"rule_with_arguments": "A sending by a rule takes nothing but the rule.",
	"rule_disabled": "The rule is disabled.",
	"rule_other_doctype": "The rule is for another document type.",
	"rule_does_not_apply": "The rule does not hold for this document.",
	"document_cancelled": "The document is cancelled.",
	"document_draft": "The document is not submitted.",
	"no_recipient": "The document has no recipient for this sending.",
	"recipient_invalid": "A recipient is no e-mail address.",
	"attachment_not_of_document": "An attachment is not attached to the document.",
	"target_missing": "This channel sends to a dispatch target; name one.",
	"sender_account_disabled": "The e-mail account does not send e-mails.",
	"nothing_queued": "The e-mail queue took no message, for example because every recipient unsubscribed.",
	"stored_file_missing": "The stored file is not attached yet.",
	"reason_missing": "Say why the document is sent again.",
	"accept_reason_missing": "Say why the new stored file is accepted.",
	"accept_only_failed": "Only a failed dispatch of a stored file can accept a new stored file.",
	"template_not_html": (
		"The e-mail template no longer uses HTML, because the rich-text editor can change placeholders and control "
		"blocks: tick Use HTML in the template and put the text into its field Response (HTML)."
	),
	"template_other_doctype": "The e-mail template is meant for another document type.",
	"not_sent_again": "Only a dispatch that reached its end can be sent again on request.",
	"sending_concurrent": "Another request sent this document by the rule at the same moment; try again.",
	"stored_file_never_arrived": "The stored file is missing: it was not attached within the hours the rule waits.",
	"stored_file_changed": (
		"The stored file of the document is not the one an earlier dispatch handed over: the field points at another "
		"file since."
	),
	"stored_pdf_too_large": "The stored PDF is too large to look for its e-invoice.",
	"einvoice_missing": "The stored PDF contains no embedded e-invoice.",
	"handover_interrupted": "The hand-over was started {0} times without finishing, for example because the stored PDF stopped the reader.",
	"unsubscribed": "A recipient was left out because the address unsubscribed from e-mails of the document or of the site.",
}

TEXT_PROBLEMS = {
	"text_undefined": "The template names a value the document does not have: {0}",
	"text_syntax": "The template is no valid template: {0}",
	"text_unsafe": "The template uses something the sandbox of templates refuses: {0}",
	"text_empty": "The value {0} the template puts out is empty; give it a default with the filter default, or ask for it with if.",
}

CHANNEL_PROBLEMS = {
	"channel_name": "A channel has no valid name.",
	"channel_label": "A channel has no label.",
	"channel_uses_target": "A channel does not say whether it uses a dispatch target.",
	"channel_callable": "A channel lacks a function of the contract.",
	"channel_twice": "Two apps offer a channel of the same name.",
	"sent_shape": "The channel answered the sending in a form Versandbote does not know.",
	"status_shape": "The channel answered the status in a form Versandbote does not know.",
	"contact_shape": "The channel answered the contact in a form Versandbote does not know.",
}

PRESET_NOTES = {
	"no_pdf_app": (
		"No installed app stores the PDF of an invoice at submit: the rule waits until a file is attached to the "
		"field Invoice PDF of the invoice."
	),
	"pdf_row_missing": (
		"PDF on Submit stores no PDF of a Sales Invoice in the field Invoice PDF yet: add a row for Sales Invoice "
		"with that field in its settings."
	),
	"no_direct_debit": (
		"No mode of payment declares SEPA direct debit on this site: the e-mail takes the neutral wording of "
		"payment until Forderungsbote adds that declaration."
	),
}
PRESET_UNKNOWN = "Choose a preset and a language Versandbote offers."
PRESET_LOADED = "The preset is loaded."

# The labels of the channels this app brings.
EMAIL_LABEL = "E-Mail"

DISPATCH_WRITTEN_BY_APP = "Only Versandbote writes a dispatch."
DISPATCH_NOT_DELETED = "A dispatch is a record and is never deleted."
RETRY_ONLY_FAILED = "Only a failed dispatch is sent again."
MANAGERS_ONLY = "Only a Versandbote Manager or a System Manager sends a dispatch again."
UNINSTALL_REFUSED = (
	"Versandbote keeps {0} dispatches, which may be records a company has to keep. Export them first; to remove "
	"the app with them, set versandbote_remove_dispatches to 1 in the configuration of the site."
)

TEXTS = (
	*RULE_PROBLEMS.values(),
	RULES_OVERLAP,
	*SEND_PROBLEMS.values(),
	*TEXT_PROBLEMS.values(),
	*CHANNEL_PROBLEMS.values(),
	DISPATCH_WRITTEN_BY_APP,
	DISPATCH_NOT_DELETED,
	RETRY_ONLY_FAILED,
	MANAGERS_ONLY,
	UNINSTALL_REFUSED,
	EMAIL_LABEL,
	*PRESET_NOTES.values(),
	PRESET_UNKNOWN,
	PRESET_LOADED,
)
