<!-- translated from docs/en/sending.md sha256 94e915d69225cc31094b4f6ddac21127effa2f85c73e41d32d6547d9cf908009 -->
# Versand

[English](../en/sending.md)

Diese Seite beschreibt, wie Versandbote ein Dokument versendet: die Regeln, die Versände, die sie hinterlassen, den E-Mail-Kanal und was geschieht, wenn etwas schiefgeht.

## Rollen

- **Versandbote Manager** und **System Manager** pflegen die Regeln. Nur ein System Manager schreibt die Bedingung einer Regel. Die Texte sind die eigenen E-Mail-Vorlagen von ERPNext, die Frappe einen System Manager schreiben lässt; ein Administrator, der den Versandbote Manager sie bearbeiten lassen will, gibt der Rolle im Rollenberechtigungs-Manager Lesen, Schreiben und Anlegen auf Email Template. Versandbote ändert die Berechtigungen von Email Template selbst nicht.
- Ein **Versand** steht jedem offen, der das Dokument lesen darf, das er festhält, und sonst niemandem. Das Öffnen eines Versands prüft das Dokument selbst mit allen Regeln von Frappe. Die Liste, die Suche nach Verweisen, die Listen-API und die Tabellen der Empfänger und Anhänge zeigen nur die Versände der Dokumenttypen, die eine Person ohne Einschränkung liest; einen Typ, den die Person nur in Verweisfeldern auswählen darf oder nur unter einer Benutzerberechtigung (etwa für ein Unternehmen), nur als Besitzer eines Dokuments oder unter einer Bedingung einer anderen App oder eines Server-Skripts vom Typ Permission Query liest, lässt die Liste aus, und seine Versände bleiben über ihre Dokumente erreichbar.
- **Erneut senden**, eines fehlgeschlagenen Versands oder auf Anfrage, ist einem Versandbote Manager oder System Manager vorbehalten, der das Dokument per E-Mail senden darf. Eine andere App ruft die Funktionen der [Schnittstellen](interfaces.md) auf, die das Recht prüfen, das Dokument per E-Mail zu senden.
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
| Auch Rückgaben senden | ohne das Häkchen wird eine Rückgabe, etwa eine Gutschrift aus einer Rechnung, nicht versendet |
| Bedingung | für Fachleute, nur von einem System Manager geschrieben: ein Python-Ausdruck über eine Kopie der Werte des Dokuments, etwa `doc.grand_total > 0`; leer: jedes Dokument |
| Kanal | wie das Dokument versendet wird; heute der eingebaute Kanal E-Mail |
| Empfänger aus | **Kontakt des Dokuments** (bei E-Mail: seine Kontakt-E-Mail, sonst die E-Mail seiner Kontaktperson), **Feld des Dokuments** (ein Textfeld des Dokuments, aus einer Liste gewählt) oder **Feste Adressen** |
| CC, BCC | Adressen, die eine Kopie oder Blindkopie erhalten |
| Absenderkonto | das ausgehende E-Mail-Konto, das versendet |
| Absendername | der Name, den der Empfänger als Absender sieht; leer: der Name des E-Mail-Kontos |
| E-Mail-Vorlage | Betreff und Text der E-Mail aus einer E-Mail-Vorlage im HTML-Modus ([Die Texte](#die-texte)) |
| Anhang | **Gespeicherte Datei aus Feld**: die Datei, die in einem Anhangfeld des Dokuments gespeichert ist, aus einer Liste gewählt, nie ein neuer Ausdruck; **Alle gespeicherten Anhänge**: jede Datei, die am Dokument hängt; **Druckformat**: ein PDF des Dokuments in einem Druckformat; **Keiner** |

Mehrere Regeln dürfen denselben Dokumenttyp beim selben Ereignis versenden; das Speichern einer Regel warnt, wenn eine andere aktive Regel desselben Typs und Ereignisses dasselbe Dokument versenden kann. Das Speichern lehnt eine Regel ab, die nicht versenden könnte: das Ereignis Buchen bei einem DocType, der sich nicht buchen lässt, eine Bedingung, die kein Python-Ausdruck ist, einen Kanal, den keine App anbietet, ein Empfängerfeld, das keinen Text enthält, eine Adresse, die keine E-Mail-Adresse ist, eine E-Mail-Regel ohne Konto oder E-Mail-Vorlage, eine Vorlage, die nicht im HTML-Modus oder für einen anderen Dokumenttyp ist, einen Betreff oder Text, der keine gültige Vorlage ist, ein Anhangfeld, das kein Anhangfeld ist, oder ein fehlendes Druckformat.

## Die Texte

Betreff und Text kommen aus der eigenen **E-Mail-Vorlage** (Email Template) von ERPNext, die die Regel nennt, derselben Vorlage, die eine Person im E-Mail-Dialog des Desks wählen kann. Die Vorlage muss im HTML-Modus sein (HTML verwenden, mit dem Text in ihrem Feld Antwort (HTML)), weil der Texteditor des anderen Modus Platzhalter und Steuerblöcke verändern kann; das Speichern einer Regel lehnt eine Vorlage im anderen Modus ab, und ein Versand, dessen Vorlage zurückgestellt wurde, schlägt mit diesem Grund fehl. Eine Vorlage, die einen Dokumenttyp nennt, muss den der Regel nennen. Versandbote erzeugt Betreff und Text mit seiner eigenen strengen Darstellung, nicht mit der der Vorlage; beide sind Jinja:

- `{{ doc.<feld> }}` ist ein Wert des Dokuments, etwa `{{ doc.name }}` oder `{{ doc.customer_name }}`, und `{{ formatted.<feld> }}` derselbe Wert, wie der Desk ihn zeigt, etwa ein Betrag mit Währung.
- Der Text ist HTML. Jeder eingesetzte Wert wird maskiert: Ein Kundenname mit einem kaufmännischen Und oder einer Klammer erreicht den Empfänger, wie er geschrieben ist, nie als Markup.
- Der Betreff ist eine Zeile reiner Text.
- Ein Wert, den das Dokument nicht hat, etwa ein falsch geschriebenes Feld, hält den Versand an: Der Versand schlägt mit dem Namen des Werts fehl, und der Empfänger erhält nie eine E-Mail mit einer leeren Stelle oder mit `{{ x }}`.
- Ein leerer Wert, etwa ein Kontaktname, den das Dokument nicht hat, hält den Versand ebenso an, sodass ein Empfänger nie „Sehr geehrte None“ liest. Eine Vorlage, die einen leeren Wert erlaubt, sagt es: `{{ doc.contact_display | default('Damen und Herren', true) }}` gibt stattdessen den Ersatz aus, und `{% if doc.contact_display %}` fragt ihn ab.
- Die Werte sind eine Kopie, die sich nicht ändern lässt; eine Vorlage kann keine Methoden des Dokuments aufrufen und es nicht ändern.
- Der Versand hält den erzeugten Betreff und Text und den Namen der Vorlage fest, aus der sie stammen. Das Entfernen der App lässt die E-Mail-Vorlagen stehen; sie sind Daten der Site.

## Wenn ein Dokument gebucht wird

1. Das Buchen hält für jede aktive Regel des Dokumenttyps mit dem Ereignis Buchen, die für das Dokument gilt, einen **Versand** mit dem Status Wartet fest und plant seinen Versand für nach dem Festschreiben. Eine Regel, deren Bedingung sich nicht auswerten lässt, steht im Fehlerprotokoll unter dem Titel Versandbote; das Buchen geht weiter.
2. Nach dem Festschreiben übergibt ein Hintergrundauftrag den Versand seinem Kanal. Vorher prüft er erneut: Eine deaktivierte Regel, eine Regel, die nicht mehr gilt, ein storniertes Dokument oder ein Dokument, das nicht gebucht ist, beenden den Versand als **Nicht versendet** mit dem Grund, und es wird nichts versendet.
3. Der E-Mail-Kanal hält die E-Mail als Kommunikation in der Zeitleiste des Dokuments fest, wie es die Benachrichtigung von Frappe tut, und stellt sie mit dem Konto der Regel und dieser Kommunikation in die E-Mail-Warteschlange von Frappe, sodass eine Antwort dem Dokument zugeordnet wird. Frappe versendet sie, wiederholt sie und wendet die eigenen Einstellungen der Site zu Fußzeile, Signatur, Nachverfolgung und Abmeldung an.
4. Der Versand hält jeden Empfänger mit seiner Art (An, CC, BCC) fest, Betreff und Text genau so, wie sie der Warteschlange übergeben wurden, jeden Anhang mit Datei, SHA-256 und Größe, einen Hash über die ganze Nachricht und den Versuch mit dem Eintrag der Warteschlange und dem Zeitpunkt. Er erhält den Status In Warteschlange.

Eine Regel versendet ein Dokument **einmal**: Der Versand trägt einen Schlüssel, der für Regel und Dokument eindeutig ist, sodass ein zweiter Auftrag, ein zweites Ereignis, zwei Personen, die gleichzeitig klicken, oder die Anfrage einer anderen App den vorhandenen Versand finden und nichts erneut versenden. Eine Person oder eine andere App, die nach einer Regel versendet, sperrt zuerst die Regel; das Buchen verlässt sich allein auf den eindeutigen Schlüssel, sodass das Buchen von Dokumenten, die eine Regel versendet, nicht aufeinander wartet. Ein berichtigtes Dokument ist ein neues Dokument und wird von seiner Regel erneut versendet. Der Empfänger ist der Kontakt zur Zeit des Versands, nicht zur Zeit des Buchens. Ebenso wird ein wartender Versand an der Bedingung der Regel und den Werten des Dokuments zur Zeit des Versands gemessen: Eine später verschärfte Bedingung oder eine Bedingung über ein Feld, das sich nach dem Buchen ändert, etwa den Status nach einer Zahlung, beendet ihn als Nicht versendet.

## Status

| Status | Bedeutung |
|---|---|
| Wartet | festgehalten, dem Kanal noch nicht übergeben, oder wartet auf seine gespeicherte Datei |
| In Warteschlange | dem Kanal übergeben, der ihn noch nicht als versendet gemeldet hat |
| Versendet | der Kanal hat ihn an jeden Empfänger als versendet gemeldet |
| Fehlgeschlagen | er ließ sich nicht übergeben, oder der Kanal hat gemeldet, dass er nicht jeden Empfänger erreicht hat; das Feld Fehler sagt, warum |
| Unbekannt | der eigene Datensatz des Kanals zur Nachricht ist verschwunden, sodass unbekannt ist, ob sie hinausging; er wird nicht zum erneuten Senden angeboten |
| Nicht versendet | die Regel oder das Dokument erlaubte den Versand nicht mehr; das Feld Fehler sagt, warum |

Jeder Empfänger hat seinen eigenen Status. Einen Empfänger, den die Warteschlange von Frappe auslässt, weil sich die Adresse von E-Mails des Dokuments oder der ganzen Site abgemeldet hat, markiert Versandbote sofort mit diesem Grund als Fehlgeschlagen, und der Versand ist nie Versendet, solange ein Empfänger ausgelassen wurde. Die Adresse „immer BCC“ eines E-Mail-Kontos erhält jede E-Mail des Kontos, ohne Empfänger des Versands zu sein. Ein Versand, der fehlschlägt, erscheint so in der Liste der Versände und im Hinweis im Formular seines Dokuments; Versandbote schickt keine eigene Benachrichtigung. Der Durchlauf alle fünf Minuten verfolgt die Einträge der E-Mail-Warteschlange: Sent macht den Versand Versendet, und Error nach den eigenen Wiederholungen von Frappe markiert jeden Empfänger, den die Nachricht nicht erreicht hat, als Fehlgeschlagen und den Versand als Fehlgeschlagen, mit der letzten Zeile des Fehlers. Ein Eintrag der Warteschlange, den es nicht mehr gibt, macht den Versand Unbekannt. Der Durchlauf behandelt jeden Versand in einer eigenen Transaktion, sodass ein Versand, der fehlschlägt, die anderen nicht aufhält.

## Die gespeicherte Datei

Hängt eine Regel eine **Gespeicherte Datei aus Feld** an und ist das Feld nach dem Buchen noch leer, etwa weil das PDF im Hintergrund entsteht, bleibt der Versand im Status Wartet. Er wird versendet, sobald eine Datei an dieses Dokument angehängt wird, und der Durchlauf alle fünf Minuten versucht jeden wartenden Versand erneut.

## Erneut senden

Ein fehlgeschlagener Versand lässt das Buchen nie fehlschlagen; der Versand wird als Fehlgeschlagen mit dem Grund festgehalten, etwa ein Dokument ohne Empfänger oder ein Konto, das nicht versendet. Ist die Ursache behoben, übergibt **Erneut senden** am Versand denselben Versand erneut seinem Kanal, neu zusammengestellt aus der Regel und dem Dokument, wie sie jetzt sind, und sendet nur an die Empfänger, die der Kanal nicht als versendet gemeldet hat. Jede Übergabe bleibt als Versuch mit Zeitpunkt, Referenz, Status, Fehler, Hash sowie Betreff, Text, Empfängern und Anhängen erhalten, die sie übergeben hat; ein späterer Versuch ersetzt sie am Versand, nie aber an einem früheren Versuch. Ein fehlgeschlagener Versand eines Dokuments, das inzwischen storniert ist, endet als Nicht versendet.

**Auf Anfrage erneut senden** versendet ein Dokument absichtlich noch einmal, nachdem sein Versand abgeschlossen ist (Versendet, Fehlgeschlagen, Unbekannt oder Nicht versendet), etwa weil der Kunde die Rechnung noch einmal haben möchte. Es legt einen neuen Versand mit einem Grund an, der angegeben werden muss, verknüpft mit dem ersten. Ein Versand, den eine Regel angelegt hat, wird neu aus der Regel zusammengestellt; jeder andere, etwa einer aus dem E-Mail-Dialog, geht erneut an dieselben Empfänger mit demselben Betreff, Text und denselben Anhängen, und seine Regel bleibt nur als Verweis.

## Was ein Versand belegt

Der Hash eines Versands umfasst Betreff und Text, wie Versandbote sie der Warteschlange übergeben hat, und den SHA-256 jedes Anhangs in diesem Augenblick. Die E-Mail-Warteschlange fügt danach Fußzeile und Signatur des Kontos hinzu, sodass der Hash nicht die Bytes auf der Leitung umfasst. Eine E-Mail in der Warteschlange oder eine versendete E-Mail ist keine zugegangene: Der Datensatz zeigt, was dem Kanal übergeben wurde und was der Kanal gemeldet hat ([Haftungsausschluss](disclaimer.md)).

## Die App entfernen

Ein Versand kann eine Unterlage sein, die ein Unternehmen aufbewahren muss. Das Entfernen der App wird deshalb abgelehnt, solange es Versände gibt. Exportieren Sie sie zuerst; um die App mit ihnen zu entfernen, setzen Sie `versandbote_remove_dispatches` in der Konfiguration der Site auf 1 (`bench --site <site> set-config versandbote_remove_dispatches 1`). Ein Probelauf des Entfernens löscht nichts: Die Zeilen der für Versände erzeugten PDFs gehen in der Transaktion des Entfernens, ihre Dateien auf der Platte erst, wenn sie festgeschrieben ist.
