<!-- translated from docs/en/architecture.md sha256 5d8b7c2ca81f467e173c13ff4d062c762c09e528d33a3c90a3840c1247537e10 -->
# Architektur

[English](../en/architecture.md)

## Zuständigkeit

Versandbote versendet Dokumente von ERPNext über einen Kanal und hält jeden Versand fest. Der erste Kanal ist E-Mail über die eigene E-Mail-Warteschlange und die E-Mail-Konten von ERPNext; spätere Kanäle wie ein Brief über einen Anbieter oder eine Übergabe über HTTP sollen als weitere Kanäle desselben Modells kommen. Versandbote erzeugt selbst nichts: Ein Dokument wird so versendet, wie es gespeichert ist, oder so, wie ERPNext es druckt.

## Platz in der Familie

Versandbote setzt nur ERPNext voraus. Die App importiert keine andere App der Familie; wo sie Daten einer anderen App nutzt, liest sie sie beim Namen, wenn diese App installiert ist, und jede solche Schnittstelle steht in ihrer Dokumentation. Andere Apps nutzen Versandbote nur über die Schnittstellen, die sie dokumentiert ([Schnittstellen](interfaces.md)).

## Teile

- `versandbote/hooks.py`: was die App bei Frappe anmeldet.
- `versandbote/versandbote/`: das Modul mit Arbeitsbereich und Seitenleiste.
- `versandbote/dock/`: der Eintrag auf der Leiste des Desks.
- `versandbote/about.py` und `versandbote/about_block.py`: der Block „Über Versandbote“ (der erste ohne Frappe, zu 100 % abgedeckt).
- `versandbote/install.py`: was das Entfernen der App über ihr Modul hinaus wegnimmt.
- `versandbote/translations/de.csv`: die deutschen Texte der Oberfläche.
- `versandbote/tests/`: die Tests ohne Bench und die Tests auf einer Site.
