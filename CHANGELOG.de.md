<!-- translated from CHANGELOG.md sha256 1b159c845451824dce26aef23128b0c67c91437406dd9db3c636aa5a1a7f0f68 -->
# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an Versandbote stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- Die Frappe-App mit ihrem Modul, Arbeitsbereich, ihrer Seitenleiste, dem Eintrag auf der Leiste des Desks und dem Block „Über Versandbote“; das Entfernen der App nimmt sie wieder weg.
- Die Seite [Schnittstellen](docs/de/interfaces.md), der Vertrag dessen, worauf sich andere Apps verlassen dürfen (ein Dokument nach einer Regel oder über einen Kanal versenden, einen fehlgeschlagenen Versand wiederholen, einen Kanal anmelden, der Versanddatensatz, Versandziele), was Versandbote von anderen Apps liest und was es auf einer Site ändert; jede Schnittstelle trägt ihren Stand, und bisher sind alle geplant.
