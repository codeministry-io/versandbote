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
	"template_language_twice": "Name each language once in the e-mail templates by language.",
	"linked_table_invalid": "A linked attachment names no table field of the document type.",
	"linked_field_invalid": "A linked attachment names no link field of the document type or of its table.",
	"linked_source_invalid": "Choose the stored file or the print of a linked attachment.",
	"linked_file_field_invalid": "A linked attachment names no attach field of the linked document type.",
	"target_missing": "This channel sends to a dispatch target; choose one.",
	"target_other_channel": "The dispatch target belongs to another channel.",
	"target_not_used": "This channel sends to no dispatch target; leave the target empty.",
	"http_body_invalid": "Choose what the request carries.",
	"http_path_invalid": "The path of the request is no valid template.",
	"http_file_field_invalid": "Name the form field that carries the file, without spaces or quotes.",
	"http_field_invalid": "A form field needs a name without spaces or quotes and a value that is a valid template.",
	"http_fields_not_used": "A request whose body is the file itself carries no form fields.",
	"http_file_missing": "Choose the file the request carries, or a request without a file.",
	"http_one_file": "A request carries exactly one file.",
	"http_no_file": "A request without a file takes no attachment; choose None and no linked documents.",
	"http_fields_missing": "A request without a file needs at least one field.",
	"http_field_twice": "Name each field of a request without a file once.",
	"accepted_type_unknown": "Name only types Versandbote recognises: PDF, TIFF, JPEG, PNG, XML, ZIP.",
	"largest_file_invalid": "The largest file size must not be negative.",
	"split_needs_all_files": "One dispatch per attachment is for a rule that sends all stored attachments and none of linked documents.",
	"split_only_by_itself": "One dispatch per attachment is for a rule that sends by itself, not on request.",
	"insert_submittable": "The event Insert is for a document type that cannot be submitted; choose Submit for this one.",
	"insert_of_a_sending": "A sending itself makes documents of this type, so a rule on their insert would never end.",
	"date_field_invalid": "Choose a date field of the document type, or its creation.",
	"copies_not_used": "This channel sends to its dispatch target only; leave CC and BCC empty.",
}

TARGET_PROBLEMS = {
	"base_url_invalid": "The base URL is no valid address.",
	"base_url_scheme": "The base URL must begin with https:// or http://.",
	"base_url_host": "The base URL names no host.",
	"base_url_user_info": "The base URL must not contain a user or password; put the secret into its own field.",
	"base_url_query": "The base URL must not contain a query.",
	"base_url_fragment": "The base URL must not contain a fragment.",
	"header_name_missing": "A secret in a header needs the name of the header.",
	"header_name_invalid": "The header name is no valid name of an HTTP header.",
	"username_missing": "Basic authentication needs a username.",
	"token_url_invalid": "OAuth2 client credentials need the address that issues the token, with https:// or http://.",
	"client_id_missing": "OAuth2 client credentials need a client ID.",
	"base_url_missing": "This channel needs the base URL of the service.",
	"http_not_allowed": "The address must begin with https://; an internal host may use http:// when the target allows it.",
	"http_not_internal": "Only an internal host may be reached with http://.",
	"base_url_not_used": "A target of a secret address has no base URL; leave it empty.",
	"secret_address_missing": "Enter the secret address of the target.",
	"secret_address_invalid": "The secret address must be exactly one e-mail address.",
	"secret_address_not_used": "This channel sends to no secret address; leave it empty.",
	"secret_to_enter_again": "The address now leads to another scheme, host or port; enter the secret again, so that the stored one is not sent there.",
	"secret_missing": "This kind of authentication needs a secret.",
	"secret_not_used": "A target without authentication keeps no secret; empty the secret or choose a kind of authentication.",
}
TARGET_DISABLED = "The dispatch target is disabled."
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
	"recipients_not_used": "This channel sends to its dispatch target only and takes no recipients.",
	"channel_needs_rule": "This channel sends only by a rule, which says what the request carries.",
	"attachment_not_of_document": "An attachment is not attached to the document.",
	"target_missing": "This channel sends to a dispatch target; name one.",
	"target_other_channel": "The dispatch target belongs to another channel.",
	"target_not_used": "This channel sends to no dispatch target.",
	"sender_account_disabled": "The e-mail account does not send e-mails.",
	"nothing_queued": "The e-mail queue took no message, for example because every recipient unsubscribed.",
	"stored_file_missing": "The stored file is not attached yet.",
	"rule_unknown": "There is no such dispatch rule.",
	"document_unknown": "There is no such document type or document.",
	"not_permitted": "You may not send this document by e-mail.",
	"condition_error": "The condition of the rule cannot be evaluated for this document.",
	"channel_unknown": "No installed app offers the channel of the rule.",
	"rule_sends_by_itself": "The rule sends by itself; a sending another app decides needs a rule on request.",
	"linked_document_cancelled": "A linked document whose file the rule attaches is cancelled.",
	"linked_document_not_readable": "You may not read a linked document whose file the rule attaches.",
	"file_type_not_accepted": "The content of the file {0} is of no type the rule accepts ({1}), so nothing was sent.",
	"file_too_large": "The file {0} is larger than the rule accepts ({1} MB), so nothing was sent.",
	"photo_unreadable": "The photo {0} cannot be opened to make a PDF of it.",
	"file_already_sent": "The file already went to this target, or may have, so it is not sent a second time.",
	"some_files_already_sent": "One of the files already went to this target, or may have, so the dispatch was not sent; send each attachment in a dispatch of its own.",
	"every_file_dispatched": "Every file of the document already has a dispatch of its own by this rule.",
	"file_no_longer_attached": "The file of this dispatch is no longer attached to the document.",
	"document_before_start": "The document is from before the day the rule starts.",
	"mark_reason_missing": "Say why the document counts as sent.",
	"nothing_to_mark": "The document has no file that could count as sent.",
	"attachments_too_large": "The attachments together are larger than one e-mail may carry (20 MB).",
	"another_rule_sends_by_itself": "Another rule sends these documents by itself; they would go out twice.",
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

# How a request over HTTP ended, or why it was not made; {0} is the status of the service.
HTTP_PROBLEMS = {
	"http_not_reached": "The service could not be reached; nothing was handed over.",
	"http_not_secured": "No secure connection to the service could be made, for example because its certificate is not trusted; nothing was handed over.",
	"http_request_invalid": "The address or a header of the request is not valid; nothing was handed over.",
	"http_no_answer": "The service took the request and gave no answer, so whether the document arrived is unknown.",
	"http_moved": "The service answered with a redirect ({0}), which is not followed; correct the base URL or the path.",
	"http_refused": "The service refused the request with the status {0}.",
	"http_unclear": "The service answered with the status {0}, which does not say whether it kept the document.",
	"http_no_token": "The token address issued no access token; nothing was handed over.",
	"http_path_invalid": "The path of the request leads out of the base URL or carries a query; nothing was handed over.",
	"http_one_file": "The request needs exactly one file; nothing was handed over.",
	"http_file_changed": "The file changed while it was being sent; nothing was handed over.",
	"http_muted": "This site hands nothing over at the moment: its e-mails are muted, or its e-mail queue is suspended.",
}

# How a mail to a secret address ended, or why it was not sent; {0} is the reply code of the mail server.
MAIL_PROBLEMS = {
	"mail_not_encrypted": "The e-mail account sends without encryption, which would expose the secret address; choose SSL or TLS for its outgoing mail.",
	"mail_no_connection": "No secure connection to the mail server could be made; nothing was sent.",
	"mail_login_refused": "The mail server refused the login of the e-mail account; nothing was sent.",
	"mail_refused": "The mail server refused the mail with the code {0}; nothing was sent.",
	"mail_broke_off": "The connection to the mail server ended before the mail was handed over; nothing was sent.",
	"mail_no_answer": "The connection to the mail server ended while the mail was handed over, so whether it went out is unknown.",
	"mail_file_changed": "The file changed while it was being sent; nothing was sent.",
	"mail_muted": "This site sends no e-mails at the moment: they are muted, or its e-mail queue is suspended.",
	"mail_account_unsuitable": "An account of Frappe Mail cannot send to a secret address; choose an account with a mail server.",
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
	"channel_flag": "A channel does not say with yes or no what it says of itself.",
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
HTTP_LABEL = "HTTP Request"
HIDDEN_EMAIL_LABEL = "E-Mail to a Secret Address"
# The choice of the day a document was made, beside its date fields.
CREATION_LABEL = "Creation"

DISPATCH_WRITTEN_BY_APP = "Only Versandbote writes a dispatch."
DISPATCH_NOT_DELETED = "A dispatch is a record and is never deleted."
DIALOG_DRAFT = (
	"A draft is not sent: the PDF of record, with its embedded e-invoice, is made on submit. Submit the document "
	"first."
)
DIALOG_STORED_FILE_MISSING = (
	"The stored file in the field {0} is missing, so this document is not sent: wait until the PDF of record is "
	"attached, or ask who keeps the site."
)
QUEUE_STOPPED = "The e-mail queue entry was stopped before it was sent to: {0}."
SUBMIT_NEXT_TO_ON_REQUEST = (
	"Another rule sends these documents on request; this rule sends each of them by itself on submit as well, also "
	"where another app decides that they go out only after a confirmation."
)
HAND_OVER_OPEN = (
	"The hand-over was begun and its outcome was not recorded, so whether the document arrived is unknown. It is not "
	"handed over again by itself."
)
TEST_MODE_NOTE = "The rule is in test mode: this is what would have been sent, and nothing went out."
SENT_ELSEWHERE_NOTE = "Marked as sent elsewhere, so the rule does not send it: {0}"
RETRY_ONLY_FAILED = "Only a failed dispatch is sent again."
MANAGERS_ONLY = "Only a Versandbote Manager or a System Manager sends a dispatch again."
UNINSTALL_REFUSED = (
	"Versandbote keeps {0} dispatches, which may be records a company has to keep. Export them first; to remove "
	"the app with them, set versandbote_remove_dispatches to 1 in the configuration of the site."
)

TEXTS = (
	*RULE_PROBLEMS.values(),
	*TARGET_PROBLEMS.values(),
	TARGET_DISABLED,
	RULES_OVERLAP,
	*SEND_PROBLEMS.values(),
	*HTTP_PROBLEMS.values(),
	*MAIL_PROBLEMS.values(),
	*TEXT_PROBLEMS.values(),
	*CHANNEL_PROBLEMS.values(),
	DISPATCH_WRITTEN_BY_APP,
	DISPATCH_NOT_DELETED,
	HAND_OVER_OPEN,
	TEST_MODE_NOTE,
	SENT_ELSEWHERE_NOTE,
	RETRY_ONLY_FAILED,
	QUEUE_STOPPED,
	DIALOG_DRAFT,
	DIALOG_STORED_FILE_MISSING,
	SUBMIT_NEXT_TO_ON_REQUEST,
	MANAGERS_ONLY,
	UNINSTALL_REFUSED,
	EMAIL_LABEL,
	HTTP_LABEL,
	HIDDEN_EMAIL_LABEL,
	CREATION_LABEL,
	*PRESET_NOTES.values(),
	PRESET_UNKNOWN,
	PRESET_LOADED,
)
