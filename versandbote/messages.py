"""Every message of the server, in English; translations/de.csv has the German. A message names no address, secret
or text of a document beyond what the person already sees on the form."""

RULE_PROBLEMS = {
	"submit_not_submittable": "The event Submit needs a document type that can be submitted.",
	"condition_invalid": "The condition is no Python expression.",
	"channel_unknown": "No installed app offers this channel.",
	"recipient_field_invalid": "Choose a text field of the document type that holds the recipient.",
	"recipients_missing": "Enter at least one fixed recipient.",
	"recipients_invalid": "A fixed recipient is no e-mail address.",
	"bcc_invalid": "A BCC address is no e-mail address.",
	"sender_account_missing": "Choose the e-mail account that sends.",
	"email_template_missing": "Choose the e-mail template of subject and text.",
	"attachment_field_invalid": "Choose an attach field of the document type that holds the stored file.",
	"print_format_missing": "Choose the print format of the attachment.",
}

SEND_PROBLEMS = {
	"rule_or_channel": "Name either a rule or a channel.",
	"rule_with_arguments": "A sending by a rule takes nothing but the rule.",
	"rule_disabled": "The rule is disabled.",
	"rule_other_doctype": "The rule is for another document type.",
	"rule_does_not_apply": "The condition of the rule does not hold for this document.",
	"no_recipient": "The document has no recipient for this sending.",
	"recipient_invalid": "A recipient is no e-mail address.",
	"attachment_not_of_document": "An attachment is not attached to the document.",
	"target_missing": "This channel sends to a dispatch target; name one.",
	"sender_account_disabled": "The e-mail account does not send e-mails.",
	"nothing_queued": "The e-mail queue took no message, for example because every recipient unsubscribed.",
	"stored_file_missing": "The stored file is not attached yet.",
	"condition_failed": "The condition of the rule cannot be evaluated: {0}",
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

# The labels of the channels this app brings.
EMAIL_LABEL = "E-Mail"

DISPATCH_WRITTEN_BY_APP = "Only Versandbote writes a dispatch."
DISPATCH_NOT_DELETED = "A dispatch is a record and is never deleted."
RETRY_ONLY_FAILED = "Only a failed dispatch is sent again."

TEXTS = (
	*RULE_PROBLEMS.values(),
	*SEND_PROBLEMS.values(),
	*CHANNEL_PROBLEMS.values(),
	DISPATCH_WRITTEN_BY_APP,
	DISPATCH_NOT_DELETED,
	RETRY_ONLY_FAILED,
	EMAIL_LABEL,
)
