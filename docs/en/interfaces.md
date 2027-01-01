# Interfaces

[Deutsch](../de/interfaces.md)

This page is the contract between Versandbote and the other apps on a site, interface version 1. It names what other apps may rely on, what Versandbote reads of other apps, and what it changes on a site beyond its own DocTypes. Each interface carries its state: **available** since the version named, or **planned**, which means it is decided but not built yet and nothing may rely on it. A change to an interface changes this page in the same pull request.

Versandbote imports no other app of the family, and no app of the family imports Versandbote at module import time. An app that uses Versandbote checks `"versandbote" in frappe.get_installed_apps()` and looks the function up at call time with `frappe.get_attr`; an app that offers a channel names it in a hook, which Versandbote reads.

## Overview

| Interface | Kind | Direction | State |
|---|---|---|---|
| [Send a document](#send-a-document) | `versandbote.api.send` | other apps call Versandbote | available since 0.1.0 |
| [Send a failed dispatch again](#send-a-failed-dispatch-again) | `versandbote.api.retry` | other apps call Versandbote | available since 0.1.0 |
| [Send a document again on request](#send-a-document-again-on-request) | `versandbote.api.send_again` | other apps call Versandbote | available since 0.1.0 |
| [Mark a document as sent elsewhere](#mark-a-document-as-sent-elsewhere) | `versandbote.api.mark_as_sent` | other apps call Versandbote | available since 0.2.0 |
| [Check a rule before sending](#check-a-rule-before-sending) | `versandbote.api.check_rule` | other apps call Versandbote | available since 0.1.0 |
| [The dispatches of a document](#the-dispatches-of-a-document) | `versandbote.api.dispatches` | other apps call Versandbote | available since 0.1.0 |
| [Describe the interface](#describe-the-interface) | `versandbote.api.describe` | other apps call Versandbote | available since 0.1.0 |
| [Dunning letters for Forderungsbote](#dunning-letters-for-forderungsbote) | hooks `forderungsbote_dispatch_channels`, `forderungsbote_dispatch_rules`, `versandbote.api.dunning_rules`, `dunning_rule_options`, `rule_title` | Versandbote offers, Forderungsbote reads | available since 0.1.0 |
| [Register a channel](#register-a-channel) | hook `versandbote_channels` | other apps offer, Versandbote reads | available since 0.1.0 |
| [The Dispatch record](#the-dispatch-record) | DocType `Dispatch` | other apps read | available since 0.1.0 |
| [Dispatch targets](#dispatch-targets) | DocType `Dispatch Target`, `versandbote.api.target_endpoint` | channels read | available since 0.1.0 |
| [The direct-debit declaration of a mode of payment](#the-direct-debit-declaration-of-a-mode-of-payment) | field of `Mode of Payment`, read by name | Versandbote reads | available since 0.1.0 |
| [The e-mail dialog](#the-e-mail-dialog) | `override_whitelisted_methods` | Versandbote changes the site | available since 0.1.0 |

## Send a document

`versandbote.api.send(doctype, name, *, rule=None, channel=None, recipients=None, cc=None, bcc=None, subject=None, message=None, attachments=None, print_format=None, sender_account=None, target=None, ignore_permissions=False)` sends one document now and returns its `Dispatch` document. State: available since 0.1.0.

- **With a rule** (`rule`: the name of a `Dispatch Rule`): the rule decides recipients, sender, text and attachments; no other of the optional arguments may be given, except `print_format` for a rule whose attachment is a print format: it replaces the rule's print format (or, where the rule names none, the default print format of the DocType) for this Dispatch and is kept on it, so that a retry prints the same. The rule must be enabled, be a rule of the document's DocType, and hold for the document, which must be submitted if its DocType can be submitted and must not be cancelled. A document is sent at most once by the same rule: when a Dispatch of this rule and document exists, it is returned unchanged, whatever its status.
- **With a channel** (`channel`: the name of a registered channel, such as `email`): the arguments say what is sent. `recipients`, `cc` and `bcc` are lists of addresses; without `recipients` the channel's contact of the document is used. `subject` and `message` are the text (HTML for e-mail). `attachments` is a list of names of `File` documents attached to the document; `print_format` adds a PDF of the document in that print format. `sender_account` is the outgoing `Email Account` for the e-mail channel; without it Frappe's default outgoing account sends. `target` is the name of an enabled `Dispatch Target` of the channel, required for a channel that sends to one and refused for any other; a rule names its target itself. A cancelled document, or one that is not submitted, is refused. Each call is a new Dispatch.
- Exactly one of `rule` and `channel` is given.
- **Rights.** The person of the session needs the right `email` on the document, unless the caller passes `ignore_permissions=True` for a sending it has authorised itself.
- **Transaction.** The function writes in the caller's transaction and never commits or rolls it back; the Dispatch and what the channel queued are committed or rolled back together with the caller's work. A failure of the channel is rolled back to a savepoint of the function, recorded as a Dispatch with the status Failed and its error, and returned; it is not raised.
- **Two requests at once.** The function locks the rule first. Two calls for the same rule and document at the same moment return the same Dispatch; a call whose transaction read the database before the other committed raises `frappe.QueryDeadlockError` instead, and returns the existing Dispatch when it is tried again in a new transaction.
- **Refusals** raise: `frappe.DoesNotExistError` for a document, rule, channel or target that does not exist, `frappe.PermissionError` without the right, and `frappe.ValidationError` for any other request that cannot be sent, such as a rule whose condition does not hold or a sending without a recipient.
- **At the hand-over** Versandbote checks the rule and the document again; a rule that is disabled or no longer holds, a cancelled document or a draft end the Dispatch as `Not Sent` with the reason in `error`.
- **A stored file that is not there yet.** When a rule attaches a file stored in a field of the document and the field is still empty, the Dispatch is returned with the status Waiting; Versandbote sends it as soon as the file is attached, or at the latest with its sweep every five minutes.

## Send a failed dispatch again

`versandbote.api.retry(dispatch, *, ignore_permissions=False)` sends a Dispatch with the status Failed again, as the same Dispatch and only to the recipients the channel has not reported as sent, and returns it; the earlier attempt stays in the Dispatch; a Dispatch in any other status is returned unchanged. It needs the right `email` on the document of the Dispatch, and writes in the caller's transaction like `send`. Sent again, a dispatch of a rule is composed anew from the rule and the document as they are then. State: available since 0.1.0.

## Send a document again on request

`versandbote.api.send_again(dispatch, reason, *, ignore_permissions=False)` sends the document of a Dispatch once more on purpose, after that Dispatch reached its end (`Sent`, `Failed`, `Unknown` or `Not Sent`): a new Dispatch with the origin `Send Again`, the `reason` (required) and a link to the first in `previous`, composed anew from the rule, or from the first Dispatch when it had none. It needs the right `email` on the document and writes in the caller's transaction like `send`. State: available since 0.1.0.

## Mark a document as sent elsewhere

`versandbote.api.mark_as_sent(rule, doctype, name, reason, *, ignore_permissions=False)` records that a document was sent by other means, such as the system a company used before, so that the rule never sends it, and returns the names of the dispatches that say so: one for the document, or, for a rule with one dispatch per attachment, one for each file attached to it. Each has the origin `Sent Elsewhere`, the status `Not Sent`, the `reason` (required) in `error`, and the files with their SHA-256, so that a target that takes each file only once counts them as sent. A dispatch of the rule that waits or failed becomes that record; one that was handed over is returned unchanged. A draft can be marked before it is submitted; a cancelled document, a document of another DocType than the rule's, and, for a rule with one dispatch per attachment, a document without a file are refused. It needs the right `email` on the document and writes in the caller's transaction like `send`. State: available since 0.2.0.

## Check a rule before sending

`versandbote.api.check_rule(rule, doctype, name=None, *, ignore_permissions=False)` returns the refusal code a sending by the rule would meet, or `None` when nothing stands in its way; it makes, records and sends nothing, and never raises for a rule or document it cannot judge: it answers with a code. Without `name` it checks the rule for the DocType; with `name` also for that document. It runs the functions `send` runs before it makes a Dispatch and, as far as they only read, those of the hand-over: it resolves the recipients exactly as the sending does, from the contact of the document (its contact e-mail, else the e-mail of its contact person; for a Dunning the contact person first), from the document field, or from the fixed addresses, so `no_recipient` tells a caller before sending that a document has no recipient; it checks the e-mail template of the document's language, and the stored files of the document and of its linked documents as the sending checks them. With `name` it asks for the right `email` on the document, as `send` does, unless `ignore_permissions=True`, and answers `not_permitted` without it; no exception is part of its contract. State: available since 0.1.0.

| Code | Meaning | Checked |
|---|---|---|
| `rule_unknown` | there is no Dispatch Rule of that name, for example one deleted while another app still names it | always |
| `document_unknown` | the DocType does not exist, or, with `name`, there is no document of that name in it, for example one deleted in the meantime | always |
| `not_permitted` | the person may not e-mail the document, without `ignore_permissions=True` | with `name` |
| `rule_sends_by_itself` | the rule's event sends by itself (Submit), so a caller that decides when to send must not use it | always |
| `another_rule_sends_by_itself` | another enabled rule sends the same documents by itself on submit, so they would go out twice; `rules_sending_by_itself` names it | always |
| `rule_disabled` | the rule is disabled | always |
| `rule_other_doctype` | the rule is for another DocType | always |
| `template_not_html` | an e-mail template of the rule is not in HTML mode | always |
| `template_other_doctype` | an e-mail template of the rule names another DocType | always |
| `document_cancelled` | the document is cancelled | with `name` |
| `document_draft` | the document can be submitted and is not | with `name` |
| `rule_does_not_apply` | the rule's company, returns setting or condition does not hold for the document | with `name` |
| `document_before_start` | the document is from before the day the rule starts | with `name` |
| `condition_error` | the rule's condition cannot be evaluated for the document | with `name` |
| `channel_unknown` | no installed app offers the rule's channel | with `name` |
| `no_recipient` | the rule finds no recipient for the document | with `name` |
| `recipient_invalid` | a recipient, CC or BCC of the e-mail channel is no e-mail address | with `name` |
| `stored_file_missing` | a stored file the rule attaches, of the document or of a linked document, is not attached yet | with `name` |
| `linked_document_cancelled` | a linked document whose file the rule attaches is cancelled | with `name` |
| `linked_document_not_readable` | the person may not read a linked document whose file the rule attaches | with `name` |
| `stored_file_changed` | a stored file is not the one a dispatch of its document handed over before | with `name` |
| `stored_pdf_too_large` | a stored PDF must carry an e-invoice and is too large to open | with `name` |
| `einvoice_missing` | a stored PDF must carry an e-invoice and carries none | with `name` |
| `file_type_not_accepted` | a stored file is of no type the rule accepts, judged by its content | with `name` |
| `file_too_large` | a stored file is larger than the rule accepts | with `name` |
| `attachments_too_large` | the stored files together are larger than one e-mail may carry (20 MB) | with `name` |

`rule_sends_by_itself` and `another_rule_sends_by_itself` apply to every DocType, so a rule on request next to a rule (or preset) that sends the same documents on submit is refused to sister apps, which is intended; they are for callers that decide themselves when a document goes out, such as Forderungsbote for a level sent by confirmation; `send` itself still sends by such a rule when asked, as the desk's Send by Rule does. `versandbote.api.rules_sending_by_itself(rule, doctype=None, name=None, *, ignore_permissions=False)` returns the other rules as `[{"name": ..., "title": ...}]`, for one document when `doctype` and `name` are given; for a document the person may not read it returns an empty list, since whether another rule's condition holds tells something about the document. Server code that has already decided to send, such as an automation of Forderungsbote that calls `check_rule` with `ignore_permissions=True`, passes `ignore_permissions=True` here too. `send` refuses `rule_other_doctype` and the document's state (`document_cancelled`, `document_draft`, `rule_disabled`, `rule_does_not_apply`) by raising before it makes a Dispatch; the other codes it meets at the hand-over, where they fail the Dispatch with the reason, or, for `stored_file_missing`, leave it Waiting. A check that passes is no promise: a template that renders an empty value, a print larger than the limit, the channel itself or a change between the check and the sending can still fail the Dispatch.

## The dispatches of a document

`versandbote.api.dispatches(doctype, name, *, ignore_permissions=False)` returns one dict per Dispatch of the document, newest first: `name`, `rule` (or `None`), `rule_title` (the rule's readable name, or `None`), `channel`, `origin`, `status` (one of `Waiting`, `Queued`, `Sent`, `Failed`, `Unknown`, `Not Sent`, as [the Dispatch record](#the-dispatch-record) describes them) and `modified`, the time of its last change. A caller asks with it whether a document went out, for example before a later dunning level, without reading the app's tables. It needs the right to read the document, as reading its Dispatches does, unless `ignore_permissions=True` for server code that owns the decision; it writes nothing. State: available since 0.1.0.

## Describe the interface

`versandbote.api.describe()` returns `{"app": "versandbote", "version": ..., "interface": 1, "functions": [...]}`: the version of the app, the version of this interface, which changes only with an incompatible change, and the names of the functions of `versandbote.api` this page describes. A caller checks these instead of probing signatures. State: available since 0.1.0.

## Dunning letters for Forderungsbote

The receivables app Forderungsbote lets each dunning level name what happens with a Dunning; a level's action can name a channel and a Dispatch Rule. Versandbote declares both in its `hooks.py`, which Forderungsbote reads; neither app imports the other. State: available since 0.1.0.

- **`forderungsbote_dispatch_channels = ["email"]`**: the channels Versandbote offers for a level's action.
- **`forderungsbote_dispatch_rules = "versandbote.api.dunning_rules"`**: `versandbote.api.dunning_rules(dunning_type=None)` returns the names of the enabled Dispatch Rules for `Dunning` that send on request (event Manual); a rule that sends by itself on submit is never offered, since it would send every Dunning whatever its level decides. With a Dunning Type it leaves out the rules of another company than the Dunning Type's; a rule with a condition stays in the list, because a condition is judged per Dunning, which `check_rule(rule, "Dunning", name)` answers.
- **The name to show** (`versandbote.api.rule_title(rule)`). A rule is named by a hash; its readable name is the field `title` of `Dispatch Rule`, which the desk shows in links. `rule_title` returns it to anyone who may read the rule, or who may read documents of its DocType and, where the rule names a company, that company (an Accounts User reading Dunnings sees the titles of the Dunning rules of the companies they may read), and `None` for an unknown rule, a rule whose DocType no longer exists, or anyone else; it raises nothing. `dunning_rule_options` and `rules_sending_by_itself` list only the rules whose title the person may see this way, and `rules_sending_by_itself` answers `[]` for an unknown rule, DocType or document. `dispatches` returns it with each Dispatch as `rule_title`. `versandbote.api.dunning_rule_options(dunning_type=None)` returns the rules of `dunning_rules` with their titles as options of a field, `[{"value": name, "label": title}]`; `dunning_rules` and `check_rule` keep returning names and codes, as agreed with the receivables app.
- **Sending.** Forderungsbote, or a person, sends a Dunning with `send("Dunning", name, rule=rule)`, passing `print_format` when the level's action names one. The same rule and Dunning give the same Dispatch, however often it is called; the form of the Dunning shows it as the form of an invoice does.
- **The preset "Dunning by E-Mail on Request"** makes such a rule ([Sending](sending.md#the-preset-dunning-by-e-mail-on-request)).

## Register a channel

An app offers a channel by naming an object in its `hooks.py`: `versandbote_channels = ["<app>.<module>.CHANNEL"]`. Versandbote reads `frappe.get_hooks("versandbote_channels")` and resolves each entry with `frappe.get_attr` when it sends, so the app that offers the channel imports nothing of Versandbote. Versandbote offers its own channels, `email`, `http` and `secret_email`, the same way. State: available since 0.1.0, the attributes `uses_recipients` and `hands_over_once` and what belongs to them since 0.2.0.

The object has these attributes:

| Attribute | Type | Meaning |
|---|---|---|
| `name` | str | the key of the channel, lower-case letters, digits and `_`, unique on the site, such as `email`; it is stored in rules and dispatches and never changes |
| `label` | str | the English name the desk shows and translates, such as `E-Mail` |
| `uses_target` | bool | whether a sending through the channel names a `Dispatch Target` |
| `uses_recipients` | bool, optional | whether a sending has recipients; default `True`. With `False` the message goes to its target alone, and a rule or a call that names recipients is refused |
| `hands_over_once` | bool, optional | whether what `send` does cannot be rolled back, such as a request to a service; default `False`. With `True` the dispatch is handed over in a job of its own, is marked `Unknown` before `send` begins and stays so when `send` raises; only an answer changes it, and nothing repeats it by itself |
| `send(message)` | callable | hands one message to the channel and returns a dict (below); raises when it cannot |
| `status(reference_type, reference_name)` | callable | the status of a message handed over earlier: a dict (below), or `None` while nothing changed |
| `contact(document)` | callable | the recipients the channel takes from the contact of a document, as a list of strings; an empty list when there are none |

`message` is a dict: `dispatch` (the name of the Dispatch), `document_type`, `document_name`, `recipients`, `cc` and `bcc` (lists of str; a Dispatch sent again lists only the recipients not reported as sent), `email_template` (str or `None`), `subject` (str), `message` (str, HTML), `attachments` (list of dicts with `file`, the name of the `File`, `file_name`, `sha256`, the SHA-256 of its content in lower-case hexadecimal, and `size` in bytes), `sender_account` and `sender_name` (str or `None`) and `target` (the name of the `Dispatch Target` the message goes to for a channel that sets `uses_target`, else `None`). It also carries `key`, a text that is the same for every attempt of the dispatch and differs for every other one, for a service that recognises a repetition, `request` (a dict with `body`, `path`, `file_field` and `fields` of a rule of the HTTP channel, else `None`), and in each attachment `source_sha256`, the SHA-256 of the stored file where a photo was made into a PDF, else the same as `sha256`.

`send` returns a dict with `status` (`"Queued"`, `"Sent"`, or, with an `error` that says why, `"Failed"` when nothing went out and `"Unknown"` when nobody can say), `reference_type` and `reference_name` (the DocType and name of the channel's own record of the message, such as an `Email Queue`, or `None`) and optionally `response`, a short text of the service's answer without secrets, `sender_account`, the account the channel used, `communication`, the name of a `Communication` it made, and `recipients`, a dict of each address the channel left out with the status `"Failed"`. `status` returns a dict with `status` (`"Queued"`, `"Sent"`, `"Failed"` or `"Unknown"`, the last when the channel's own record is gone), optionally `error` (str) and optionally `recipients`, a dict of each address and its status (`"Queued"`, `"Sent"`, `"Failed"` or `"Unknown"`). Versandbote checks both shapes and records a channel that answers otherwise as failed.

## The Dispatch record

Each sending leaves one `Dispatch` document, named `DSP-00001` and so on. Other apps read it by name; only Versandbote writes it, and nobody deletes it. A document a Dispatch names cannot be deleted while the Dispatch exists, because Frappe keeps a document that another document links to. Whoever may read the document may read its dispatches, and nobody else (the hooks `has_permission` and `permission_query_conditions` of Versandbote); a list of dispatches leaves out the document types the person reads only with a restriction ([Sending](sending.md#roles)). State: available since 0.1.0.

| Field | Meaning |
|---|---|
| `document_type`, `document_name` | the document that was sent |
| `rule` | the `Dispatch Rule` it was sent by, empty for a sending through a channel |
| `channel` | the name of the channel |
| `target` | the `Dispatch Target` it was sent to, for a channel that sends to one |
| `origin` | `Rule`, `Request` (a sending through a channel), `E-Mail Dialog`, `Send Again` or `Sent Elsewhere` |
| `status` | `Waiting`, `Queued`, `Sent`, `Failed`, `Unknown` or `Not Sent` ([Sending](sending.md#status)) |
| `error` | why it failed or was not sent |
| `test_mode` | 1 for a dispatch of a rule in test mode: nothing went out |
| `file` | the one `File` it sends, for a rule with one dispatch per attachment |
| `request` | what an HTTP request carried beside the file, as JSON without credentials |
| `previous`, `reason` | for a sending again on request: the first Dispatch and the reason |
| `sender_account` | the outgoing `Email Account` |
| `recipients` | child table `Dispatch Recipient`: `kind` (`To`, `CC`, `BCC`), `address`, `status` and `postal_address`, a link to an `Address` for a channel that sends letters |
| `email_template` | the `Email Template` subject and text were rendered from |
| `subject`, `message` | subject and text exactly as they were handed to the channel; the e-mail queue adds footer and signature afterwards |
| `communication` | the `Communication` on the timeline of the document, for an e-mail |
| `attachments` | child table `Dispatch Attachment`: `file`, `file_name`, `sha256`, `source_sha256` (of the stored file, where a photo went out as a PDF) and `size`, taken when the message was handed over |
| `content_hash` | the SHA-256 over subject, text and the hashes of the attachments |
| `attempts` | child table `Dispatch Attempt`, one row per hand-over: `attempted_on`, `status`, `reference_type` and `reference_name` (the channel's own record, such as the `Email Queue` entry), `content_hash`, `error`, `response` (the short answer of a service), and `subject`, `message`, `recipients` and `attachments` as this attempt handed them over |
| `queued_on`, `sent_on` | when the message was last handed to the channel and when the channel reported it sent |

## Dispatch targets

A `Dispatch Target` holds an endpoint a channel sends to: a title, the channel it belongs to, a base URL, the kind of authentication with its fields, a secret in an encrypted Password field, and a Disabled switch. It is the place where a channel that hands documents to a service, such as a provider of letters by post or an HTTP hand-over, keeps its account. The kinds of authentication are `No Authentication`, `Header Secret` (a header name, the secret is its value), `Basic` (a username, the secret is the password) and `OAuth2 Client Credentials` (a token URL, a client ID and an optional scope, the secret is the client secret); a channel that needs another kind would add fields to the target. State: available since 0.1.0; the channels `http` and `secret_email`, `allow_http`, `secret_address` and `once_per_file` since 0.2.0. A target of `secret_email` holds one e-mail address in the encrypted field `secret_address` and no base URL; `once_per_file` keeps a file with the same content from going to the target twice ([Sending](sending.md#one-dispatch-per-attachment)).

- **Who keeps it.** The Versandbote Manager and the System Manager create and change targets; nobody deletes one, it is disabled instead, and a rule or dispatch that links it keeps it. Nobody else reads it.
- **What saving checks.** The base URL and the token URL are `https` addresses, or `http` ones to an internal host where the target allows it, with a host and without user, password, query or fragment; a header name is an HTTP token (RFC 9110); each kind of authentication has the fields and the secret it needs, and a target without authentication keeps no secret. When the scheme, host or port of the base URL, or of the token URL the authentication uses, changes or is set anew while a secret is stored, the save must carry the secret again, in the desk as over REST, so that nobody leads a stored secret elsewhere; another path, or a save without the field, keeps it. No message repeats the address or the header.
- **The secret** lies encrypted outside the table, as Frappe keeps every Password field, is shown in no list, and the history of changes holds asterisks in its place. A System Manager can still read it through Frappe's own methods for passwords, as with every Password field; whoever may be System Manager is trusted with it. Before an error text of a dispatch is stored in the Dispatch or in the Error Log, Versandbote masks in it the secret of that dispatch's target, decrypting only that one: as it is, URL-encoded, escaped inside JSON, and, for Basic, the header value (base64 of user:secret). A token or other value the channel obtains during the hand-over or while it answers `status`, such as an OAuth2 access token, is masked only when the channel registers it with `versandbote.api.mask(value)`, looked up at call time like `target_endpoint`; the registration holds until that step ends, including the traceback the sweep writes for it, and is ignored outside such a step. Values shorter than four characters are not masked, and a secret the channel transforms in another way is not recognised. Removing the app deletes the encrypted values together with the table.
- **How a channel provider uses it.** The channel sets `uses_target = True`. A rule of the channel and every call of `send` through it must name an enabled target of that channel; Versandbote refuses anything else before it hands the message over, and passes the name as `message["target"]`. The channel reads the endpoint on the server with `versandbote.api.target_endpoint(name)`, looked up at call time with `frappe.get_attr`, which returns `base_url`, `authentication`, `header_name`, `username`, `token_url`, `client_id`, `scope` and `secret`, and refuses a disabled target. The channel sends only to addresses at or below the base URL, compared at a boundary of scheme, host, port and path, so that `https://archive.example.com` is no prefix of `https://archive.example.com.example.net`; `versandbote.core.targets.within(base_url, url)` makes that comparison. It never logs the secret and never returns it in its answer, which the Dispatch records.

## The direct-debit declaration of a mode of payment

Versandbote reads what the sibling app Forderungsbote adds to ERPNext: the check `sepa_direct_debit` on `Mode of Payment`, which declares a mode of payment as collected by SEPA direct debit, and the mandate `sepa_mandate` on `Sales Invoice`. With Forderungsbote installed it asks `forderungsbote.api.is_sepa_direct_debit(mode_of_payment)`, looked up at call time; when that function does not exist in the installed state, or refuses the person sending for lack of rights on Mode of Payment, and without Forderungsbote, it reads the check by name when it exists, without regard to the rights of the person sending, since the wording discloses no record of a mode. It never adds either field itself, and gives templates the variable `payment_wording`: `settled` when nothing is outstanding on the document, `direct_debit` when every row of its payment schedule that carries an amount has a mode collected by direct debit and the document names a mandate, `neutral` when it names no mandate or the declaration does not exist on the site, and `transfer` otherwise. State: available since 0.1.0.

## The e-mail dialog

To send the stored file of a document instead of a new print from the e-mail dialog of the desk, Versandbote wraps Frappe's whitelisted method `frappe.core.doctype.communication.email.make` through the hook `override_whitelisted_methods`. Frappe calls the last override of a method that the installed apps name; Versandbote hands every call on to the override of an app listed before it in the hooks, or else to Frappe's method, so an earlier override keeps working; an app listed after Versandbote takes the method from it. The wrap runs Frappe's check of the right `email` first, accepts the same HTTP methods as Frappe's method, passes every argument on unchanged and touches only `print_format`, `print_html` and `attachments`, and refuses a draft such a rule covers; it touches them only for a submitted document, or one whose type cannot be submitted, for which a rule with "Send the Stored File from the E-Mail Dialog" holds; such a sending leaves a Dispatch with the origin `E-Mail Dialog`. It covers callers of the method over HTTP, such as the e-mail dialog of the desk, not Frappe's Notification, Auto Repeat or direct Python calls ([Sending](sending.md#the-e-mail-dialog)). State: available since 0.1.0.
