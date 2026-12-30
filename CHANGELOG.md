# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to Versandbote are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- The Frappe app with its module, workspace, sidebar, entry on the rail of the desk and the block "About Versandbote"; removing the app takes them away.
- The page [Interfaces](docs/en/interfaces.md), the contract of what other apps may rely on (sending a document by a rule or through a channel, sending a failed dispatch again, registering a channel, the Dispatch record, dispatch targets), what Versandbote reads of other apps and what it changes on a site; each interface carries its state, and all are planned so far.
- The READMEs follow the layout of the sibling projects, with the state, how the app works together with the sibling apps, contributing and community, support, the disclaimer and the licence; the page [Disclaimer](docs/en/disclaimer.md) says what the licence's lack of warranty and liability means for every document sent.
