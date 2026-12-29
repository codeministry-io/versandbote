<div align="center">

<img src="docs/bilder/versandbote-logo.svg" alt="The mark of Versandbote: a letter on its way" width="96">

# Versandbote

**Sends documents from ERPNext 16 through a channel and keeps a record of every dispatch.**

Part of [ERP-Germany](https://github.com/encircle360-oss/erp-germany), the free ERP for German companies, built on ERPNext.

[![App](https://github.com/encircle360-oss/versandbote/actions/workflows/app.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/app.yml)
[![Linters](https://github.com/encircle360-oss/versandbote/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/linters.yml)
[![Security](https://github.com/encircle360-oss/versandbote/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/security.yml)
[![License](https://img.shields.io/github/license/encircle360-oss/versandbote?label=License)](LICENSE)
[![ERPNext 16](https://img.shields.io/badge/ERPNext-16-0089FF)](https://github.com/frappe/erpnext)
[![Matrix](https://img.shields.io/badge/Matrix-Join%20Chat-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[Installation](#installation) · [Documentation](#documentation) · [Contributing](#contributing) · [Deutsch](README.de.md)

</div>

> **Status: before 1.0, first production use still ahead.** Try the app on a copy of your site first. [More on the status](#status)

Versandbote is a Frappe app for ERPNext 16. It is meant to send any document through a channel, such as an invoice by e-mail when it is submitted, and to keep a record of every dispatch. "Bote" is German for messenger or courier, and the name follows the naming of its sibling projects.

## What exists today

- A Frappe app for Frappe 16 and ERPNext 16 with its module, a workspace, an entry in the sidebar and on the rail of the desk, and the block "About Versandbote" with the installed version.

What the app is meant to become is described under [Architecture](docs/en/architecture.md).

## Status

The app is at its beginning: it installs, shows its workspace and is removed again without leaving anything behind. In the CI, it is installed on a fresh Frappe site with ERPNext 16, migrated twice, tested there and removed again.

## Requirements

- Frappe 16 and ERPNext 16
- Python 3.14

## Installation

To try it, first on a copy of a site:

```sh
bench get-app https://github.com/encircle360-oss/versandbote
bench --site <site> install-app versandbote
```

## Documentation

- [Documentation](docs/en/index.md)
- [Interfaces](docs/en/interfaces.md)
- [Development](docs/en/development.md)
- [Changelog](CHANGELOG.md)

## Contributing

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Security issues go through [SECURITY.md](SECURITY.md), not a public issue.

For questions and exchange with maintainers and users there is the Matrix room [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com).

## Licence

Versandbote is free software under the [GNU Affero General Public License v3.0 or later](LICENSE), by encircle360 GmbH and all contributors.

Introduction, operation and support: [encircle360.com](https://encircle360.com/?ref=versandbote)

## Disclaimer

Versandbote comes without any warranty, as the licence says. It is before 1.0, and its first production use is still ahead. Whoever runs it remains responsible for every document their ERPNext sends, including those the app sends.
