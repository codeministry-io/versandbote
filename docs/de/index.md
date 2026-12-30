<!-- translated from docs/en/index.md sha256 a92b18c26535d479aceb592dd14454fe8e90235f95341ac80bce36f3c5b04e2a -->
# Dokumentation von Versandbote

[English](../en/index.md)

Versandbote ist eine Frappe-App für ERPNext 16, die jedes Dokument über einen Kanal versenden und jeden Versand festhalten soll. Sie steht vor 1.0, und ihr erster produktiver Einsatz steht noch bevor ([README](../../README.de.md)).

## Seiten

- [Architektur](architecture.md): wofür die App zuständig ist, wie sie gegliedert ist und wie sie neben den anderen Apps der Familie steht.
- [Schnittstellen](interfaces.md): worauf sich andere Apps verlassen dürfen, was Versandbote von anderen Apps liest und was es auf einer Site ändert, mit dem Stand jeder Schnittstelle.
- [Haftungsausschluss](disclaimer.md): ohne Gewähr, keine Rechts- oder Steuerberatung und die Verantwortung für jedes versendete Dokument.
- [Entwicklung](development.md): wie die Tests und Linter laufen, wie die Übersetzungen im Gleichschritt bleiben und wie eine Änderung nach `main` kommt.

## Stand

Die App lässt sich auf einer Site mit ERPNext 16 installieren und zeigt ihren Arbeitsbereich mit dem Block „Über Versandbote“. Das Entfernen nimmt weg, was sie angelegt hat.
