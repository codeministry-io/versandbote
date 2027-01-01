# Sending

[Deutsch](../de/sending.md)

This page describes how Versandbote sends a document: the rules, the dispatches they leave, the e-mail channel, and what happens when something goes wrong.

## Roles

- **Versandbote Manager** and **System Manager** keep the rules and the dispatch targets. Only a System Manager writes the condition of a rule. The texts are ERPNext's own e-mail templates, which Frappe lets a System Manager write; an administrator who wants the Versandbote Manager to edit them grants the role read, write and create on Email Template in the Role Permission Manager. Versandbote does not change the permissions of Email Template itself.
- A **dispatch** is open to whoever may read the document it records, and to nobody else. Opening one checks the document itself with all of Frappe's rules. The list, the link search, the API of lists and the tables of recipients and attachments show only the dispatches of document types a person reads without restriction; a type the person may only select in link fields, reads only under a user permission (such as one company), only as the owner of a document, or under a condition of another app or of a server script of the type Permission Query is left out of the list, and its dispatches stay reachable through their documents: the form of a document links each dispatch its rules made.
- **Sending again**, of a failed dispatch or on request, is for a Versandbote Manager or a System Manager who may e-mail the document. Another app calls the functions of the [Interfaces](interfaces.md), which check the right to e-mail the document.
- Nobody writes or deletes a dispatch; only Versandbote writes it.

## A rule

A **Dispatch Rule** (German: Versandregel) says which documents of a type are sent when, through which channel, to whom and with what. Its fields:

| Field | Meaning |
|---|---|
| Title | the name lists and forms show |
| Document Type | the DocType the rule sends, such as Sales Invoice |
| Event | **Submit**: sent once the document is submitted; **Insert**: sent once the document is made, for a type that cannot be submitted, such as a bank statement; **Manual**: sent only when a person or another app asks for it |
| Disabled | a disabled rule sends nothing |
| Test Mode | every dispatch is recorded and nothing goes out ([How a rule begins](#how-a-rule-begins)) |
| Company | only documents of this company; empty: every company |
| Also Send Returns | without it, a return, such as a credit note made from an invoice, is not sent |
| Starts On, Date of the Document | documents from before this day are not sent ([How a rule begins](#how-a-rule-begins)) |
| Condition | for experts, written only by a System Manager: a Python expression on a read-only copy of the values of the document, such as `doc.grand_total > 0`; empty: every document |
| Channel | how the document is sent: [E-Mail](#when-a-document-is-submitted), [HTTP Request](#the-http-channel), [E-Mail to a Secret Address](#e-mail-to-a-secret-address), or a channel of another app; forms and lists show the channel's translated label |
| Dispatch Target | the endpoint of a channel that sends to one ([Dispatch targets](#dispatch-targets)) |
| Recipients From | **Contact of the Document** (for e-mail: its contact e-mail, else the e-mail of its contact person; for a Dunning the other way round, see [the preset](#the-preset-dunning-by-e-mail-on-request)), **Document Field** (a text field of the document, chosen from a list) or **Fixed Addresses** |
| CC, BCC | addresses that get a copy or a blind copy |
| Sender Account | the outgoing e-mail account that sends |
| Sender Name | the name the recipient sees as the sender; empty: the name of the e-mail account |
| E-Mail Template | subject and text of the e-mail, from an e-mail template in HTML mode ([The texts](#the-texts)) |
| E-Mail Templates by Language | a template per language: the field Language of the document chooses the row, a regional variant such as `de-DE` falling back to its base language `de`, the template above applies to every other document; each template is checked like the one above, and the dispatch keeps the name of the one it used |
| The Stored PDF Must Contain an E-Invoice | the sending fails when the stored PDF carries no embedded e-invoice ([The stored file](#the-stored-file)) |
| Wait for the Stored File (Hours) | how long a sending waits for its stored file before it fails; default 4 |
| Send the Stored File from the E-Mail Dialog | the e-mail dialog of a submitted document this rule holds for sends the stored file instead of a new print ([The e-mail dialog](#the-e-mail-dialog)) |
| Attachment | **Stored File from Field**: the file stored in an attach field of the document, chosen from a list, never a new print; **All Stored Attachments**: every file attached to the document; **Print Format**: a PDF of the document in a print format, without one the default print format of the document type; **None** |
| One Dispatch per Attachment | each attached file goes out in a dispatch of its own ([One dispatch per attachment](#one-dispatch-per-attachment)) |
| Accepted File Types, Largest File (MB), Send Photos as PDF | which files the recipient takes ([Which files are accepted](#which-files-are-accepted)) |
| Attachments of Linked Documents | files of documents the document links, attached to the same e-mail ([Linked documents](#linked-documents)) |

Several rules may send the same document type on the same event; saving a rule warns when another enabled rule of the same type and event can send the same document. Saving refuses a rule that could not send: the event Submit on a DocType that cannot be submitted, a condition that is no Python expression, a channel no app offers, a recipient field that holds no text, an address that is no e-mail address, an e-mail rule without account or e-mail template, a template not in HTML mode or meant for another document type, a subject or text that is no valid template, or an attachment field that is no attach field.

A document type whose sending another app decides, such as Dunning when the receivables app Forderungsbote decides per level whether a letter goes out automatically or only after a confirmation, needs rules with the event Manual. A rule with the event Submit sends every document of the type when it is submitted, whatever the other app decides; such apps are therefore offered only rules on request, `check_rule` refuses a rule that sends by itself and a rule on request next to one that sends the same documents on submit, and saving a rule on submit next to a rule on request warns ([Interfaces](interfaces.md#check-a-rule-before-sending)).

## Linked documents

A rule can attach files of the documents its document links, such as the invoices of a Dunning, to the same e-mail. Each row names where the links are: a table of the document and the link field in its rows (for a Dunning `overdue_payments` and `sales_invoice`), or, with the table left empty, a link field of the document itself; and what is attached of each linked document: its stored file from an attach field, or its print in a print format (empty: the default print format of its type). A row can be switched off. Each linked document is attached once per row, in the order of the table, and every file appears once in the e-mail.

A stored file of a linked document has the safety of the document's own: it must be the file a dispatch of that linked document handed over before, if one did; with **The Stored PDF Must Contain an E-Invoice** it must carry its e-invoice and be no larger than 20 MB; while it is not attached the dispatch waits, and the sweep tries again every five minutes. A linked document that is cancelled, or that the sender may not read, fails the dispatch with that reason, and so do attachments that together are larger than one e-mail may carry (20 MB).

## The texts

Subject and text come from ERPNext's own **Email Template** that the rule names, the same template a person can pick in the e-mail dialog of the desk. The template must be in HTML mode (Use HTML, with the text in its field Response (HTML)), because the rich-text editor of the other mode can change placeholders and control blocks; saving a rule refuses a template in the other mode, and a dispatch whose template was switched back fails with that reason. A template that names a document type must name the rule's. Versandbote renders subject and text with its own strict rendering, not with the template's; both are Jinja:

- `{{ doc.<field> }}` is a value of the document, such as `{{ doc.name }}` or `{{ doc.customer_name }}`; the same value is also there by its name alone, `{{ name }}`, as in Frappe's e-mail dialog. `{{ formatted.<field> }}` is the value as the desk shows it, such as an amount with its currency. `{{ email_signature }}` and `{{ email_footer }}` are empty, because the e-mail queue adds the signature and the footer of the account.
- The text is HTML. Every value put into it is escaped: a customer name with an ampersand or a bracket reaches the recipient as written, never as markup.
- The subject is one line of plain text.
- A value the document does not have, such as a misspelt field, stops the sending: the dispatch fails with the name of the value, and the recipient never gets a mail with an empty gap or with `{{ x }}`.
- An empty value, such as a contact name the document does not have, stops the sending too, with the name of the value, so that a recipient never reads "Dear None". A template that allows an empty value says so: `{{ doc.contact_display | default('Sir or Madam', true) }}` puts out the default instead, and `{% if doc.contact_display %}` asks for it.
- **A personal salutation.** The presets greet "Dear Sir or Madam". To address the contact by name, use the contact's name the document carries, `contact_display` on a Sales Invoice or a Dunning, and keep the general salutation for a document without one: `<p>{% if contact_display %}Dear {{ contact_display }},{% else %}Dear Sir or Madam,{% endif %}</p>`. The guard keeps a document without a contact from failing, and Frappe's e-mail dialog renders it the same way.
- `{{ payment_wording }}` is `settled` for a document with nothing outstanding, `direct_debit` when every row of its payment schedule that carries an amount names a mode of payment collected by SEPA direct debit and the document names a mandate, `neutral` when it names no mandate or the site has no declaration of direct debit, and `transfer` otherwise. With Forderungsbote installed, its own function decides whether a mode is collected by direct debit, so that the e-mail and the e-invoice Forderungsbote writes agree ([Interfaces](interfaces.md#the-direct-debit-declaration-of-a-mode-of-payment)).
- The values are a read-only copy; a template cannot call methods of the document or change it.

The e-mail dialog renders the same template with Frappe's own rendering, which knows only the document's values by name and the signature and footer, and puts out nothing for a name it does not know. What only Versandbote offers, `doc`, `formatted` and `payment_wording`, is therefore guarded in a template meant for both, with `{% if payment_wording is defined %}`; the preset's templates do this, so the dialog shows their text without the wording of payment.
- The Dispatch keeps the rendered subject and text and the name of the template they came from. Removing the app leaves the e-mail templates in place; they are the site's data.

## When a document is submitted

1. The submit records a **Dispatch** with the status Waiting for each enabled rule of the document's type with the event Submit that holds for the document, and schedules its sending for after the commit. A rule whose condition cannot be evaluated is written to the Error Log under the title Versandbote; the submit goes on.
2. After the commit, a background job hands the Dispatch to its channel. Before it does, it checks again: a disabled rule, a rule that no longer holds, a cancelled document or a document that is not submitted end the dispatch as **Not Sent** with the reason, and nothing is sent.
3. The e-mail channel records the e-mail as a Communication on the timeline of the document, as Frappe's Notification does, and puts it into Frappe's e-mail queue with the rule's account and that Communication, so that a reply is filed to the document. Frappe sends it, retries it, and applies the site's own settings of footer, signature, tracking and unsubscribing.
4. The Dispatch records each recipient with its kind (To, CC, BCC), the subject and the text exactly as they were handed to the queue, each attachment with its file, SHA-256 and size, a hash over the whole message, and the attempt with the entry of the queue and the time. It gets the status Queued.

A rule sends a document **once**: the Dispatch carries a key that is unique for the rule and the document, so a second job, a second event, two people clicking at once or a request by another app find the Dispatch that exists and send nothing again. A person or another app that sends by a rule locks the rule first; the submit relies on the unique key alone, so that submits of documents a rule sends do not wait for each other. An amended document is a new document and is sent again by its rule. The recipient is the contact at the time of the sending, not at the time of the submit. In the same way a waiting dispatch is judged on the rule's condition and the document's values at the time of the sending: a condition tightened later, or a condition on a field that changes after the submit, such as the status after a payment, ends it as Not Sent.

## When a document is cancelled

Cancelling a document ends its dispatches that wait or failed as Not Sent with the reason. A dispatch whose e-mail is still in Frappe's e-mail queue, not sent yet, has that queue entry stopped (status Error with the reason), so that it never goes out, and ends as Not Sent too; recipients the queue had already sent it to stay Sent, and the attempt names the addresses it was stopped for; an e-mail the queue sent or is sending at that moment is not called back. Nothing of this can stop the cancel.

## Status

| Status | Meaning |
|---|---|
| Waiting | recorded, not handed to the channel yet, or waiting for its stored file |
| Queued | handed to the channel, which has not reported it sent |
| Sent | the channel reported it sent to every recipient |
| Failed | it could not be handed over, or the channel reported that it did not reach every recipient; the field Error says why |
| Unknown | whether it went out is unknown: the channel's own record of the mail is gone, or a hand-over that happens once was begun and gave no clear answer; it is not offered for sending again |
| Not Sent | the rule or the document no longer allowed the sending; the field Error says why |

Each recipient has its own status, which follows the attempt: a recipient the channel has not reported as sent is Failed when the attempt fails and Not Sent when the dispatch ends, never Queued for a mail that went into no queue. A recipient Frappe's queue leaves out, because the address unsubscribed from e-mails of the document or of the whole site, is Failed with that reason at once, and the dispatch is never Sent while a recipient was left out. The "always BCC" address of an e-mail account receives every mail of the account without being a recipient of the dispatch. A dispatch that fails is shown as such in the list of dispatches and in the note on the form of its document; Versandbote sends no notification of its own. The sweep every five minutes follows the entries of the e-mail queue: Sent makes the Dispatch Sent, and Error, after Frappe's own retries, marks each recipient the mail did not reach as Failed and the Dispatch as Failed, with the last line of the error. An entry of the queue that no longer exists makes the Dispatch Unknown. The sweep handles each dispatch in a transaction of its own, so one dispatch that fails does not stop the others.

## The stored file

When a rule attaches a **Stored File from Field** and the field is still empty after the submit, for example because the PDF is made in the background, the Dispatch stays Waiting. It is sent as soon as a file is attached to that document, and the sweep every five minutes tries every Waiting Dispatch again; while the file is missing it only looks for the file and renders nothing. When the file has not come within the hours of the rule (default 4), the dispatch fails with the reason "The stored file is missing" and can be sent again once the file is there.

Each dispatch records the field, the stored file it took and its SHA-256. Once a dispatch handed a stored file over to its channel (Queued, Sent or Unknown), every later sending from that field of the document, by a rule, sent again or from the e-mail dialog, must send the same file; a field pointed at another file since is refused with that reason. A dispatch that failed before the hand-over, for example because its PDF had no e-invoice, fixes nothing, so a repaired PDF goes out on Send Again. Another rule that sends another field is not affected. When the new file is meant, a Versandbote Manager or System Manager uses **Accept a New Stored File** on the failed dispatch: it asks for a reason, records the reason, the SHA-256 handed over before, the new SHA-256, who accepted it and when on the dispatch, and sends it again. The field of the preset cannot be changed after submit anyway.

With **The Stored PDF Must Contain an E-Invoice**, the stored PDF must carry an embedded XML file under a name a standard of hybrid e-invoices fixes: `factur-x.xml` (Factur-X 1.0, ZUGFeRD 2.1 and later), `zugferd-invoice.xml` (ZUGFeRD 2.0), `ZUGFeRD-invoice.xml` (ZUGFeRD 1.0) or `xrechnung.xml` (the XRechnung profile of ZUGFeRD), compared without regard to case. A PDF without one, or one larger than 20 MB, fails the dispatch with the reason, and nothing is sent. Versandbote reads the PDF with pypdf, which Frappe installs; the app declares no version of it for a site. Its development requirements pin a version for the tests without a bench, which also run on the version current Frappe sites have. A job counts each hand-over it starts before it begins: a hand-over that never finishes, because a PDF stops the reader or the worker, moves the dispatch to the back of the sweep, and the third such start fails it with that reason.

## How a rule begins

**Starts On** keeps back every document from before that day, also one that is submitted or gets a file later. The date compared is the field chosen in Date of the Document; left empty it is the posting date, else the transaction date, else the day the document was made.

In **Test Mode** a dispatch goes through every check and is recorded with its recipients, texts, files and request, then ends as Not Sent with the note that nothing went out; the channel is not called. What would stand in the way of the sending fails the dispatch as usual. A document recorded in test mode is not sent by itself once the test mode is off; Send by Rule sends it.

A document another system sent already is marked with **Mark a Document as Sent Elsewhere** on the rule, or for many documents with `versandbote.api.mark_as_sent` ([Interfaces](interfaces.md#mark-a-document-as-sent-elsewhere)). The rule then never sends it by itself, and a target that sends each file only once knows its files.

A rule on **Insert** waits for its stored file as one on Submit does. It is refused for a type that can be submitted, and for the types a sending itself makes, such as Communication.

## One dispatch per attachment

With All Stored Attachments, one dispatch carries the files attached when it is handed over; a file attached later is not sent, and nothing reports it. With **One Dispatch per Attachment**, for a rule that sends by itself, each file has a dispatch with its own status, and Send Again repeats only the one that failed:

- Files attached before the event get their dispatches with it; a file attached or moved to the document later gets its own at once, as long as the rule holds and the document is not cancelled.
- A document without a file leaves one waiting dispatch, which takes the first file that comes and fails with a visible reason when none came within the hours of the rule.
- The same file attached twice to one document goes out once; the second dispatch ends as Not Sent and names the first.

**Send Each File Only Once** on the Dispatch Target does the same across documents and rules: a file whose content already went to the target, or may have (Queued, Sent, Unknown), or was marked as sent elsewhere, is not sent there again. Files are compared by their SHA-256, so a new scan of the same paper is another file. Send Again on Request sends it all the same, with its reason.

## Which files are accepted

**Accepted File Types** and **Largest File** are judged on the content of a file, not on its name. A file that does not fit fails the dispatch with the reason; nothing is converted silently. **Send Photos as PDF** makes a stored JPEG or PNG into a PDF of one page before that check. The photo stays unchanged at the document, and the dispatch keeps the PDF and the SHA-256 of both. HEIC photos are not read; they fail the dispatch where the accepted types do not name them.

## The HTTP channel

**HTTP Request** hands one stored file to a service at a [Dispatch Target](#dispatch-targets), in one POST request without recipients. The rule sets the body: **Multipart Form** (the file under the name in Form Field of the File, with further fields), **Raw File** (the file alone), or **JSON Without a File** (the fields as a JSON object, a webhook about the document). The path and the values of the fields are templates of the document, such as `documents/{{ doc.name }}`; an empty or missing value stops the sending, and a field whose template chooses to give nothing is left out.

- Each request carries the header `Idempotency-Key`, the same for every attempt of a dispatch, so that a service that knows the header keeps a repeated document once.
- Redirects are not followed. The address must be `https`, unless the target allows `http` to an internal host.
- A status 2xx is Sent. A refusal (4xx, 501, 503, 505), a redirect and a connection that never stood are Failed. An answer that leaves it open (303, 409, 500, 502, 504), a timeout or a break after the request began is **Unknown**.
- The dispatch keeps the request without its credentials, and of the answer the status and at most 200 characters, with the secrets masked.

The dispatch is marked Unknown before the request begins, so a worker that stops halfway leaves it Unknown. Neither an Unknown nor a Failed dispatch of this channel is sent again by itself; a person decides with Send Again (Failed) or Send Again on Request (Unknown).

While the e-mails of the site are muted (`mute_emails` in its configuration) or its e-mail queue is suspended, this channel makes no request either, as the channel to a secret address sends no mail: the dispatch fails with that reason, and Send Again hands it over once the site sends again. **A restored copy of a live site** holds the same targets, secrets and waiting dispatches, and would hand documents to the real services: set `mute_emails` on it before its scheduler and workers start. Whoever mutes only the e-mails of a live site stops its HTTP dispatches too.

## E-Mail to a secret address

Some services take documents by e-mail from whoever knows an address. **E-Mail to a Secret Address** sends the mail of a rule to the address its Dispatch Target keeps encrypted. The address appears in no rule, dispatch, message or error; they show the title of the target.

Frappe's e-mail queue would keep the address in clear text in the queue, its recipients, the Communication and the error log. The channel therefore speaks to the mail server of the Sender Account itself, always over a verified TLS connection, and leaves no entry in the queue and no Communication. Footer, signature, the "always BCC" address and the copy in the sent folder of the account are not added. Muted e-mails and a suspended queue are respected. Accounts of the service Frappe Mail are refused. The mail server and the mailbox of the recipient still see the address, as with every mail, and a System Manager can read it through Frappe's methods for passwords.

As with HTTP, the mail is handed over once: a break after the mail server began to take it is Unknown and not repeated by itself.

## Sending again

A failed sending never fails the submit; the Dispatch is recorded as Failed with the reason, such as a document without a recipient or an account that does not send. Once the cause is fixed, **Send Again** on the Dispatch hands the same Dispatch to its channel again, composed anew from the rule and the document as they are now, and sends only to the recipients the channel has not reported as sent. Each hand-over is kept as an attempt with its time, reference, status, error, hash, and the subject, text, recipients and attachments it handed over; a later attempt replaces them on the dispatch but never on an earlier attempt. A Failed dispatch of a document that was cancelled since ends as Not Sent.

**Send Again on Request** sends a document once more on purpose, after its dispatch reached its end (Sent, Failed, Unknown or Not Sent), for example because the customer asks for the invoice again. It makes a new Dispatch with a reason that must be given, linked to the first one. A dispatch a rule made is composed anew from the rule; any other, such as one from the e-mail dialog, is sent again to the same recipients with the same subject, text and attachments, and its rule is kept only as a reference.

## The preset invoice by e-mail on submit

**Load Preset** on the list of Dispatch Rules loads the preset "Invoice by E-Mail on Submit" for a company, in German or English, with the sender account and an optional BCC. It makes:

- the attach field **Invoice PDF** (`invoice_pdf`) on Sales Invoice, read only and not changeable after submit, which holds the PDF stored at submit. The field belongs to the invoices, not to the app: removing Versandbote leaves it and the links to the stored PDFs in place;
- the e-mail templates "Versandbote: Rechnung per E-Mail" and "Versandbote: Invoice by E-Mail" in HTML mode, each made only when it does not exist and never overwritten; the rule takes the one of the chosen language as its default and both by language, so an invoice in English gets the English text; one template carries all four wordings of payment;
- the rule: Sales Invoice, event Submit, the company, returns not sent, recipients from the contact of the invoice, the template, the stored file from the field Invoice PDF, which must contain an e-invoice, and Send the Stored File from the E-Mail Dialog.

Loading again changes nothing that exists, also not what a person changed since. The app that stores the hybrid PDF with the embedded e-invoice in the field is the site's choice: with PDF on Submit, a row for Sales Invoice with the field `invoice_pdf` in its settings does it; the preset says when such a row is missing, or when no such app is installed.

## The preset dunning by e-mail on request

**Load Preset** also offers "Dunning by E-Mail on Request", in German or English, for a company. It makes the e-mail templates "Versandbote: Mahnung per E-Mail" and "Versandbote: Dunning by E-Mail" in HTML mode for Dunning, each only when it does not exist and never overwritten, and the rule: Dunning, event Manual, the company, recipients from the contact of the Dunning, the template of the chosen language as default and both by language, the print of the Dunning as attachment in the default print format of Dunning, and, switched off, the invoices of the Dunning as linked attachments: their stored PDF, which must carry its e-invoice, where the invoices have the field of the invoice preset; on a site without it, a fresh print of each invoice in the default print format of Sales Invoice, which is not the PDF sent before and carries no e-invoice ([Linked documents](#linked-documents)). Loading again changes nothing that exists.

The rule never sends by itself on submit. A Dunning goes out when a person chooses the rule under **Send by Rule** on its form, or when the receivables app Forderungsbote sends it for a level whose action names the rule; the level's print format, where its action names one, replaces the default print format for that Dunning ([Interfaces](interfaces.md#dunning-letters-for-forderungsbote)). A Dunning is sent once per rule; the form of the Dunning shows the dispatch.

The text names the invoices of the Dunning, its amount and, where Forderungsbote stored one on the Dunning, the payment deadline; on a site without Forderungsbote, or for a Dunning without a deadline, the sentence about the deadline is left out.

ERPNext copies the contact e-mail of the invoice into a Dunning made from it, but sets the Dunning's contact person anew to the customer's primary contact whenever the Dunning is saved; the letter addresses that person. For a Dunning the e-mail channel therefore takes the e-mail of the contact person first and the copied contact e-mail only when the Dunning has no contact person or that person no e-mail.

## The e-mail dialog

Where an enabled rule of a document's type has **Send the Stored File from the E-Mail Dialog** and holds for the document, the e-mail dialog of the desk is Versandbote's for that document, whether it is opened from the form's menu or from the timeline's New Email button:

- **A submitted document**, or one of a type that cannot be submitted, opens Frappe's dialog at once, with sending blocked until the server has answered: its Send button and Schedule email are disabled, and its send itself, which Ctrl+S reaches too, refuses with a message; after the server's answer and Frappe's restore of an unsent draft, the stored file of the rule is attached and selected, the print Frappe would attach is unticked, and the recipient Frappe filled in from the form is replaced by the rule's recipients (its fixed addresses, its document field, or the contact of the document), and where those give none, by the contact e-mail of the document. Recipients a caller set itself are kept. If the server cannot be asked, the dialog says so and sending stays blocked, as it does for a dialog closed with a message. A second click while the dialog is open, or still being shown, shows the same dialog.
- **A draft** opens no usable dialog: the dialog closes again, also when Frappe is still showing it, without keeping its unsent text, and a message says that a draft is not sent and that the PDF of record, with its embedded e-invoice, is made on submit.
- **A submitted document whose stored file is missing** opens no usable dialog: the dialog closes again, and a message names the field of the missing file and says that the document is not sent. The same holds when the file is not the one an earlier dispatch handed over.

On the server the same holds for every caller of the dialog's method: a print is replaced by the stored file, a draft is refused when a print or its stored file would go with it (a plain note about a draft goes out), and a missing or changed stored file is refused, so that a fresh print without the embedded e-invoice never goes out in its place. A sending leaves a Dispatch with the origin E-Mail Dialog; the form of the document says so above its fields; Frappe's own check of the right to e-mail the document comes first. Such a dispatch, sent again on request, goes to the same recipients with what the person wrote. A person who picks the rule's e-mail template in the dialog gets the same text source as the rule.

Replying to or forwarding an existing communication keeps Frappe's own dialog, and so does the dialog Frappe reopens with the recovered recipients and attachments after Undo Send, and every document no such rule covers, including a cancelled one. Where several such rules hold for a document, the one naming its company comes before one for every company, then the title decides; the dialog and the server choose the same. Saving or deleting a rule clears the boot Frappe keeps for each user, so that the desk learns of the change at its next load.

Frappe offers no hook before its e-mail dialog opens, so the desk script of the app wraps the one constructor the menu, the print view and the timeline use, returns Frappe's composer at once as callers expect, `frappe.views.CommunicationComposer`, and passes Frappe's own options for the attachment (`attach_document_print`, `selected_attachments`) and the recipients; without that constructor nothing is wrapped. The server side goes through the hook `override_whitelisted_methods` on the dialog's method ([Interfaces](interfaces.md#the-e-mail-dialog)). Neither covers Frappe's Notification, Auto Repeat, or Python code that calls Frappe's mail functions directly: those send what they are set up to send.

## Send by rule

On the form of a submitted document with rules, the menu **Send by Rule** lists each rule that holds for the document and has not sent it yet; choosing one sends the document by that rule after a confirmation. Above the fields the form names what each rule sent and its status, and offers **Send Again** for a failed one to a Versandbote Manager or System Manager who may e-mail the document. A cancelled document or a draft offers no rule. A rule sends a document once, also from this menu; two clicks at once get the same dispatch.

## Dispatch targets

A channel that hands documents to a service, such as the HTTP channel, sends to a **Dispatch Target** (German: Versandziel): its base URL, the kind of authentication (none, a secret in a header, basic authentication, or OAuth2 client credentials) with its fields, and the secret, which is stored encrypted and shown in no list. When the scheme, host or port of an address changes, the secret must be entered again. A rule of such a channel names its target in the field Dispatch Target. The Versandbote Manager keeps the targets and disables one that is no longer used; nobody deletes one. A target of the channel E-Mail to a Secret Address holds that address instead of a base URL. How a channel of another app uses one is described in the [Interfaces](interfaces.md#dispatch-targets).

## What a dispatch proves

The hash of a dispatch covers the subject and the text as Versandbote handed them to the queue and the SHA-256 of each attachment at that moment. The e-mail queue adds the footer and the signature of the account afterwards, so the hash does not cover the bytes on the wire. A queued or sent e-mail is not a delivered one: the record shows what was handed to the channel and what the channel reported ([Disclaimer](disclaimer.md)).

## Removing the app

A dispatch may be a record a company has to keep. Removing the app is therefore refused while dispatches exist. Export them first; to remove the app together with them, set `versandbote_remove_dispatches` to 1 in the configuration of the site (`bench --site <site> set-config versandbote_remove_dispatches 1`). A dry run of the removal deletes nothing: the rows of the PDFs rendered for dispatches go in the transaction of the removal, and their files on the disk only once it is committed.
