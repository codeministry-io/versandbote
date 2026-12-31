<!-- translated from README.md sha256 eb4ef0fc8e0053f291ba73fc68aed4d6f6ef8a29c3651a72eeaec7d966077a0d -->
<div align="center">

<img src="docs/bilder/versandbote-logo.svg" alt="Das Zeichen von Versandbote: ein Brief auf dem Weg" width="96">

# Versandbote

**Versendet Dokumente aus ERPNext 16 über einen Kanal und hält jeden Versand fest.**

Bestandteil von [ERP-Germany](https://github.com/encircle360-oss/erp-germany), dem freien ERP für deutsche Unternehmen auf Basis von ERPNext.

[![App](https://github.com/encircle360-oss/versandbote/actions/workflows/app.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/app.yml)
[![Linters](https://github.com/encircle360-oss/versandbote/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/linters.yml)
[![Security](https://github.com/encircle360-oss/versandbote/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/versandbote/actions/workflows/security.yml)
[![Release](https://img.shields.io/github/v/release/encircle360-oss/versandbote?label=Release&color=blue)](https://github.com/encircle360-oss/versandbote/releases/latest)
[![Letzter Commit](https://img.shields.io/github/last-commit/encircle360-oss/versandbote?label=Letzter%20Commit)](https://github.com/encircle360-oss/versandbote/commits/main)
[![Lizenz](https://img.shields.io/github/license/encircle360-oss/versandbote?label=Lizenz)](LICENSE)
[![ERPNext 16](https://img.shields.io/badge/ERPNext-16-0089FF)](https://github.com/frappe/erpnext)
[![Matrix](https://img.shields.io/badge/Matrix-Chat%20beitreten-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[Stand](#stand) · [Installation](#installation) · [Dokumentation](#dokumentation) · [Community](#mitwirken-und-community) · [English](README.md)

</div>

> **Status: in Entwicklung, noch nicht einsatzfähig.** Regeln versenden Dokumente per E-Mail und halten jeden Versand fest; nichts davon war bisher produktiv im Einsatz. Was es schon gibt, steht unter [Stand](#stand).

## Was Versandbote macht

Versandbote soll jedes Dokument von ERPNext über einen Kanal versenden und jeden Versand festhalten. Eine Regel sagt, welches Dokument wann an wen, von welchem E-Mail-Konto, mit welchem Text und mit welchem Anhang versendet wird; jeder Versand hinterlässt einen Datensatz mit Empfänger, Zeitpunkt, Status und einem Hash dessen, was versendet wurde. Der erste Kanal ist E-Mail über die eigene E-Mail-Warteschlange und die Konten von ERPNext. Vor allem soll eine Rechnung beim Buchen mit genau dem PDF hinausgehen, das beim Buchen an ihr gespeichert wurde, dem PDF/A-3 mit der eingebetteten E-Rechnung, nie mit einem frischen Ausdruck, dem sie fehlt. Spätere Kanäle wie ein Brief per Post über einen Anbieter sollen nach demselben Modell folgen.

Der Name folgt der Benennung ihrer Schwesterprojekte.

## Stand

**Status: in Entwicklung, noch nicht einsatzfähig.** Version 0.1.0 ist noch nicht veröffentlicht. Versandregeln versenden ein Dokument beim Buchen oder auf Anfrage über den eingebauten E-Mail-Kanal mit der E-Mail-Warteschlange von Frappe und dem gewählten Konto, an den Kontakt des Dokuments, an ein Feld davon oder an feste Adressen, mit einer gespeicherten Datei, allen gespeicherten Anhängen oder einem Druckformat und mit Betreff und Text aus einer E-Mail-Vorlage von ERPNext; jeder Versand hinterlässt einen Versanddatensatz mit jedem Empfänger, dem Text, dem Hash jedes Anhangs, jedem Versuch und einem Status, der der Warteschlange folgt, lesbar nur für den, der das Dokument lesen darf. Das Buchen schlägt nie wegen eines Versands fehl, eine Regel versendet ein Dokument einmal, jede Übergabe prüft Regel und Dokument erneut, ein fehlgeschlagener Versand wird von Hand an die fehlgeschlagenen Empfänger erneut gesendet, und ein Versand wartet auf eine gespeicherte Datei, die noch nicht da ist ([Versand](docs/de/sending.md)). Die Vorlage „Rechnung per E-Mail beim Buchen“ richtet das für Rechnungen mit dem beim Buchen gespeicherten hybriden PDF ein, das seine eingebettete E-Rechnung tragen muss, mit einer E-Mail-Vorlage, deren Formulierung der Zahlung zur Rechnung passt; der E-Mail-Dialog sendet die gespeicherte Datei statt eines neuen Ausdrucks, wo eine Regel es sagt, und das Formular eines Dokuments bietet Nach Regel senden an. Die Vorlage „Mahnung per E-Mail auf Anfrage“ versendet eine Mahnung mit ihrem Ausdruck, wenn eine Person oder die Forderungs-App Forderungsbote darum bittet. Andere Apps versenden über `versandbote.api.send` und melden Kanäle über einen Hook an; der HTTP-Kanal übergibt eine gespeicherte Datei oder einen Webhook an einen Dienst, und ein weiterer Kanal sendet E-Mail an eine verschlüsselt aufbewahrte Adresse ([Versand](docs/de/sending.md#der-http-kanal)); ein Kanal, der Dokumente an einen Dienst übergibt, hält seinen Endpunkt, seine Art der Authentifizierung und sein verschlüsseltes Geheimnis in einem Versandziel ([Schnittstellen](docs/de/interfaces.md)). In der CI wird die App auf einer frischen Site installiert, zweimal migriert, dort getestet und wieder entfernt.

## Voraussetzungen

- Frappe und ERPNext ab Version 16. Unterstützt wird nur die jeweils aktuelle Hauptversion.
- Python 3.14.

## Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/encircle360-oss/versandbote
bench --site <site> install-app versandbote
```

Danach steht in der Leiste von ERPNext „Versandbote“; der Eintrag öffnet ihren Arbeitsbereich.

## Zusammenspiel

Versandbote setzt nur ERPNext voraus und importiert keine andere App; mit den Apps der Familie soll es über die [Schnittstellen](docs/de/interfaces.md) zusammenarbeiten, die es dokumentiert:

- **[Briefbote](https://github.com/encircle360-oss/briefbote)** gestaltet die Geschäftsdokumente; Versandbote versendet sie, wie sie gespeichert oder gedruckt sind.
- **[Forderungsbote](https://github.com/encircle360-oss/forderungsbote)** führt die Forderung nach der Rechnung; Versandbote soll seine Angabe der Zahlungsweisen lesen, die per SEPA-Lastschrift eingezogen werden, um eine Rechnungs-E-Mail für Lastschrift oder Überweisung zu formulieren, und seine Mahnungen über einen Kanal versenden.
- **[Automatisierungsbote](https://github.com/encircle360-oss/automatisierungsbote)** entscheidet nach Regeln; seine Aktionen sollen über Versandbote versenden und den Datensatz jedes Versands finden.
- **[ERP-Germany](https://github.com/encircle360-oss/erp-germany)** ist das fertige Container-Image mit ERPNext 16 und den deutschen Apps der Familie.
- **E-Rechnung:** Das hybride PDF mit der eingebetteten E-Rechnung erzeugen Apps wie eu_einvoice und pdf_on_submit, die es beim Buchen an der Rechnung speichern; Versandbote soll genau diese Datei versenden.

## Dokumentation

- [Dokumentation](docs/de/index.md): die Übersicht aller Seiten
- [Architektur](docs/de/architecture.md): Zuständigkeit, Platz in der Familie und Teile der App
- [Versand](docs/de/sending.md): Regeln, Versände, der E-Mail-Kanal, Status und erneutes Senden
- [Schnittstellen](docs/de/interfaces.md): worauf sich andere Apps verlassen dürfen, was Versandbote liest und was es auf einer Site ändert
- [Entwicklung](docs/de/development.md): Einrichtung, Tests, Linter und Übersetzungen
- [Haftungsausschluss](docs/de/disclaimer.md): ohne Gewähr, keine Rechts- oder Steuerberatung, Verantwortung für jedes versendete Dokument
- [Änderungen](CHANGELOG.de.md)
- [Mitwirken](CONTRIBUTING.md), [Hinweise für Coding-Agenten](AGENTS.md), [Sicherheit](SECURITY.md)

## Mitwirken und Community

### Beiträge sind willkommen

Versandbote lebt davon, dass Menschen mit unterschiedlichen Dokumenten, Kanälen und Arbeitsweisen mitmachen. Du kannst

- **Maintainer werden**, für einen Kanal oder das ganze Projekt,
- **Pull Requests** für Fehlerbehebungen, Kanäle und Dokumentation stellen,
- **testen**, besonders mit anderen E-Mail-Einrichtungen und Dokumenten als unseren,
- **die Dokumentation** verbessern,
- **Fehler melden** oder Funktionen vorschlagen.

### So geht es

1. Repository forken und einen Branch anlegen
2. Änderung samt Tests schreiben (Test zuerst, siehe [Mitwirken](CONTRIBUTING.md))
3. Lokal prüfen: `pre-commit run --all-files` und `pytest --cov`
4. Pull Request mit kurzer Beschreibung stellen
5. Review gemeinsam durchgehen, bis es passt

### Maintainer werden

Wer dauerhaft Verantwortung übernehmen möchte, zeigt das am einfachsten durch Pull Requests und Hilfe in Issues und Discussions und schreibt dann an **oss@encircle360.com**.

Wer die Projekte einsetzt, steht bei ERP-Germany unter [Im Einsatz bei](https://github.com/encircle360-oss/erp-germany/blob/main/ADOPTERS.md).

## Support und professionelle Dienstleistungen

### Community-Support

- **Matrix:** [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com) für den direkten Austausch mit Maintainern und Nutzern
- **Issues:** [Fehler und Wünsche zu Versandbote](https://github.com/encircle360-oss/versandbote/issues)
- **Discussions:** [Fragen und Austausch](https://github.com/encircle360-oss/versandbote/discussions)
- **Fehler in ERPNext oder Frappe selbst** bitte beim jeweiligen Projekt melden: [frappe/erpnext](https://github.com/frappe/erpnext/issues), [frappe/frappe](https://github.com/frappe/frappe/issues)

### Professioneller Support

Für Einführung, Betrieb, Schulung oder die Einrichtung deines Versands: **hello@encircle360.com**

## Haftungsausschluss

Versandbote wird ohne jede Gewährleistung und, soweit das Gesetz es erlaubt, ohne Haftung bereitgestellt (Abschnitte 15 und 16 der [Lizenz](LICENSE)). Versandbote ist Software, keine Rechts- oder Steuerberatung. Wer sie betreibt, bleibt für jedes versendete Dokument, seinen Empfänger und seinen Inhalt verantwortlich und für den Nachweis seines Zugangs. Versandbote steht vor 1.0 und ist noch nicht produktiv im Einsatz. Was das im Einzelnen heißt, steht im [Haftungsausschluss](docs/de/disclaimer.md).

Versandbote ist kein Angebot der Frappe Technologies Pvt. Ltd. ERPNext ist eine Marke der Frappe Technologies Pvt. Ltd. Versandbote steht mit ihr nicht in Verbindung.

## Lizenz

Versandbote ist freie Software unter der [GNU Affero General Public License v3.0 oder später](LICENSE) (AGPL-3.0-or-later), von der encircle360 GmbH und allen Mitwirkenden. Sie ist mit der GPL-3.0 von ERPNext kompatibel.

Einführung, Betrieb und Unterstützung: [encircle360.com](https://encircle360.com/?ref=versandbote)
