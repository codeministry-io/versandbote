<!-- translated from README.md sha256 4cdc28a9bc4f64ae43d55e63109fc5410d29553ae7f5c4fbd1a46686e7b01b7d -->
<div align="center">

<img src="docs/bilder/versandbote-logo.svg" alt="Das Zeichen von Versandbote: ein Brief auf dem Weg" width="96">

# Versandbote

**Versendet Dokumente aus ERPNext 16 über einen Kanal und hält jeden Versand fest.**

Teil von [ERP-Germany](https://github.com/encircle360-oss/erp-germany), dem freien ERP für deutsche Unternehmen auf Basis von ERPNext.

[![App](https://github.com/encircle360-oss/versandbote/actions/workflows/app.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/app.yml)
[![Linters](https://github.com/encircle360-oss/versandbote/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/linters.yml)
[![Security](https://github.com/encircle360-oss/versandbote/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/security.yml)
[![Lizenz](https://img.shields.io/github/license/encircle360-oss/versandbote?label=Lizenz)](LICENSE)
[![ERPNext 16](https://img.shields.io/badge/ERPNext-16-0089FF)](https://github.com/frappe/erpnext)
[![Matrix](https://img.shields.io/badge/Matrix-Zum%20Chat-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[Installation](#installation) · [Dokumentation](#dokumentation) · [Mitwirken](#mitwirken) · [English](README.md)

</div>

> **Stand: vor 1.0, der erste produktive Einsatz steht noch bevor.** Probieren Sie die App zuerst an einer Kopie Ihrer Site aus. [Mehr zum Stand](#stand)

Versandbote ist eine Frappe-App für ERPNext 16. Sie soll jedes Dokument über einen Kanal versenden, etwa eine Rechnung per E-Mail, sobald sie gebucht ist, und jeden Versand festhalten. Der Name folgt der Benennung ihrer Schwesterprojekte.

## Was es heute gibt

- Eine Frappe-App für Frappe 16 und ERPNext 16 mit ihrem Modul, einem Arbeitsbereich, einem Eintrag in der Seitenleiste und auf der Leiste des Desks und dem Block „Über Versandbote“ mit der installierten Version.

Was die App werden soll, beschreibt die [Architektur](docs/de/architecture.md).

## Stand

Die App steht am Anfang: Sie lässt sich installieren, zeigt ihren Arbeitsbereich und wird wieder entfernt, ohne etwas zurückzulassen. In der CI wird sie auf einer frischen Frappe-Site mit ERPNext 16 installiert, zweimal migriert, dort getestet und wieder entfernt.

## Voraussetzungen

- Frappe 16 und ERPNext 16
- Python 3.14

## Installation

Zum Ausprobieren, zuerst an einer Kopie einer Site:

```sh
bench get-app https://github.com/encircle360-oss/versandbote
bench --site <site> install-app versandbote
```

## Dokumentation

- [Dokumentation](docs/de/index.md)
- [Schnittstellen](docs/de/interfaces.md)
- [Entwicklung](docs/de/development.md)
- [Änderungen](CHANGELOG.de.md)

## Mitwirken

Issues und Pull Requests sind willkommen; siehe [CONTRIBUTING.md](CONTRIBUTING.md). Sicherheitslücken bitte über [SECURITY.md](SECURITY.md) melden, nicht als öffentliches Issue.

Für Fragen und Austausch mit Maintainern und Nutzern gibt es den Matrix-Raum [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com).

## Lizenz

Versandbote ist freie Software unter der [GNU Affero General Public License v3.0 oder später](LICENSE), von der encircle360 GmbH und allen Mitwirkenden.

Einführung, Betrieb und Unterstützung: [encircle360.com](https://encircle360.com/?ref=versandbote)

## Haftungsausschluss

Versandbote kommt ohne jede Gewähr, wie die Lizenz sagt. Sie steht vor 1.0, und ihr erster produktiver Einsatz steht noch bevor. Wer sie betreibt, bleibt für jedes Dokument verantwortlich, das sein ERPNext versendet, auch für die, die die App versendet.
