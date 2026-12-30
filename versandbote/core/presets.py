"""The presets a manager loads into a site, without Frappe: their rules, and their e-mail templates with subject and
text in English and German.
The texts are a starting point for the company to change; they name nothing of a real company.

The preset "invoice by e-mail on submit" sends a submitted Sales Invoice to its contact with exactly the PDF that was
stored on it at submit, the hybrid PDF with the embedded e-invoice, in the field invoice_pdf, and fails the sending
when that PDF carries no embedded e-invoice. Its text takes one of four wordings of payment (core/wording.py) and names
the amount still outstanding.

The preset "dunning by e-mail on request" sends a submitted Dunning to its contact with its print in the default print
format of Dunning, or in the one the caller passes, when a person or the receivables app asks for it, never by itself
on submit. Its text names the invoices, the amount and, where the receivables app stored one, the payment deadline."""

from versandbote.core import rules

INVOICE_EMAIL = "invoice_email"
DUNNING_EMAIL = "dunning_email"
PRESETS = (INVOICE_EMAIL, DUNNING_EMAIL)
TITLES = {INVOICE_EMAIL: "Invoice by E-Mail on Submit", DUNNING_EMAIL: "Dunning by E-Mail on Request"}
LANGUAGES = ("de", "en")
STORED_FIELD = "invoice_pdf"
STORED_FIELD_LABEL = "Invoice PDF"
# The attach field the stored PDF of an invoice lies in. It belongs to the invoices, not to Versandbote: it has no
# module, so that removing the app leaves the links to the stored PDFs in place. It cannot be changed after submit:
# the app that stores the PDF writes it directly, and nobody can point a submitted invoice at another file.
STORED_FIELD_DEFINITION = {
	"fieldname": STORED_FIELD,
	"label": STORED_FIELD_LABEL,
	"fieldtype": "Attach",
	"read_only": 1,
	"no_copy": 1,
	"print_hide": 1,
	"insert_after": "amended_from",
}

# The texts use only names both renderings know, the document's values by name, and guard what only Versandbote offers
# (formatted values and the wording of payment) with "is defined", so that Frappe's e-mail dialog, which renders the
# template with the form's values alone, shows the text without those parts instead of failing.
_AMOUNT = "{{ formatted.outstanding_amount }}"
_DUE = "{{ formatted.due_date }}"

TEXTS = {
	"en": {
		"title": "Invoice by E-Mail",
		"subject": "Invoice {{ name }}",
		"message": (
			"<p>Dear Sir or Madam,</p>\n"
			"<p>please find attached our invoice {{ name }}"
			"{% if formatted is defined %} of {{ formatted.posting_date }}{% endif %}.</p>\n"
			"{% if payment_wording is defined %}"
			'{% if payment_wording == "settled" %}'
			"<p>Nothing is outstanding on this invoice.</p>\n"
			'{% elif payment_wording == "direct_debit" %}'
			f"<p>We will collect the amount of {_AMOUNT} by SEPA direct debit from your account under the mandate "
			"you granted us.</p>\n"
			'{% elif payment_wording == "transfer" %}'
			f"<p>Please transfer the amount of {_AMOUNT} by {_DUE}, quoting the invoice number.</p>\n"
			"{% else %}"
			f"<p>The amount of {_AMOUNT} is due on {_DUE}.</p>\n"
			"{% endif %}"
			"{% endif %}"
			"<p>Kind regards</p>"
		),
	},
	"de": {
		"title": "Rechnung per E-Mail",
		"subject": "Rechnung {{ name }}",
		"message": (
			"<p>Sehr geehrte Damen und Herren,</p>\n"
			"<p>anbei erhalten Sie unsere Rechnung {{ name }}"
			"{% if formatted is defined %} vom {{ formatted.posting_date }}{% endif %}.</p>\n"
			"{% if payment_wording is defined %}"
			'{% if payment_wording == "settled" %}'
			"<p>Auf diese Rechnung ist nichts mehr offen.</p>\n"
			'{% elif payment_wording == "direct_debit" %}'
			f"<p>Den Betrag von {_AMOUNT} ziehen wir per SEPA-Lastschrift aufgrund des uns erteilten Mandats von "
			"Ihrem Konto ein.</p>\n"
			'{% elif payment_wording == "transfer" %}'
			f"<p>Bitte überweisen Sie den Betrag von {_AMOUNT} bis zum {_DUE} unter Angabe der Rechnungsnummer.</p>\n"
			"{% else %}"
			f"<p>Der Betrag von {_AMOUNT} ist am {_DUE} fällig.</p>\n"
			"{% endif %}"
			"{% endif %}"
			"<p>Mit freundlichen Grüßen</p>"
		),
	},
}


def template_name(language: str) -> str:
	"""The name of the e-mail template of the preset in a language, which says where it comes from."""
	return f"Versandbote: {TEXTS[language]['title']}"


def invoice_email_template(language: str) -> dict:
	"""The values of the e-mail template of the preset in a language, in HTML mode."""
	texts = TEXTS[language]
	return {
		"doctype": "Email Template",
		"name": template_name(language),
		"reference_doctype": "Sales Invoice",
		"subject": texts["subject"],
		"use_html": 1,
		"response_html": texts["message"],
	}


def invoice_email_rule(language: str, company: str, sender_account: str, bcc: str) -> dict:
	"""The values of the rule of the preset invoice by e-mail on submit in a language."""
	texts = TEXTS[language]
	return {
		"doctype": "Dispatch Rule",
		"title": f"{texts['title']} ({company})",
		"preset": INVOICE_EMAIL,
		"document_type": "Sales Invoice",
		"event": rules.SUBMIT,
		"company": company,
		"include_returns": 0,
		"channel": rules.EMAIL,
		"recipient_source": rules.FROM_CONTACT,
		"bcc": bcc or "",
		"sender_account": sender_account,
		"email_template": template_name(language),
		"templates": [{"language": other, "email_template": template_name(other)} for other in LANGUAGES],
		"attachment_source": rules.STORED_FILE,
		"attachment_field": STORED_FIELD,
		"require_einvoice": 1,
		"wait_hours": 4,
		"use_in_email_dialog": 1,
	}


# The invoices of a Dunning, its amount and its deadline; both renderings know the values by name, and what only
# Versandbote offers (formatted values) and only the receivables app stores (payment_deadline) is guarded, so that
# Frappe's e-mail dialog and a site without that app render the text without it.
_INVOICES = '{{ overdue_payments | map(attribute="sales_invoice") | unique | join(", ") }}'
_DUNNING_AMOUNT = "{% if formatted is defined %}{{ formatted.grand_total }}{% else %}{{ grand_total }} {{ currency }}{% endif %}"
_DEADLINE = (
	"{% if formatted is defined %}{{ formatted.payment_deadline }}{% else %}{{ payment_deadline }}{% endif %}"
)
_HAS_DEADLINE = "{% if payment_deadline is defined and payment_deadline %}"

DUNNING_TEXTS = {
	"en": {
		"title": "Dunning by E-Mail",
		"subject": "Outstanding invoices: {{ name }}",
		"message": (
			"<p>Dear Sir or Madam,</p>\n"
			f"<p>please find attached our letter {{{{ name }}}} about the invoices {_INVOICES}, "
			f"which are still unpaid. The amount due is {_DUNNING_AMOUNT}.</p>\n"
			f"{_HAS_DEADLINE}<p>Please pay it by {_DEADLINE}.</p>\n{{% endif %}}"
			"<p>If you have paid in the meantime, please disregard this letter.</p>\n"
			"<p>Kind regards</p>"
		),
	},
	"de": {
		"title": "Mahnung per E-Mail",
		"subject": "Offene Rechnungen: {{ name }}",
		"message": (
			"<p>Sehr geehrte Damen und Herren,</p>\n"
			f"<p>anbei erhalten Sie unser Schreiben {{{{ name }}}} zu den noch offenen Rechnungen {_INVOICES}. "
			f"Der fällige Betrag beträgt {_DUNNING_AMOUNT}.</p>\n"
			f"{_HAS_DEADLINE}<p>Bitte zahlen Sie ihn bis zum {_DEADLINE}.</p>\n{{% endif %}}"
			"<p>Sollten Sie inzwischen gezahlt haben, betrachten Sie dieses Schreiben bitte als gegenstandslos.</p>\n"
			"<p>Mit freundlichen Grüßen</p>"
		),
	},
}


def dunning_template_name(language: str) -> str:
	return f"Versandbote: {DUNNING_TEXTS[language]['title']}"


def dunning_email_template(language: str) -> dict:
	"""The values of the e-mail template of the preset dunning by e-mail in a language, in HTML mode."""
	texts = DUNNING_TEXTS[language]
	return {
		"doctype": "Email Template",
		"name": dunning_template_name(language),
		"reference_doctype": "Dunning",
		"subject": texts["subject"],
		"use_html": 1,
		"response_html": texts["message"],
	}


def invoice_copy(stored_field: bool) -> dict:
	"""The attachment of the invoices of a Dunning, switched off: their stored PDF with its e-invoice where the
	invoices have the field of the invoice preset, else a fresh print in the default print format of Sales Invoice,
	which is not the PDF sent before and carries no e-invoice."""
	row = {"enabled": 0, "table_field": "overdue_payments", "link_field": "sales_invoice"}
	if stored_field:
		return row | {"source": rules.STORED_FILE, "file_field": STORED_FIELD, "require_einvoice": 1}
	return row | {"source": rules.PRINT_FORMAT}


def dunning_email_rule(
	language: str, company: str, sender_account: str, bcc: str, stored_field: bool = False
) -> dict:
	"""The values of the rule of the preset dunning by e-mail on request: sent only when asked, with the print of the
	Dunning in the default print format of Dunning unless the caller passes another, the templates of both languages,
	and the attachment of the invoices switched off."""
	texts = DUNNING_TEXTS[language]
	return {
		"doctype": "Dispatch Rule",
		"title": f"{texts['title']} ({company})",
		"preset": DUNNING_EMAIL,
		"document_type": "Dunning",
		"event": rules.MANUAL,
		"company": company,
		"include_returns": 0,
		"channel": rules.EMAIL,
		"recipient_source": rules.FROM_CONTACT,
		"bcc": bcc or "",
		"sender_account": sender_account,
		"email_template": dunning_template_name(language),
		"templates": [
			{"language": other, "email_template": dunning_template_name(other)} for other in LANGUAGES
		],
		"attachment_source": rules.PRINT_FORMAT,
		"linked_attachments": [invoice_copy(stored_field)],
	}
