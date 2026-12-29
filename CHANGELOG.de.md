<!-- translated from CHANGELOG.md sha256 0506006f75169dd3027138f41887211b109e6d1f9554161d3d18e900d0efecfb -->
# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an Versandbote stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- Versandregeln (Dispatch Rule) versenden ein Dokument beim Buchen oder auf Anfrage über einen Kanal, und jeder Versand hinterlässt einen Versanddatensatz mit Empfängern, Text, dem SHA-256 jedes Anhangs, wie `sha256sum` ihn schreibt, einem Hash über die Nachricht, der Referenz des Kanals und einem Status (Wartet, In Warteschlange, Versendet, Fehlgeschlagen), der dem Kanal folgt ([Versand](docs/de/sending.md)). Der eingebaute E-Mail-Kanal stellt über die eigene E-Mail-Warteschlange von Frappe mit dem gewählten Konto ein. Eine Regel nimmt ihre Empfänger aus dem Kontakt des Dokuments, einem Feld davon oder festen Adressen und hängt eine gespeicherte Datei aus einem Feld, alle gespeicherten Anhänge oder ein Druckformat an. Der Versand beim Buchen läuft nach dem Festschreiben, sodass eine fehlgeschlagene E-Mail das Buchen nie fehlschlagen lässt; eine Regel versendet ein Dokument einmal, auch wenn ein Auftrag zweimal läuft oder ein fehlgeschlagener Versand erneut gesendet wird; ein Versand wartet auf eine gespeicherte Datei, die noch nicht da ist. Die Rolle Versandbote Manager pflegt die Regeln und sendet einen fehlgeschlagenen Versand erneut.
- Andere Apps versenden ein Dokument nach einer Regel oder über einen Kanal mit `versandbote.api.send`, senden einen fehlgeschlagenen Versand mit `versandbote.api.retry` erneut und bieten Kanäle über den Hook `versandbote_channels` an ([Schnittstellen](docs/de/interfaces.md)).

- Die Frappe-App mit ihrem Modul, Arbeitsbereich, ihrer Seitenleiste, dem Eintrag auf der Leiste des Desks und dem Block „Über Versandbote“; das Entfernen der App nimmt sie wieder weg.
- Die Seite [Schnittstellen](docs/de/interfaces.md), der Vertrag dessen, worauf sich andere Apps verlassen dürfen (ein Dokument nach einer Regel oder über einen Kanal versenden, einen fehlgeschlagenen Versand wiederholen, einen Kanal anmelden, der Versanddatensatz, Versandziele), was Versandbote von anderen Apps liest und was es auf einer Site ändert; jede Schnittstelle trägt ihren Stand, und bisher sind alle geplant.
- Die READMEs folgen dem Aufbau der Schwesterprojekte, mit dem Stand, dem Zusammenspiel mit den Schwester-Apps, Mitwirken und Community, Support, dem Haftungsausschluss und der Lizenz; die Seite [Haftungsausschluss](docs/de/disclaimer.md) sagt, was der Ausschluss von Gewähr und Haftung der Lizenz für jedes versendete Dokument bedeutet.
