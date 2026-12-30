# Versandbote documentation

[Deutsch](../de/index.md)

Versandbote is a Frappe app for ERPNext 16 that is meant to send any document through a channel and to keep a record of every dispatch. It is before 1.0, and its first production use is still ahead ([README](../../README.md)).

## Pages

- [Architecture](architecture.md): what the app is responsible for, how it is divided, and how it stands beside the other apps of the family.
- [Sending](sending.md): the rules, the dispatches they leave, the e-mail channel, the stored file, the status and sending again.
- [Interfaces](interfaces.md): what other apps may rely on, what Versandbote reads of other apps and what it changes on a site, with the state of each interface.
- [Disclaimer](disclaimer.md): no warranty, no legal or tax advice, and the responsibility for every document sent.
- [Development](development.md): how to run the tests and linters, how the translations are kept in step, and how a change reaches `main`.

## State

The app installs on a site with ERPNext 16 and shows its workspace with the block "About Versandbote". Rules send documents on submit or on request through the built-in e-mail channel, and every sending leaves a Dispatch; other apps send through the functions and register channels through the hook the [Interfaces](interfaces.md) describe. Removing the app takes away what it made.
