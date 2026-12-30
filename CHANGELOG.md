# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to Versandbote are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- Dispatch rules (Dispatch Rule) send a document on submit or on request through a channel, and every sending leaves a Dispatch ([Sending](docs/en/sending.md)). A rule takes its recipients (To, CC, BCC) from the contact of the document, a field of it or fixed addresses, attaches a stored file from a field, all stored attachments or a print format, and takes subject and text from an ERPNext e-mail template in HTML mode, rendered so that every value is escaped and an empty or missing value stops the sending; a Versandbote Manager keeps the rules, and only a System Manager writes the expert condition, which reads a copy of the document's values. The built-in e-mail channel records a Communication on the document and queues through Frappe's own e-mail queue with the chosen account and sender name. A Dispatch keeps each recipient with its status, each attachment with its SHA-256 and size, subject and text as handed over, a hash over the message and every attempt; its status (Waiting, Queued, Sent, Failed, Unknown, Not Sent) follows the queue. Sending on submit runs after the commit, so a failed e-mail never fails the submit; a rule sends a document once, also when two workers or two people act at once; every hand-over checks the rule and the document again; sending a failed dispatch again goes only to the recipients that failed; a document is sent again on request only with a reason. A dispatch is readable only by whoever may read its document, and removing the app is refused while dispatches exist.
- Other apps send a document by a rule or through a channel with `versandbote.api.send`, send a failed dispatch again with `versandbote.api.retry`, send a document again on request with `versandbote.api.send_again`, and offer channels through the hook `versandbote_channels` ([Interfaces](docs/en/interfaces.md)).

- The Frappe app with its module, workspace, sidebar, entry on the rail of the desk and the block "About Versandbote"; removing the app takes them away.
- The page [Interfaces](docs/en/interfaces.md), the contract of what other apps may rely on (sending a document by a rule or through a channel, sending a failed dispatch again, registering a channel, the Dispatch record, dispatch targets), what Versandbote reads of other apps and what it changes on a site; each interface carries its state, and all are planned so far.
- The READMEs follow the layout of the sibling projects, with the state, how the app works together with the sibling apps, contributing and community, support, the disclaimer and the licence; the page [Disclaimer](docs/en/disclaimer.md) says what the licence's lack of warranty and liability means for every document sent.
