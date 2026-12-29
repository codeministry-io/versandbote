# Sending

[Deutsch](../de/sending.md)

This page describes how Versandbote sends a document: the rules, the dispatches they leave, the e-mail channel, and what happens when something goes wrong.

## Roles

- **Versandbote Manager** and **System Manager** keep the rules and send a failed dispatch again.
- **Accounts Manager** reads the rules; **Accounts Manager**, **Accounts User** and **Auditor** read the dispatches.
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
| Condition | a Python expression on `doc`, such as `not doc.is_return`; empty: every document |
| Channel | how the document is sent; today the built-in channel E-Mail |
| Recipients From | **Contact of the Document** (for e-mail: its contact e-mail, else the e-mail of its contact person), **Document Field** (a text field of the document) or **Fixed Addresses** |
| BCC | addresses that get a blind copy |
| Sender Account | the outgoing e-mail account that sends |
| E-Mail Template | subject and text; they use the fields of the document such as `{{ name }}` and `{{ customer_name }}`, and the document itself as `{{ doc.grand_total }}` |
| Attachment | **Stored File from Field**: the file stored in an attach field of the document, never a new print; **All Stored Attachments**: every file attached to the document; **Print Format**: a PDF of the document in a print format; **None** |

Several rules may send the same document type on the same event, each with its own condition. Saving refuses a rule that could not send: the event Submit on a DocType that cannot be submitted, a condition that is no Python expression, a channel no app offers, a recipient field that holds no text, a fixed recipient or BCC address that is no e-mail address, an e-mail rule without account or template, an attachment field that is no attach field, or a print format missing.

## When a document is submitted

1. The submit records a **Dispatch** with the status Waiting for each enabled rule of the document's type with the event Submit whose company and condition hold, and schedules its sending for after the commit. A rule whose condition cannot be evaluated is written to the Error Log under the title Versandbote; the submit goes on.
2. After the commit, a background job hands the Dispatch to its channel. The e-mail channel puts the message into Frappe's e-mail queue with the rule's account; Frappe sends it, retries it, and applies the site's own settings of footer, signature, tracking and unsubscribing.
3. The Dispatch records the recipients, the subject and text as sent, the SHA-256 of each attachment, a hash over the whole message, the entry of the e-mail queue and the time, and gets the status Queued.

A rule sends a document **once**: the Dispatch carries a key that is unique for the rule and the document, so a second job, a second event or a request by another app finds the Dispatch that exists and sends nothing again.

## The stored file

When a rule attaches a **Stored File from Field** and the field is still empty after the submit, for example because the PDF is made in the background, the Dispatch stays Waiting. It is sent as soon as a file is attached to that document, and the sweep every five minutes tries every Waiting Dispatch again. A Dispatch that waits for good shows that the file never arrived.

## Status

| Status | Meaning |
|---|---|
| Waiting | recorded, not handed to the channel yet, or waiting for its stored file |
| Queued | handed to the channel, which has not reported it sent |
| Sent | the channel reported it sent; for e-mail, Frappe's e-mail queue sent it |
| Failed | it could not be handed over, or the channel reported a failure; the field Error says why |

The sweep every five minutes follows the entries of the e-mail queue: Sent makes the Dispatch Sent, and Error, after Frappe's own retries, makes it Failed with the last line of the error. An entry of the queue that no longer exists fails the Dispatch.

## Sending again

A failed sending never fails the submit; the Dispatch is recorded as Failed with the reason, such as a document without a recipient or an account that does not send. Once the cause is fixed, **Send Again** on the Dispatch hands the same Dispatch to its channel again, composed anew from the rule and the document as they are now. Only a failed Dispatch can be sent again, so a document is still sent once by its rule.

## What a dispatch proves

The attachments of a Dispatch are written as `sha256sum` writes them, so a file can be checked against the record with `sha256sum --check`. A queued or sent e-mail is not a delivered one: the record shows what was handed to the channel and what the channel reported ([Disclaimer](disclaimer.md)).
