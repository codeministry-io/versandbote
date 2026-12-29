# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to Versandbote are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- Dispatch rules (Dispatch Rule) send a document on submit or on request through a channel, and every sending leaves a Dispatch with its recipients, its text, the SHA-256 of each attachment as `sha256sum` writes it, a hash over the message, the channel's reference and a status (Waiting, Queued, Sent, Failed) that follows the channel ([Sending](docs/en/sending.md)). The built-in e-mail channel queues through Frappe's own e-mail queue with the chosen account. A rule takes its recipients from the contact of the document, a field of it or fixed addresses, and attaches a stored file from a field, all stored attachments or a print format. Sending on submit runs after the commit, so a failed e-mail never fails the submit; a rule sends a document once, also when a job runs twice or a failed dispatch is sent again; a sending waits for a stored file that is not there yet. The role Versandbote Manager keeps the rules and sends a failed dispatch again.
- Other apps send a document by a rule or through a channel with `versandbote.api.send`, send a failed dispatch again with `versandbote.api.retry`, and offer channels through the hook `versandbote_channels` ([Interfaces](docs/en/interfaces.md)).

- The Frappe app with its module, workspace, sidebar, entry on the rail of the desk and the block "About Versandbote"; removing the app takes them away.
- The page [Interfaces](docs/en/interfaces.md), the contract of what other apps may rely on (sending a document by a rule or through a channel, sending a failed dispatch again, registering a channel, the Dispatch record, dispatch targets), what Versandbote reads of other apps and what it changes on a site; each interface carries its state, and all are planned so far.
- The READMEs follow the layout of the sibling projects, with the state, how the app works together with the sibling apps, contributing and community, support, the disclaimer and the licence; the page [Disclaimer](docs/en/disclaimer.md) says what the licence's lack of warranty and liability means for every document sent.
