# Sending

[Deutsch](../de/sending.md)

This page describes how Versandbote sends a document: the rules, the dispatches they leave, the e-mail channel, and what happens when something goes wrong.

## Roles

- **Versandbote Manager** and **System Manager** keep the rules. Only a System Manager writes the condition of a rule. The texts are ERPNext's own e-mail templates, which Frappe lets a System Manager write; an administrator who wants the Versandbote Manager to edit them grants the role read, write and create on Email Template in the Role Permission Manager. Versandbote does not change the permissions of Email Template itself.
- A **dispatch** is open to whoever may read the document it records, and to nobody else. Opening one checks the document itself with all of Frappe's rules. The list, the link search, the API of lists and the tables of recipients and attachments show only the dispatches of document types a person reads without restriction; a type the person may only select in link fields, reads only under a user permission (such as one company), only as the owner of a document, or under a condition of another app or of a server script of the type Permission Query is left out of the list, and its dispatches stay reachable through their documents.
- **Sending again**, of a failed dispatch or on request, is for a Versandbote Manager or a System Manager who may e-mail the document. Another app calls the functions of the [Interfaces](interfaces.md), which check the right to e-mail the document.
- Nobody writes or deletes a dispatch; only Versandbote writes it.

## A rule

A **Dispatch Rule** (German: Versandregel) says which documents of a type are sent when, through which channel, to whom and with what. Its fields:

| Field | Meaning |
|---|---|
| Title | the name lists and forms show |
| Document Type | the DocType the rule sends, such as Sales Invoice |
| Event | **Submit**: sent once the document is submitted; **Manual**: sent only when a person or another app asks for it |
| Disabled | a disabled rule sends nothing |
| Company | only documents of this company; empty: every company |
| Also Send Returns | without it, a return, such as a credit note made from an invoice, is not sent |
| Condition | for experts, written only by a System Manager: a Python expression on a read-only copy of the values of the document, such as `doc.grand_total > 0`; empty: every document |
| Channel | how the document is sent; today the built-in channel E-Mail |
| Recipients From | **Contact of the Document** (for e-mail: its contact e-mail, else the e-mail of its contact person), **Document Field** (a text field of the document, chosen from a list) or **Fixed Addresses** |
| CC, BCC | addresses that get a copy or a blind copy |
| Sender Account | the outgoing e-mail account that sends |
| Sender Name | the name the recipient sees as the sender; empty: the name of the e-mail account |
| E-Mail Template | subject and text of the e-mail, from an e-mail template in HTML mode ([The texts](#the-texts)) |
| Attachment | **Stored File from Field**: the file stored in an attach field of the document, chosen from a list, never a new print; **All Stored Attachments**: every file attached to the document; **Print Format**: a PDF of the document in a print format; **None** |

Several rules may send the same document type on the same event; saving a rule warns when another enabled rule of the same type and event can send the same document. Saving refuses a rule that could not send: the event Submit on a DocType that cannot be submitted, a condition that is no Python expression, a channel no app offers, a recipient field that holds no text, an address that is no e-mail address, an e-mail rule without account or e-mail template, a template not in HTML mode or meant for another document type, a subject or text that is no valid template, an attachment field that is no attach field, or a print format missing.

## The texts

Subject and text come from ERPNext's own **Email Template** that the rule names, the same template a person can pick in the e-mail dialog of the desk. The template must be in HTML mode (Use HTML, with the text in its field Response (HTML)), because the rich-text editor of the other mode can change placeholders and control blocks; saving a rule refuses a template in the other mode, and a dispatch whose template was switched back fails with that reason. A template that names a document type must name the rule's. Versandbote renders subject and text with its own strict rendering, not with the template's; both are Jinja:

- `{{ doc.<field> }}` is a value of the document, such as `{{ doc.name }}` or `{{ doc.customer_name }}`, and `{{ formatted.<field> }}` the same value as the desk shows it, such as an amount with its currency.
- The text is HTML. Every value put into it is escaped: a customer name with an ampersand or a bracket reaches the recipient as written, never as markup.
- The subject is one line of plain text.
- A value the document does not have, such as a misspelt field, stops the sending: the dispatch fails with the name of the value, and the recipient never gets a mail with an empty gap or with `{{ x }}`.
- An empty value, such as a contact name the document does not have, stops the sending too, so that a recipient never reads "Dear None". A template that allows an empty value says so: `{{ doc.contact_display | default('Sir or Madam', true) }}` puts out the default instead, and `{% if doc.contact_display %}` asks for it.
- The values are a read-only copy; a template cannot call methods of the document or change it.
- The Dispatch keeps the rendered subject and text and the name of the template they came from. Removing the app leaves the e-mail templates in place; they are the site's data.

## When a document is submitted

1. The submit records a **Dispatch** with the status Waiting for each enabled rule of the document's type with the event Submit that holds for the document, and schedules its sending for after the commit. A rule whose condition cannot be evaluated is written to the Error Log under the title Versandbote; the submit goes on.
2. After the commit, a background job hands the Dispatch to its channel. Before it does, it checks again: a disabled rule, a rule that no longer holds, a cancelled document or a document that is not submitted end the dispatch as **Not Sent** with the reason, and nothing is sent.
3. The e-mail channel records the e-mail as a Communication on the timeline of the document, as Frappe's Notification does, and puts it into Frappe's e-mail queue with the rule's account and that Communication, so that a reply is filed to the document. Frappe sends it, retries it, and applies the site's own settings of footer, signature, tracking and unsubscribing.
4. The Dispatch records each recipient with its kind (To, CC, BCC), the subject and the text exactly as they were handed to the queue, each attachment with its file, SHA-256 and size, a hash over the whole message, and the attempt with the entry of the queue and the time. It gets the status Queued.

A rule sends a document **once**: the Dispatch carries a key that is unique for the rule and the document, so a second job, a second event, two people clicking at once or a request by another app find the Dispatch that exists and send nothing again. A person or another app that sends by a rule locks the rule first; the submit relies on the unique key alone, so that submits of documents a rule sends do not wait for each other. An amended document is a new document and is sent again by its rule. The recipient is the contact at the time of the sending, not at the time of the submit. In the same way a waiting dispatch is judged on the rule's condition and the document's values at the time of the sending: a condition tightened later, or a condition on a field that changes after the submit, such as the status after a payment, ends it as Not Sent.

## Status

| Status | Meaning |
|---|---|
| Waiting | recorded, not handed to the channel yet, or waiting for its stored file |
| Queued | handed to the channel, which has not reported it sent |
| Sent | the channel reported it sent to every recipient |
| Failed | it could not be handed over, or the channel reported that it did not reach every recipient; the field Error says why |
| Unknown | the channel's own record of the mail is gone, so whether it went out is unknown; it is not offered for sending again |
| Not Sent | the rule or the document no longer allowed the sending; the field Error says why |

Each recipient has its own status. A recipient Frappe's queue leaves out, because the address unsubscribed from e-mails of the document or of the whole site, is Failed with that reason at once, and the dispatch is never Sent while a recipient was left out. The "always BCC" address of an e-mail account receives every mail of the account without being a recipient of the dispatch. A dispatch that fails is shown as such in the list of dispatches and in the note on the form of its document; Versandbote sends no notification of its own. The sweep every five minutes follows the entries of the e-mail queue: Sent makes the Dispatch Sent, and Error, after Frappe's own retries, marks each recipient the mail did not reach as Failed and the Dispatch as Failed, with the last line of the error. An entry of the queue that no longer exists makes the Dispatch Unknown. The sweep handles each dispatch in a transaction of its own, so one dispatch that fails does not stop the others.

## The stored file

When a rule attaches a **Stored File from Field** and the field is still empty after the submit, for example because the PDF is made in the background, the Dispatch stays Waiting. It is sent as soon as a file is attached to that document, and the sweep every five minutes tries every Waiting Dispatch again.

## Sending again

A failed sending never fails the submit; the Dispatch is recorded as Failed with the reason, such as a document without a recipient or an account that does not send. Once the cause is fixed, **Send Again** on the Dispatch hands the same Dispatch to its channel again, composed anew from the rule and the document as they are now, and sends only to the recipients the channel has not reported as sent. Each hand-over is kept as an attempt with its time, reference, status, error, hash, and the subject, text, recipients and attachments it handed over; a later attempt replaces them on the dispatch but never on an earlier attempt. A Failed dispatch of a document that was cancelled since ends as Not Sent.

**Send Again on Request** sends a document once more on purpose, after its dispatch reached its end (Sent, Failed, Unknown or Not Sent), for example because the customer asks for the invoice again. It makes a new Dispatch with a reason that must be given, linked to the first one. A dispatch a rule made is composed anew from the rule; any other, such as one from the e-mail dialog, is sent again to the same recipients with the same subject, text and attachments, and its rule is kept only as a reference.

## What a dispatch proves

The hash of a dispatch covers the subject and the text as Versandbote handed them to the queue and the SHA-256 of each attachment at that moment. The e-mail queue adds the footer and the signature of the account afterwards, so the hash does not cover the bytes on the wire. A queued or sent e-mail is not a delivered one: the record shows what was handed to the channel and what the channel reported ([Disclaimer](disclaimer.md)).

## Removing the app

A dispatch may be a record a company has to keep. Removing the app is therefore refused while dispatches exist. Export them first; to remove the app together with them, set `versandbote_remove_dispatches` to 1 in the configuration of the site (`bench --site <site> set-config versandbote_remove_dispatches 1`). A dry run of the removal deletes nothing: the rows of the PDFs rendered for dispatches go in the transaction of the removal, and their files on the disk only once it is committed.
