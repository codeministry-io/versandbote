<!-- translated from docs/en/index.md sha256 5d87aa6977917ae8ebb3be9f1c10d5b35947cbd5bd6ab5bd55efdeb95c5c2d14 -->
# Dokumentation von Versandbote

[English](../en/index.md)

Versandbote ist eine Frappe-App für ERPNext 16, die jedes Dokument über einen Kanal versenden und jeden Versand festhalten soll. Sie steht vor 1.0, und ihr erster produktiver Einsatz steht noch bevor ([README](../../README.de.md)).

## Seiten

- [Architektur](architecture.md): wofür die App zuständig ist, wie sie gegliedert ist und wie sie neben den anderen Apps der Familie steht.
- [Versand](sending.md): die Regeln, die Versände, die sie hinterlassen, der E-Mail-Kanal, die gespeicherte Datei, der Status und das erneute Senden.
- [Schnittstellen](interfaces.md): worauf sich andere Apps verlassen dürfen, was Versandbote von anderen Apps liest und was es auf einer Site ändert, mit dem Stand jeder Schnittstelle.
- [Haftungsausschluss](disclaimer.md): ohne Gewähr, keine Rechts- oder Steuerberatung und die Verantwortung für jedes versendete Dokument.
- [Entwicklung](development.md): wie die Tests und Linter laufen, wie die Übersetzungen im Gleichschritt bleiben und wie eine Änderung nach `main` kommt.

## Stand

Die App lässt sich auf einer Site mit ERPNext 16 installieren und zeigt ihren Arbeitsbereich mit dem Block „Über Versandbote“. Regeln versenden Dokumente beim Buchen, beim Anlegen oder auf Anfrage per E-Mail oder über HTTP, und jeder Versand hinterlässt einen Versanddatensatz; andere Apps versenden über die Funktionen und melden Kanäle über den Hook an, die die [Schnittstellen](interfaces.md) beschreiben. Das Entfernen nimmt weg, was die App angelegt hat.
