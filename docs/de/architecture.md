<!-- translated from docs/en/architecture.md sha256 4d6bbb19ed428746a11b5258f40668262908e2acdfe80482c757577024377acb -->
# Architektur

[English](../en/architecture.md)

## Zuständigkeit

Versandbote versendet Dokumente von ERPNext über einen Kanal und hält jeden Versand fest. Seine Kanäle sind E-Mail über die eigene E-Mail-Warteschlange und die E-Mail-Konten von ERPNext, eine Anfrage über HTTP an einen Dienst und eine E-Mail an eine verschlüsselt aufbewahrte Adresse; spätere Kanäle wie ein Brief über einen Anbieter sollen als weitere Kanäle desselben Modells kommen. Versandbote erzeugt selbst kein Dokument: Es wird so versendet, wie es gespeichert ist, oder so, wie ERPNext es druckt; nur ein gespeichertes Foto kommt auf eine PDF-Seite, wo die Regel es sagt.

## Platz in der Familie

Versandbote setzt nur ERPNext voraus. Die App importiert keine andere App der Familie; wo sie Daten einer anderen App nutzt, liest sie sie beim Namen, wenn diese App installiert ist, und jede solche Schnittstelle steht in ihrer Dokumentation. Andere Apps nutzen Versandbote nur über die Schnittstellen, die sie dokumentiert ([Schnittstellen](interfaces.md)).

## Teile

- `versandbote/hooks.py`: was die App bei Frappe anmeldet.
- `versandbote/versandbote/`: das Modul mit Arbeitsbereich und Seitenleiste.
- `versandbote/dock/`: der Eintrag auf der Leiste des Desks.
- `versandbote/about.py` und `versandbote/about_block.py`: der Block „Über Versandbote“ (der erste ohne Frappe, zu 100 % abgedeckt).
- `versandbote/core/`: was eine Regel und ein Versand bedeuten, ohne Frappe und zu 100 % abgedeckt: Adressen, die Hashes dessen, was versendet wurde, und der Regelschlüssel, der Status und die Probleme einer Regel.
- `versandbote/channels/`: der Vertrag eines Kanals (`contract.py`, ohne Frappe), das Verzeichnis, das den Hook `versandbote_channels` liest (`registry.py`), und die eingebauten Kanäle: E-Mail (`email.py`), HTTP (`http.py`) und E-Mail an eine geheime Adresse (`secret_email.py`).
- `versandbote/dispatching.py`: der Hook beim Buchen, der Auftrag, der einen Versand seinem Kanal übergibt, der Hook bei einer neuen Datei und der Durchlauf.
- `versandbote/api.py`: die Funktionen, die andere Apps aufrufen ([Schnittstellen](interfaces.md)); `versandbote/desk.py`: die Methoden, die der Desk aufruft.
- `versandbote/versandbote/doctype/`: Versandregel und ihre Untertabellen Versandregel-Vorlage, Versandregel-Anhang verknüpfter Dokumente und Feld der Versandregel, Versand und seine Untertabellen Versandempfänger, Versandanhang und Versandversuch, und Versandziel.
- `versandbote/core/texts.py`: das Erzeugen von Betreff und Text in einer Sandbox, die jeden Wert maskiert (ohne Frappe).
- `versandbote/core/http.py` und `core/smtp.py`: eine Anfrage und eine E-Mail, und was ihr Ende darüber sagt, ob das Dokument ankam; `core/filetypes.py` und `core/photos.py`: der Typ einer Datei nach ihrem Inhalt und ein Foto als PDF-Seite (alle ohne Frappe); `versandbote/files.py`: die unveränderten Bytes einer gespeicherten Datei.
- `versandbote/permissions.py`: wer einen Versand lesen darf.
- `versandbote/core/targets.py`: was ein Versandziel halten darf, die Grenze seiner Basis-URL und das Maskieren von Geheimnissen (ohne Frappe).
- `versandbote/presets.py` mit `versandbote/core/presets.py` (Texte und Werte, ohne Frappe): das Laden einer Vorlage; `versandbote/core/wording.py`, `core/einvoice.py` und `core/waiting.py`: die Formulierung der Zahlung, die eingebettete E-Rechnung eines PDF und wie lange ein Versand wartet (ohne Frappe).
- `versandbote/dialog.py`: die Hülle um die Methode des E-Mail-Dialogs; `versandbote/public/js/versandbote.js`: Nach Regel senden und der Hinweis im Formular eines Dokuments.
- `versandbote/messages.py`: jede Meldung des Servers (ohne Frappe).
- `versandbote/install.py`: die Rolle Versandbote Manager und was das Entfernen der App über ihr Modul hinaus wegnimmt.
- `versandbote/translations/de.csv`: die deutschen Texte der Oberfläche.
- `versandbote/tests/`: die Tests ohne Bench und die Tests auf einer Site.
