<!-- translated from docs/en/sending.md sha256 f68de09bce7ac01a46a855a9b966b4805ba97284527ea5a3b637403f2717c65b -->
# Versand

[English](../en/sending.md)

Diese Seite beschreibt, wie Versandbote ein Dokument versendet: die Regeln, die Versände, die sie hinterlassen, den E-Mail-Kanal und was geschieht, wenn etwas schiefgeht.

## Rollen

- **Versandbote Manager** und **System Manager** pflegen die Regeln und senden einen fehlgeschlagenen Versand erneut.
- **Accounts Manager** liest die Regeln; **Accounts Manager**, **Accounts User** und **Auditor** lesen die Versände.
- Niemand schreibt oder löscht einen Versand; nur Versandbote schreibt ihn.

## Eine Regel

Eine **Versandregel** (Dispatch Rule) sagt, welche Dokumente eines Typs wann, über welchen Kanal, an wen und womit versendet werden. Ihre Felder:

| Feld | Bedeutung |
|---|---|
| Titel | der Name, den Listen und Formulare zeigen |
| Dokumenttyp | der DocType, den die Regel versendet, etwa Ausgangsrechnung |
| Ereignis | **Buchen**: versendet, sobald das Dokument gebucht ist; **Von Hand**: versendet nur, wenn eine Person oder eine andere App es verlangt |
| Deaktiviert | eine deaktivierte Regel versendet nichts |
| Unternehmen | nur Dokumente dieses Unternehmens; leer: jedes Unternehmen |
| Bedingung | ein Python-Ausdruck über `doc`, etwa `not doc.is_return`; leer: jedes Dokument |
| Kanal | wie das Dokument versendet wird; heute der eingebaute Kanal E-Mail |
| Empfänger aus | **Kontakt des Dokuments** (bei E-Mail: seine Kontakt-E-Mail, sonst die E-Mail seiner Kontaktperson), **Feld des Dokuments** (ein Textfeld des Dokuments) oder **Feste Adressen** |
| BCC | Adressen, die eine Blindkopie erhalten |
| Absenderkonto | das ausgehende E-Mail-Konto, das versendet |
| E-Mail-Vorlage | Betreff und Text; sie verwenden die Felder des Dokuments wie `{{ name }}` und `{{ customer_name }}` und das Dokument selbst als `{{ doc.grand_total }}` |
| Anhang | **Gespeicherte Datei aus Feld**: die Datei, die in einem Anhangfeld des Dokuments gespeichert ist, nie ein neuer Ausdruck; **Alle gespeicherten Anhänge**: jede Datei, die am Dokument hängt; **Druckformat**: ein PDF des Dokuments in einem Druckformat; **Keiner** |

Mehrere Regeln dürfen denselben Dokumenttyp beim selben Ereignis versenden, jede mit ihrer Bedingung. Das Speichern lehnt eine Regel ab, die nicht versenden könnte: das Ereignis Buchen bei einem DocType, der sich nicht buchen lässt, eine Bedingung, die kein Python-Ausdruck ist, einen Kanal, den keine App anbietet, ein Empfängerfeld, das keinen Text enthält, einen festen Empfänger oder eine BCC-Adresse, die keine E-Mail-Adresse ist, eine E-Mail-Regel ohne Konto oder Vorlage, ein Anhangfeld, das kein Anhangfeld ist, oder ein fehlendes Druckformat.

## Wenn ein Dokument gebucht wird

1. Das Buchen hält für jede aktive Regel des Dokumenttyps mit dem Ereignis Buchen, deren Unternehmen und Bedingung gelten, einen **Versand** mit dem Status Wartet fest und plant seinen Versand für nach dem Festschreiben. Eine Regel, deren Bedingung sich nicht auswerten lässt, steht im Fehlerprotokoll unter dem Titel Versandbote; das Buchen geht weiter.
2. Nach dem Festschreiben übergibt ein Hintergrundauftrag den Versand seinem Kanal. Der E-Mail-Kanal stellt die Nachricht mit dem Konto der Regel in die E-Mail-Warteschlange von Frappe; Frappe versendet sie, wiederholt sie und wendet die eigenen Einstellungen der Site zu Fußzeile, Signatur, Nachverfolgung und Abmeldung an.
3. Der Versand hält die Empfänger fest, Betreff und Text, wie sie versendet wurden, den SHA-256 jedes Anhangs, einen Hash über die ganze Nachricht, den Eintrag der E-Mail-Warteschlange und den Zeitpunkt, und erhält den Status In Warteschlange.

Eine Regel versendet ein Dokument **einmal**: Der Versand trägt einen Schlüssel, der für Regel und Dokument eindeutig ist, sodass ein zweiter Auftrag, ein zweites Ereignis oder die Anfrage einer anderen App den vorhandenen Versand findet und nichts erneut versendet.

## Die gespeicherte Datei

Hängt eine Regel eine **Gespeicherte Datei aus Feld** an und ist das Feld nach dem Buchen noch leer, etwa weil das PDF im Hintergrund entsteht, bleibt der Versand im Status Wartet. Er wird versendet, sobald eine Datei an dieses Dokument angehängt wird, und der Durchlauf alle fünf Minuten versucht jeden wartenden Versand erneut. Ein Versand, der dauerhaft wartet, zeigt, dass die Datei nie angekommen ist.

## Status

| Status | Bedeutung |
|---|---|
| Wartet | festgehalten, dem Kanal noch nicht übergeben, oder wartet auf seine gespeicherte Datei |
| In Warteschlange | dem Kanal übergeben, der ihn noch nicht als versendet gemeldet hat |
| Versendet | der Kanal hat ihn als versendet gemeldet; bei E-Mail hat die E-Mail-Warteschlange von Frappe ihn versendet |
| Fehlgeschlagen | er ließ sich nicht übergeben, oder der Kanal hat einen Fehler gemeldet; das Feld Fehler sagt, warum |

Der Durchlauf alle fünf Minuten verfolgt die Einträge der E-Mail-Warteschlange: Sent macht den Versand Versendet, und Error nach den eigenen Wiederholungen von Frappe macht ihn Fehlgeschlagen, mit der letzten Zeile des Fehlers. Ein Eintrag der Warteschlange, den es nicht mehr gibt, lässt den Versand fehlschlagen.

## Erneut senden

Ein fehlgeschlagener Versand lässt das Buchen nie fehlschlagen; der Versand wird als Fehlgeschlagen mit dem Grund festgehalten, etwa ein Dokument ohne Empfänger oder ein Konto, das nicht versendet. Ist die Ursache behoben, übergibt **Erneut senden** am Versand denselben Versand erneut seinem Kanal, neu zusammengestellt aus der Regel und dem Dokument, wie sie jetzt sind. Nur ein fehlgeschlagener Versand lässt sich erneut senden, sodass ein Dokument weiterhin einmal nach seiner Regel versendet wird.

## Was ein Versand belegt

Die Anhänge eines Versands sind so geschrieben, wie `sha256sum` sie schreibt, sodass sich eine Datei mit `sha256sum --check` gegen den Datensatz prüfen lässt. Eine E-Mail in der Warteschlange oder eine versendete E-Mail ist keine zugegangene: Der Datensatz zeigt, was dem Kanal übergeben wurde und was der Kanal gemeldet hat ([Haftungsausschluss](disclaimer.md)).
