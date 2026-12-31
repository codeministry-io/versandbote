<div align="center">

<img src="docs/bilder/versandbote-logo.svg" alt="The mark of Versandbote: a letter on its way" width="96">

# Versandbote

**Sends documents from ERPNext 16 through a channel and keeps a record of every dispatch.**

Part of [ERP-Germany](https://github.com/encircle360-oss/erp-germany), the free ERP for German companies, built on ERPNext.

[![App](https://github.com/encircle360-oss/versandbote/actions/workflows/app.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/app.yml)
[![Linters](https://github.com/encircle360-oss/versandbote/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/linters.yml)
[![Security](https://github.com/encircle360-oss/versandbote/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/security.yml)
[![Release](https://img.shields.io/github/v/release/encircle360-oss/versandbote?label=Release&color=blue)](https://github.com/encircle360-oss/versandbote/releases/latest)
[![Last commit](https://img.shields.io/github/last-commit/encircle360-oss/versandbote?label=Last%20commit)](https://github.com/encircle360-oss/versandbote/commits/main)
[![License](https://img.shields.io/github/license/encircle360-oss/versandbote?label=License)](LICENSE)
[![ERPNext 16](https://img.shields.io/badge/ERPNext-16-0089FF)](https://github.com/frappe/erpnext)
[![Matrix](https://img.shields.io/badge/Matrix-Join%20Chat-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[State](#state) · [Installation](#installation) · [Documentation](#documentation) · [Community](#contributing-and-community) · [Deutsch](README.de.md)

</div>

> **Status: in development, not yet fit for use.** Rules send documents by e-mail and record every dispatch; nothing of it has been in productive use. What exists is listed under [State](#state).

## What Versandbote does

Versandbote is meant to send any document of ERPNext through a channel and to keep a record of every dispatch. A rule says which document is sent when, to whom, from which e-mail account, with which text and with which attachment; every sending leaves a record with its recipient, its time, its status and a hash of what was sent. The first channel is e-mail through ERPNext's own e-mail queue and accounts. Above all, an invoice is meant to go out when it is submitted with exactly the PDF that was stored on it at submit, the PDF/A-3 with the embedded e-invoice, never with a fresh print that lacks it. Later channels, such as a letter by post through a provider, are meant to follow on the same model.

"Bote" is German for messenger or courier, and the name follows the naming of its sibling projects.

## State

**Status: in development, not yet fit for use.** Version 0.1.0 is not released yet. Rules (Dispatch Rule) send a document when it is submitted or on request, through the built-in e-mail channel with Frappe's e-mail queue and the chosen account, to the contact of the document, to a field of it or to fixed addresses, with a stored file, all stored attachments or a print format, and with subject and text from an ERPNext e-mail template; every sending leaves a Dispatch with each recipient, its text, the hash of each attachment, every attempt and a status that follows the queue, readable only by whoever may read the document. A submit never fails because of a sending, a rule sends a document once, every hand-over checks the rule and the document again, a failed sending is sent again by hand to the recipients that failed, and a sending waits for a stored file that is not there yet ([Sending](docs/en/sending.md)). The preset "Invoice by E-Mail on Submit" sets this up for invoices with the hybrid PDF stored at submit, which must carry its embedded e-invoice, with an e-mail template whose wording of payment fits the invoice; the e-mail dialog sends the stored file instead of a new print where a rule says so, and the form of a document offers Send by Rule. The preset "Dunning by E-Mail on Request" sends a Dunning with its print when a person or the receivables app Forderungsbote asks for it. Other apps send through `versandbote.api.send` and register channels through a hook; the HTTP channel hands a stored file or a webhook to a service, and a further channel sends mail to an address kept encrypted ([Sending](docs/en/sending.md#the-http-channel)); a channel that hands documents to a service keeps its endpoint, its kind of authentication and its encrypted secret in a Dispatch Target ([Interfaces](docs/en/interfaces.md)). In the CI the app is installed on a fresh site, migrated twice, tested there and removed again.

## Requirements

- Frappe and ERPNext from version 16. Only the current major version is supported.
- Python 3.14.

## Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/encircle360-oss/versandbote
bench --site <site> install-app versandbote
```

Afterwards "Versandbote" is on the rail of ERPNext; the entry opens its workspace.

## Working together

Versandbote requires only ERPNext and imports no other app; it is meant to work with the apps of the family through the [interfaces](docs/en/interfaces.md) it documents:

- **[Briefbote](https://github.com/encircle360-oss/briefbote)** renders the business documents; Versandbote sends them as they are stored or printed.
- **[Forderungsbote](https://github.com/encircle360-oss/forderungsbote)** runs the claim after the invoice; Versandbote is meant to read its declaration of the modes of payment collected by SEPA direct debit, to word an invoice e-mail for direct debit or for transfer, and to send its reminders through a channel.
- **[Automatisierungsbote](https://github.com/encircle360-oss/automatisierungsbote)** decides by rules; its actions are meant to send through Versandbote and find the record of each sending.
- **[ERP-Germany](https://github.com/encircle360-oss/erp-germany)** is the ready container image with ERPNext 16 and the German apps of the family.
- **E-invoice:** the hybrid PDF with the embedded e-invoice is made by apps such as eu_einvoice and pdf_on_submit, which store it on the invoice at submit; Versandbote is meant to send exactly that file.

## Documentation

- [Documentation](docs/en/index.md): the overview of every page
- [Architecture](docs/en/architecture.md): responsibility, place in the family and parts of the app
- [Sending](docs/en/sending.md): rules, dispatches, the e-mail channel, status and sending again
- [Interfaces](docs/en/interfaces.md): what other apps may rely on, what Versandbote reads and what it changes on a site
- [Development](docs/en/development.md): set-up, tests, linters and translations
- [Disclaimer](docs/en/disclaimer.md): no warranty, no legal or tax advice, responsibility for every document sent
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md), [Notes for coding agents](AGENTS.md), [Security](SECURITY.md)

## Contributing and community

### Contributions are welcome

Versandbote lives from people with different documents, channels and ways of working taking part. You can

- **become a maintainer**, for a channel or the whole project,
- **open pull requests** for fixes, channels and documentation,
- **test**, especially with other mail set-ups and documents than ours,
- **improve the documentation**,
- **report problems** or propose features.

### How it works

1. Fork the repository and create a branch
2. Write the change with its tests (test first, see [Contributing](CONTRIBUTING.md))
3. Check locally: `pre-commit run --all-files` and `pytest --cov`
4. Open a pull request with a short description
5. Go through the review together until it fits

### Becoming a maintainer

Whoever wants to take on lasting responsibility shows it most easily through pull requests and help in issues and discussions, and then writes to **oss@encircle360.com**.

Who uses the projects is listed at ERP-Germany under [Used by](https://github.com/encircle360-oss/erp-germany/blob/main/ADOPTERS.md).

## Support and professional services

### Community support

- **Matrix:** [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com) for direct exchange with maintainers and users
- **Issues:** [problems and wishes for Versandbote](https://github.com/encircle360-oss/versandbote/issues)
- **Discussions:** [questions and exchange](https://github.com/encircle360-oss/versandbote/discussions)
- **Problems in ERPNext or Frappe themselves** please report to the respective project: [frappe/erpnext](https://github.com/frappe/erpnext/issues), [frappe/frappe](https://github.com/frappe/frappe/issues)

### Professional support

For introduction, operation, training or the set-up of your sending: **hello@encircle360.com**

## Disclaimer

Versandbote is provided without any warranty and, as far as the law allows, without liability (sections 15 and 16 of the [licence](LICENSE)). Versandbote is software, not legal or tax advice. Whoever runs it remains responsible for every document sent, its recipient and its content, and for the proof of its delivery. Versandbote is before 1.0 and not yet in productive use. What this means in detail is in the [Disclaimer](docs/en/disclaimer.md).

Versandbote is not an offer of Frappe Technologies Pvt. Ltd. ERPNext is a trademark of Frappe Technologies Pvt. Ltd. Versandbote is not affiliated with it.

## Licence

Versandbote is free software under the [GNU Affero General Public License v3.0 or later](LICENSE) (AGPL-3.0-or-later), by encircle360 GmbH and all contributors. It is compatible with the GPL-3.0 of ERPNext.

Introduction, operation and support: [encircle360.com](https://encircle360.com/?ref=versandbote)
