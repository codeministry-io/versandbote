<!-- translated from docs/en/index.md sha256 37df085955fae8d703a1bbb9147900187d5463df6cfc2527a16cbc97f9170200 -->
# Dokumentation von Versandbote

[English](../en/index.md)

Versandbote ist eine Frappe-App für ERPNext 16, die jedes Dokument über einen Kanal versenden und jeden Versand festhalten soll. Sie steht vor 1.0, und ihr erster produktiver Einsatz steht noch bevor ([README](../../README.de.md)).

## Seiten

- [Architektur](architecture.md): wofür die App zuständig ist, wie sie gegliedert ist und wie sie neben den anderen Apps der Familie steht.
- [Schnittstellen](interfaces.md): worauf sich andere Apps verlassen dürfen, was Versandbote von anderen Apps liest und was es auf einer Site ändert, mit dem Stand jeder Schnittstelle.
- [Entwicklung](development.md): wie die Tests und Linter laufen, wie die Übersetzungen im Gleichschritt bleiben und wie eine Änderung nach `main` kommt.

## Stand

Die App lässt sich auf einer Site mit ERPNext 16 installieren und zeigt ihren Arbeitsbereich mit dem Block „Über Versandbote“. Das Entfernen nimmt weg, was sie angelegt hat.
