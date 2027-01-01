<!-- translated from docs/en/sending.md sha256 cec69a5e4292c501d3e546e0e852d1a96005fbf11b584e10b479bb5f7f5ea473 -->
# Versand

[English](../en/sending.md)

Diese Seite beschreibt, wie Versandbote ein Dokument versendet: die Regeln, die Versände, die sie hinterlassen, den E-Mail-Kanal und was geschieht, wenn etwas schiefgeht.

## Rollen

- **Versandbote Manager** und **System Manager** pflegen die Regeln und die Versandziele. Nur ein System Manager schreibt die Bedingung einer Regel. Die Texte sind die eigenen E-Mail-Vorlagen von ERPNext, die Frappe einen System Manager schreiben lässt; ein Administrator, der den Versandbote Manager sie bearbeiten lassen will, gibt der Rolle im Rollenberechtigungs-Manager Lesen, Schreiben und Anlegen auf Email Template. Versandbote ändert die Berechtigungen von Email Template selbst nicht.
- Ein **Versand** steht jedem offen, der das Dokument lesen darf, das er festhält, und sonst niemandem. Das Öffnen eines Versands prüft das Dokument selbst mit allen Regeln von Frappe. Die Liste, die Suche nach Verweisen, die Listen-API und die Tabellen der Empfänger und Anhänge zeigen nur die Versände der Dokumenttypen, die eine Person ohne Einschränkung liest; einen Typ, den die Person nur in Verweisfeldern auswählen darf oder nur unter einer Benutzerberechtigung (etwa für ein Unternehmen), nur als Besitzer eines Dokuments oder unter einer Bedingung einer anderen App oder eines Server-Skripts vom Typ Permission Query liest, lässt die Liste aus, und seine Versände bleiben über ihre Dokumente erreichbar: Das Formular eines Dokuments verweist auf jeden Versand seiner Regeln.
- **Erneut senden**, eines fehlgeschlagenen Versands oder auf Anfrage, ist einem Versandbote Manager oder System Manager vorbehalten, der das Dokument per E-Mail senden darf. Eine andere App ruft die Funktionen der [Schnittstellen](interfaces.md) auf, die das Recht prüfen, das Dokument per E-Mail zu senden.
- Niemand schreibt oder löscht einen Versand; nur Versandbote schreibt ihn.

## Eine Regel

Eine **Versandregel** (Dispatch Rule) sagt, welche Dokumente eines Typs wann, über welchen Kanal, an wen und womit versendet werden. Ihre Felder:

| Feld | Bedeutung |
|---|---|
| Titel | der Name, den Listen und Formulare zeigen |
| Dokumenttyp | der DocType, den die Regel versendet, etwa Ausgangsrechnung |
| Ereignis | **Buchen**: versendet, sobald das Dokument gebucht ist; **Anlegen**: versendet, sobald das Dokument angelegt ist, für einen Typ, der nicht gebucht werden kann, etwa einen Kontoauszug; **Von Hand**: versendet nur, wenn eine Person oder eine andere App es verlangt |
| Deaktiviert | eine deaktivierte Regel versendet nichts |
| Testbetrieb | jeder Versand wird festgehalten, und es geht nichts hinaus ([Wie eine Regel beginnt](#wie-eine-regel-beginnt)) |
| Unternehmen | nur Dokumente dieses Unternehmens; leer: jedes Unternehmen |
| Auch Rückgaben senden | ohne das Häkchen wird eine Rückgabe, etwa eine Gutschrift aus einer Rechnung, nicht versendet |
| Beginnt am, Datum des Dokuments | Dokumente aus der Zeit vor diesem Tag werden nicht versendet ([Wie eine Regel beginnt](#wie-eine-regel-beginnt)) |
| Bedingung | für Fachleute, nur von einem System Manager geschrieben: ein Python-Ausdruck über eine Kopie der Werte des Dokuments, etwa `doc.grand_total > 0`; leer: jedes Dokument |
| Kanal | wie das Dokument versendet wird: [E-Mail](#wenn-ein-dokument-gebucht-wird), [HTTP-Anfrage](#der-http-kanal), [E-Mail an eine geheime Adresse](#e-mail-an-eine-geheime-adresse) oder ein Kanal einer anderen App; Formulare und Listen zeigen die übersetzte Bezeichnung des Kanals |
| Versandziel | der Endpunkt eines Kanals, der an einen sendet ([Versandziele](#versandziele)) |
| Empfänger aus | **Kontakt des Dokuments** (bei E-Mail: seine Kontakt-E-Mail, sonst die E-Mail seiner Kontaktperson; bei einer Mahnung umgekehrt, siehe [die Vorlage](#die-vorlage-mahnung-per-e-mail-auf-anfrage)), **Feld des Dokuments** (ein Textfeld des Dokuments, aus einer Liste gewählt) oder **Feste Adressen** |
| CC, BCC | Adressen, die eine Kopie oder Blindkopie erhalten |
| Absenderkonto | das ausgehende E-Mail-Konto, das versendet |
| Absendername | der Name, den der Empfänger als Absender sieht; leer: der Name des E-Mail-Kontos |
| E-Mail-Vorlage | Betreff und Text der E-Mail aus einer E-Mail-Vorlage im HTML-Modus ([Die Texte](#die-texte)) |
| E-Mail-Vorlagen nach Sprache | eine Vorlage je Sprache: Das Feld Sprache des Dokuments wählt die Zeile, eine regionale Variante wie `de-DE` ersatzweise ihre Grundsprache `de`, die Vorlage darüber gilt für jedes andere Dokument; jede Vorlage wird wie die darüber geprüft, und der Versand hält den Namen der genutzten fest |
| Das gespeicherte PDF muss eine E-Rechnung enthalten | der Versand schlägt fehl, wenn das gespeicherte PDF keine eingebettete E-Rechnung trägt ([Die gespeicherte Datei](#die-gespeicherte-datei)) |
| Auf die gespeicherte Datei warten (Stunden) | wie lange ein Versand auf seine gespeicherte Datei wartet, bevor er fehlschlägt; ab Werk 4 |
| Gespeicherte Datei aus dem E-Mail-Dialog senden | der E-Mail-Dialog eines gebuchten Dokuments, für das diese Regel gilt, sendet die gespeicherte Datei statt eines neuen Ausdrucks ([Der E-Mail-Dialog](#der-e-mail-dialog)) |
| Anhang | **Gespeicherte Datei aus Feld**: die Datei, die in einem Anhangfeld des Dokuments gespeichert ist, aus einer Liste gewählt, nie ein neuer Ausdruck; **Alle gespeicherten Anhänge**: jede Datei, die am Dokument hängt; **Druckformat**: ein PDF des Dokuments in einem Druckformat, ohne eines im Standard-Druckformat des Dokumenttyps; **Keiner** |
| Ein Versand je Anhang | jede angehängte Datei geht in einem eigenen Versand hinaus ([Ein Versand je Anhang](#ein-versand-je-anhang)) |
| Angenommene Dateitypen, Größte Datei (MB), Fotos als PDF senden | welche Dateien der Empfänger nimmt ([Welche Dateien angenommen werden](#welche-dateien-angenommen-werden)) |
| Anhänge verknüpfter Dokumente | Dateien von Dokumenten, auf die das Dokument verweist, an dieselbe E-Mail angehängt ([Verknüpfte Dokumente](#verknüpfte-dokumente)) |

Mehrere Regeln dürfen denselben Dokumenttyp beim selben Ereignis versenden; das Speichern einer Regel warnt, wenn eine andere aktive Regel desselben Typs und Ereignisses dasselbe Dokument versenden kann. Das Speichern lehnt eine Regel ab, die nicht versenden könnte: das Ereignis Buchen bei einem DocType, der sich nicht buchen lässt, eine Bedingung, die kein Python-Ausdruck ist, einen Kanal, den keine App anbietet, ein Empfängerfeld, das keinen Text enthält, eine Adresse, die keine E-Mail-Adresse ist, eine E-Mail-Regel ohne Konto oder E-Mail-Vorlage, eine Vorlage, die nicht im HTML-Modus oder für einen anderen Dokumenttyp ist, einen Betreff oder Text, der keine gültige Vorlage ist, oder ein Anhangfeld, das kein Anhangfeld ist.

Ein Dokumenttyp, dessen Versand eine andere App entscheidet, etwa Mahnung, wenn die Forderungs-App Forderungsbote je Stufe entscheidet, ob ein Schreiben von selbst oder erst nach einer Bestätigung hinausgeht, braucht Regeln mit dem Ereignis Von Hand. Eine Regel mit dem Ereignis Buchen versendet jedes Dokument des Typs beim Buchen, was auch immer die andere App entscheidet; solchen Apps werden deshalb nur Regeln auf Anfrage angeboten, `check_rule` lehnt eine Regel ab, die von selbst versendet, und eine Regel auf Anfrage neben einer, die dieselben Dokumente beim Buchen versendet, und das Speichern einer Regel beim Buchen neben einer Regel auf Anfrage warnt ([Schnittstellen](interfaces.md#eine-regel-vor-dem-versand-prüfen)).

## Verknüpfte Dokumente

Eine Regel kann Dateien der Dokumente, auf die ihr Dokument verweist, etwa die Rechnungen einer Mahnung, an dieselbe E-Mail anhängen. Jede Zeile nennt, wo die Verweise stehen: eine Tabelle des Dokuments und das Verweisfeld in ihren Zeilen (bei einer Mahnung `overdue_payments` und `sales_invoice`) oder, bei leerer Tabelle, ein Verweisfeld des Dokuments selbst; und was von jedem verknüpften Dokument angehängt wird: seine gespeicherte Datei aus einem Anhangfeld oder sein Ausdruck in einem Druckformat (leer: das Standard-Druckformat seines Typs). Eine Zeile lässt sich abschalten. Jedes verknüpfte Dokument wird je Zeile einmal angehängt, in der Reihenfolge der Tabelle, und jede Datei erscheint einmal in der E-Mail.

Eine gespeicherte Datei eines verknüpften Dokuments hat die Sicherheit der eigenen des Dokuments: Sie muss die Datei sein, die ein Versand dieses verknüpften Dokuments zuvor übergeben hat, wenn einer das tat; mit **Das gespeicherte PDF muss eine E-Rechnung enthalten** muss sie ihre E-Rechnung tragen und darf nicht größer als 20 MB sein; solange sie nicht angehängt ist, wartet der Versand, und der Durchlauf versucht es alle fünf Minuten erneut. Ein verknüpftes Dokument, das storniert ist oder das der Absender nicht lesen darf, lässt den Versand mit diesem Grund fehlschlagen, ebenso Anhänge, die zusammen größer sind, als eine E-Mail tragen darf (20 MB).

## Die Texte

Betreff und Text kommen aus der eigenen **E-Mail-Vorlage** (Email Template) von ERPNext, die die Regel nennt, derselben Vorlage, die eine Person im E-Mail-Dialog des Desks wählen kann. Die Vorlage muss im HTML-Modus sein (HTML verwenden, mit dem Text in ihrem Feld Antwort (HTML)), weil der Texteditor des anderen Modus Platzhalter und Steuerblöcke verändern kann; das Speichern einer Regel lehnt eine Vorlage im anderen Modus ab, und ein Versand, dessen Vorlage zurückgestellt wurde, schlägt mit diesem Grund fehl. Eine Vorlage, die einen Dokumenttyp nennt, muss den der Regel nennen. Versandbote erzeugt Betreff und Text mit seiner eigenen strengen Darstellung, nicht mit der der Vorlage; beide sind Jinja:

- `{{ doc.<feld> }}` ist ein Wert des Dokuments, etwa `{{ doc.name }}` oder `{{ doc.customer_name }}`; derselbe Wert steht auch unter seinem Namen allein bereit, `{{ name }}`, wie im E-Mail-Dialog von Frappe. `{{ formatted.<feld> }}` ist der Wert, wie der Desk ihn zeigt, etwa ein Betrag mit Währung. `{{ email_signature }}` und `{{ email_footer }}` sind leer, weil die E-Mail-Warteschlange Signatur und Fußzeile des Kontos anfügt.
- Der Text ist HTML. Jeder eingesetzte Wert wird maskiert: Ein Kundenname mit einem kaufmännischen Und oder einer Klammer erreicht den Empfänger, wie er geschrieben ist, nie als Markup.
- Der Betreff ist eine Zeile reiner Text.
- Ein Wert, den das Dokument nicht hat, etwa ein falsch geschriebenes Feld, hält den Versand an: Der Versand schlägt mit dem Namen des Werts fehl, und der Empfänger erhält nie eine E-Mail mit einer leeren Stelle oder mit `{{ x }}`.
- Ein leerer Wert, etwa ein Kontaktname, den das Dokument nicht hat, hält den Versand ebenso an, mit dem Namen des Werts, sodass ein Empfänger nie „Sehr geehrte None“ liest. Eine Vorlage, die einen leeren Wert erlaubt, sagt es: `{{ doc.contact_display | default('Damen und Herren', true) }}` gibt stattdessen den Ersatz aus, und `{% if doc.contact_display %}` fragt ihn ab.
- **Eine persönliche Anrede.** Die Vorlagen grüßen mit „Sehr geehrte Damen und Herren“. Um den Kontakt mit Namen anzusprechen, nehmen Sie den Namen des Kontakts, den das Dokument trägt, `contact_display` an einer Ausgangsrechnung oder Mahnung, und behalten die allgemeine Anrede für ein Dokument ohne ihn: `<p>{% if contact_display %}Guten Tag {{ contact_display }},{% else %}Sehr geehrte Damen und Herren,{% endif %}</p>`. Die Abfrage verhindert, dass ein Dokument ohne Kontakt fehlschlägt, und der E-Mail-Dialog von Frappe stellt sie ebenso dar.
- `{{ payment_wording }}` ist `settled` für ein Dokument, auf das nichts mehr offen ist, `direct_debit`, wenn jede Zeile seines Zahlungsplans mit einem Betrag eine Zahlungsweise nennt, die per SEPA-Lastschrift eingezogen wird, und das Dokument ein Mandat nennt, `neutral`, wenn es kein Mandat nennt oder die Site keine Lastschrift-Angabe hat, und sonst `transfer`. Ist Forderungsbote installiert, entscheidet seine eigene Funktion, ob eine Zahlungsweise per Lastschrift eingezogen wird, sodass die E-Mail und die E-Rechnung, die Forderungsbote schreibt, übereinstimmen ([Schnittstellen](interfaces.md#die-lastschrift-angabe-einer-zahlungsweise)).
- Die Werte sind eine Kopie, die sich nicht ändern lässt; eine Vorlage kann keine Methoden des Dokuments aufrufen und es nicht ändern.

Der E-Mail-Dialog erzeugt dieselbe E-Mail-Vorlage mit Frappes eigener Darstellung, die nur die Werte des Dokuments unter ihren Namen sowie Signatur und Fußzeile kennt und für einen unbekannten Namen nichts ausgibt. Was nur Versandbote anbietet, `doc`, `formatted` und `payment_wording`, ist in einer E-Mail-Vorlage für beide deshalb abgesichert, mit `{% if payment_wording is defined %}`; die E-Mail-Vorlagen der Vorlage „Rechnung per E-Mail beim Buchen“ tun das, sodass der Dialog ihren Text ohne die Formulierung der Zahlung zeigt.
- Der Versand hält den erzeugten Betreff und Text und den Namen der Vorlage fest, aus der sie stammen. Das Entfernen der App lässt die E-Mail-Vorlagen stehen; sie sind Daten der Site.

## Wenn ein Dokument gebucht wird

1. Das Buchen hält für jede aktive Regel des Dokumenttyps mit dem Ereignis Buchen, die für das Dokument gilt, einen **Versand** mit dem Status Wartet fest und plant seinen Versand für nach dem Festschreiben. Eine Regel, deren Bedingung sich nicht auswerten lässt, steht im Fehlerprotokoll unter dem Titel Versandbote; das Buchen geht weiter.
2. Nach dem Festschreiben übergibt ein Hintergrundauftrag den Versand seinem Kanal. Vorher prüft er erneut: Eine deaktivierte Regel, eine Regel, die nicht mehr gilt, ein storniertes Dokument oder ein Dokument, das nicht gebucht ist, beenden den Versand als **Nicht versendet** mit dem Grund, und es wird nichts versendet.
3. Der E-Mail-Kanal hält die E-Mail als Kommunikation in der Zeitleiste des Dokuments fest, wie es die Benachrichtigung von Frappe tut, und stellt sie mit dem Konto der Regel und dieser Kommunikation in die E-Mail-Warteschlange von Frappe, sodass eine Antwort dem Dokument zugeordnet wird. Frappe versendet sie, wiederholt sie und wendet die eigenen Einstellungen der Site zu Fußzeile, Signatur, Nachverfolgung und Abmeldung an.
4. Der Versand hält jeden Empfänger mit seiner Art (An, CC, BCC) fest, Betreff und Text genau so, wie sie der Warteschlange übergeben wurden, jeden Anhang mit Datei, SHA-256 und Größe, einen Hash über die ganze Nachricht und den Versuch mit dem Eintrag der Warteschlange und dem Zeitpunkt. Er erhält den Status In Warteschlange.

Eine Regel versendet ein Dokument **einmal**: Der Versand trägt einen Schlüssel, der für Regel und Dokument eindeutig ist, sodass ein zweiter Auftrag, ein zweites Ereignis, zwei Personen, die gleichzeitig klicken, oder die Anfrage einer anderen App den vorhandenen Versand finden und nichts erneut versenden. Eine Person oder eine andere App, die nach einer Regel versendet, sperrt zuerst die Regel; das Buchen verlässt sich allein auf den eindeutigen Schlüssel, sodass das Buchen von Dokumenten, die eine Regel versendet, nicht aufeinander wartet. Ein berichtigtes Dokument ist ein neues Dokument und wird von seiner Regel erneut versendet. Der Empfänger ist der Kontakt zur Zeit des Versands, nicht zur Zeit des Buchens. Ebenso wird ein wartender Versand an der Bedingung der Regel und den Werten des Dokuments zur Zeit des Versands gemessen: Eine später verschärfte Bedingung oder eine Bedingung über ein Feld, das sich nach dem Buchen ändert, etwa den Status nach einer Zahlung, beendet ihn als Nicht versendet.

## Wenn ein Dokument storniert wird

Das Stornieren eines Dokuments beendet seine wartenden oder fehlgeschlagenen Versände als Nicht versendet mit dem Grund. Bei einem Versand, dessen E-Mail noch ungesendet in der E-Mail-Warteschlange von Frappe liegt, wird dieser Eintrag angehalten (Status Error mit dem Grund), sodass sie nie hinausgeht, und auch er endet als Nicht versendet; Empfänger, an die die Warteschlange sie schon versendet hatte, bleiben Versendet, und der Versuch nennt die Adressen, für die sie angehalten wurde; eine E-Mail, die die Warteschlange versendet hat oder gerade versendet, wird nicht zurückgerufen. Nichts davon kann das Stornieren aufhalten.

## Status

| Status | Bedeutung |
|---|---|
| Wartet | festgehalten, dem Kanal noch nicht übergeben, oder wartet auf seine gespeicherte Datei |
| In Warteschlange | dem Kanal übergeben, der ihn noch nicht als versendet gemeldet hat |
| Versendet | der Kanal hat ihn an jeden Empfänger als versendet gemeldet |
| Fehlgeschlagen | er ließ sich nicht übergeben, oder der Kanal hat gemeldet, dass er nicht jeden Empfänger erreicht hat; das Feld Fehler sagt, warum |
| Unbekannt | ob er hinausging, ist unbekannt: Der eigene Datensatz des Kanals zur E-Mail ist verschwunden, oder eine Übergabe, die nur einmal geschieht, wurde begonnen und gab keine klare Antwort; er wird nicht zum erneuten Senden angeboten |
| Nicht versendet | die Regel oder das Dokument erlaubte den Versand nicht mehr; das Feld Fehler sagt, warum |

Jeder Empfänger hat seinen eigenen Status, der dem Versuch folgt: Ein Empfänger, den der Kanal nicht als versendet gemeldet hat, ist Fehlgeschlagen, wenn der Versuch fehlschlägt, und Nicht versendet, wenn der Versand endet, nie In Warteschlange für eine E-Mail, die in keine Warteschlange kam. Einen Empfänger, den die Warteschlange von Frappe auslässt, weil sich die Adresse von E-Mails des Dokuments oder der ganzen Site abgemeldet hat, markiert Versandbote sofort mit diesem Grund als Fehlgeschlagen, und der Versand ist nie Versendet, solange ein Empfänger ausgelassen wurde. Die Adresse „immer BCC“ eines E-Mail-Kontos erhält jede E-Mail des Kontos, ohne Empfänger des Versands zu sein. Ein Versand, der fehlschlägt, erscheint so in der Liste der Versände und im Hinweis im Formular seines Dokuments; Versandbote schickt keine eigene Benachrichtigung. Der Durchlauf alle fünf Minuten verfolgt die Einträge der E-Mail-Warteschlange: Sent macht den Versand Versendet, und Error nach den eigenen Wiederholungen von Frappe markiert jeden Empfänger, den die Nachricht nicht erreicht hat, als Fehlgeschlagen und den Versand als Fehlgeschlagen, mit der letzten Zeile des Fehlers. Ein Eintrag der Warteschlange, den es nicht mehr gibt, macht den Versand Unbekannt. Der Durchlauf behandelt jeden Versand in einer eigenen Transaktion, sodass ein Versand, der fehlschlägt, die anderen nicht aufhält.

## Die gespeicherte Datei

Hängt eine Regel eine **Gespeicherte Datei aus Feld** an und ist das Feld nach dem Buchen noch leer, etwa weil das PDF im Hintergrund entsteht, bleibt der Versand im Status Wartet. Er wird versendet, sobald eine Datei an dieses Dokument angehängt wird, und der Durchlauf alle fünf Minuten versucht jeden wartenden Versand erneut; solange die Datei fehlt, sucht er nur nach der Datei und erzeugt nichts. Ist die Datei nicht innerhalb der Stunden der Regel gekommen (ab Werk 4), schlägt der Versand mit dem Grund „Die gespeicherte Datei fehlt“ fehl und lässt sich erneut senden, sobald die Datei da ist.

Jeder Versand hält das Feld, die gespeicherte Datei, die er genommen hat, und ihren SHA-256 fest. Sobald ein Versand eine gespeicherte Datei an seinen Kanal übergeben hat (In Warteschlange, Versendet oder Unbekannt), muss jeder spätere Versand aus diesem Feld des Dokuments, nach einer Regel, erneut gesendet oder aus dem E-Mail-Dialog, dieselbe Datei senden; ein Feld, das seitdem auf eine andere Datei verweist, wird mit diesem Grund abgelehnt. Ein Versand, der vor der Übergabe fehlschlug, etwa weil sein PDF keine E-Rechnung hatte, legt nichts fest, sodass ein repariertes PDF bei Erneut senden hinausgeht. Eine andere Regel, die ein anderes Feld sendet, ist nicht betroffen. Ist die neue Datei gewollt, nutzt ein Versandbote Manager oder System Manager **Neue gespeicherte Datei annehmen** am fehlgeschlagenen Versand: Es fragt nach einem Grund, hält den Grund, den zuvor übergebenen SHA-256, den neuen SHA-256 und wer sie wann angenommen hat am Versand fest und sendet ihn erneut. Das Feld der Vorlage lässt sich nach dem Buchen ohnehin nicht ändern.

Mit **Das gespeicherte PDF muss eine E-Rechnung enthalten** muss das gespeicherte PDF eine eingebettete XML-Datei unter einem Namen tragen, den ein Standard hybrider E-Rechnungen festlegt: `factur-x.xml` (Factur-X 1.0, ZUGFeRD 2.1 und später), `zugferd-invoice.xml` (ZUGFeRD 2.0), `ZUGFeRD-invoice.xml` (ZUGFeRD 1.0) oder `xrechnung.xml` (das XRechnung-Profil von ZUGFeRD), verglichen ohne Rücksicht auf Groß- und Kleinschreibung. Ein PDF ohne sie oder eines über 20 MB lässt den Versand mit dem Grund fehlschlagen, und es wird nichts versendet. Versandbote liest das PDF mit pypdf, das Frappe installiert; die App gibt für eine Site keine Version davon an. Ihre Entwicklungsanforderungen legen eine Version für die Tests ohne Bench fest, die auch auf der Version laufen, die aktuelle Frappe-Sites haben. Ein Auftrag zählt jede Übergabe, die er beginnt, bevor er anfängt: Eine Übergabe, die nie abschließt, weil ein PDF das Lesen oder den Auftrag anhält, rückt den Versand ans Ende des Durchlaufs, und der dritte solche Beginn lässt ihn mit diesem Grund fehlschlagen.

## Wie eine Regel beginnt

**Beginnt am** hält jedes Dokument aus der Zeit vor diesem Tag zurück, auch eines, das später gebucht wird oder eine Datei bekommt. Verglichen wird das Feld aus Datum des Dokuments; ohne Angabe das Buchungsdatum, sonst das Vorgangsdatum, sonst der Tag, an dem das Dokument angelegt wurde.

Im **Testbetrieb** durchläuft ein Versand jede Prüfung und wird mit Empfängern, Texten, Dateien und Anfrage festgehalten; dann endet er als Nicht versendet mit dem Hinweis, dass nichts hinausging; der Kanal wird nicht aufgerufen. Was dem Versand im Weg stünde, lässt ihn wie sonst fehlschlagen. Ein im Testbetrieb festgehaltenes Dokument wird nach dessen Ende nicht von selbst versendet; Nach Regel senden versendet es.

Ein Dokument, das ein anderes System bereits versendet hat, wird an der Regel mit **Ein Dokument als anderweitig versendet markieren** markiert, viele Dokumente mit `versandbote.api.mark_as_sent` ([Schnittstellen](interfaces.md#ein-dokument-als-anderweitig-versendet-markieren)). Die Regel versendet es dann nie von selbst, und ein Ziel, das jede Datei nur einmal sendet, kennt seine Dateien.

Eine Regel auf **Anlegen** wartet auf ihre gespeicherte Datei wie eine auf Buchen. Sie wird für einen Typ abgelehnt, der gebucht werden kann, und für die Typen, die ein Versand selbst anlegt, etwa Kommunikation.

## Ein Versand je Anhang

Mit Alle gespeicherten Anhänge trägt ein Versand die Dateien, die bei der Übergabe am Dokument hängen; eine später angehängte Datei wird nicht versendet, und nichts meldet sie. Mit **Ein Versand je Anhang**, für eine Regel, die von selbst versendet, hat jede Datei einen Versand mit eigenem Status, und Erneut senden wiederholt nur den fehlgeschlagenen:

- Vor dem Ereignis angehängte Dateien bekommen ihren Versand mit ihm; eine später angehängte oder an das Dokument verschobene Datei bekommt sofort einen eigenen, solange die Regel gilt und das Dokument nicht storniert ist.
- Ein Dokument ohne Datei hinterlässt einen wartenden Versand, der die erste eintreffende Datei nimmt und mit sichtbarem Grund fehlschlägt, wenn innerhalb der Stunden der Regel keine kam.
- Dieselbe Datei zweimal an einem Dokument geht einmal hinaus; der zweite Versand endet als Nicht versendet und nennt den ersten.

**Jede Datei nur einmal senden** am Versandziel tut dasselbe über Dokumente und Regeln hinweg: Eine Datei, deren Inhalt bereits an das Ziel ging oder dort angekommen sein kann (In Warteschlange, Versendet, Unbekannt) oder als anderweitig versendet markiert wurde, geht nicht noch einmal dorthin. Verglichen wird der SHA-256, ein neuer Scan desselben Papiers ist also eine andere Datei. Auf Anfrage erneut senden versendet sie mit einem Grund trotzdem.

## Welche Dateien angenommen werden

**Angenommene Dateitypen** und **Größte Datei** werden am Inhalt einer Datei beurteilt, nicht an ihrem Namen. Eine Datei, die nicht passt, lässt den Versand mit dem Grund fehlschlagen; nichts wird stillschweigend umgewandelt. **Fotos als PDF senden** macht aus einem gespeicherten JPEG oder PNG vor dieser Prüfung ein PDF mit einer Seite. Das Foto bleibt unverändert am Dokument, und der Versand behält das PDF und den SHA-256 von beiden. HEIC-Fotos werden nicht gelesen; sie lassen den Versand fehlschlagen, wo die angenommenen Typen sie nicht nennen.

## Der HTTP-Kanal

**HTTP-Anfrage** übergibt eine gespeicherte Datei an einen Dienst an einem [Versandziel](#versandziele), in einer POST-Anfrage ohne Empfänger. Die Regel bestimmt den Inhalt: **Mehrteiliges Formular** (die Datei unter dem Namen aus dem Formularfeld der Datei, mit weiteren Feldern), **Datei als Inhalt** (nur die Datei) oder **JSON ohne Datei** (die Felder als JSON-Objekt, ein Webhook über das Dokument). Der Pfad und die Werte der Felder sind Vorlagen des Dokuments, etwa `documents/{{ doc.name }}`; ein leerer oder fehlender Wert hält den Versand an, und ein Feld, dessen Vorlage bewusst nichts ergibt, entfällt.

- Jede Anfrage trägt den Header `Idempotency-Key`, bei jedem Versuch eines Versands denselben, sodass ein Dienst, der den Header kennt, ein wiederholtes Dokument einmal behält.
- Umleitungen wird nicht gefolgt. Die Adresse muss `https` sein, außer das Ziel erlaubt `http` zu einem internen Host.
- Ein Status 2xx ist Versendet. Eine Ablehnung (4xx, 501, 503, 505), eine Umleitung und eine Verbindung, die nie stand, sind Fehlgeschlagen. Eine Antwort, die es offen lässt (303, 409, 500, 502, 504), eine Zeitüberschreitung oder ein Abbruch nach Beginn der Anfrage ist **Unbekannt**.
- Der Versand behält die Anfrage ohne ihre Zugangsdaten und von der Antwort den Status und höchstens 200 Zeichen, mit maskierten Geheimnissen.

Der Versand wird vor Beginn der Anfrage als Unbekannt festgehalten, sodass ein Worker, der mittendrin anhält, ihn so hinterlässt. Weder ein unbekannter noch ein fehlgeschlagener Versand dieses Kanals wird von selbst wiederholt; eine Person entscheidet mit Erneut senden (Fehlgeschlagen) oder Auf Anfrage erneut senden (Unbekannt).

Solange die E-Mails der Site stummgeschaltet sind (`mute_emails` in ihrer Konfiguration) oder ihre E-Mail-Warteschlange angehalten ist, stellt auch dieser Kanal keine Anfrage, so wie der Kanal an eine geheime Adresse keine E-Mail sendet: Der Versand schlägt mit diesem Grund fehl, und Erneut senden übergibt ihn, sobald die Site wieder sendet. **Eine wiederhergestellte Kopie einer Live-Site** hat dieselben Ziele, Geheimnisse und wartenden Versände und würde Dokumente an die echten Dienste übergeben: Setzen Sie dort `mute_emails`, bevor ihr Scheduler und ihre Worker starten. Wer nur die E-Mails einer Live-Site stummschaltet, hält auch ihren Versand über HTTP an.

## E-Mail an eine geheime Adresse

Manche Dienste nehmen Dokumente per E-Mail von jedem, der eine Adresse kennt. **E-Mail an eine geheime Adresse** sendet die E-Mail einer Regel an die Adresse, die ihr Versandziel verschlüsselt aufbewahrt. Die Adresse steht in keiner Regel, keinem Versand, keiner Meldung und keinem Fehler; sie zeigen den Titel des Ziels.

Die E-Mail-Warteschlange von Frappe hielte die Adresse im Klartext in der Warteschlange, ihren Empfängern, der Kommunikation und dem Fehlerprotokoll. Der Kanal spricht deshalb selbst mit dem Mailserver des Absenderkontos, immer über eine geprüfte TLS-Verbindung, und hinterlässt keinen Eintrag in der Warteschlange und keine Kommunikation. Fußzeile, Signatur, die Adresse „immer BCC“ und die Kopie im Gesendet-Ordner des Kontos kommen nicht hinzu. Stummgeschaltete E-Mails und eine angehaltene Warteschlange werden beachtet. Konten des Dienstes Frappe Mail werden abgelehnt. Der Mailserver und das Postfach des Empfängers sehen die Adresse weiterhin, wie bei jeder E-Mail, und ein System Manager kann sie über Frappes Methoden für Passwörter lesen.

Wie bei HTTP wird die E-Mail einmal übergeben: Ein Abbruch, nachdem der Mailserver mit der Annahme begann, ist Unbekannt und wird nicht von selbst wiederholt.

## Erneut senden

Ein fehlgeschlagener Versand lässt das Buchen nie fehlschlagen; der Versand wird als Fehlgeschlagen mit dem Grund festgehalten, etwa ein Dokument ohne Empfänger oder ein Konto, das nicht versendet. Ist die Ursache behoben, übergibt **Erneut senden** am Versand denselben Versand erneut seinem Kanal, neu zusammengestellt aus der Regel und dem Dokument, wie sie jetzt sind, und sendet nur an die Empfänger, die der Kanal nicht als versendet gemeldet hat. Jede Übergabe bleibt als Versuch mit Zeitpunkt, Referenz, Status, Fehler, Hash sowie Betreff, Text, Empfängern und Anhängen erhalten, die sie übergeben hat; ein späterer Versuch ersetzt sie am Versand, nie aber an einem früheren Versuch. Ein fehlgeschlagener Versand eines Dokuments, das inzwischen storniert ist, endet als Nicht versendet.

**Auf Anfrage erneut senden** versendet ein Dokument absichtlich noch einmal, nachdem sein Versand abgeschlossen ist (Versendet, Fehlgeschlagen, Unbekannt oder Nicht versendet), etwa weil der Kunde die Rechnung noch einmal haben möchte. Es legt einen neuen Versand mit einem Grund an, der angegeben werden muss, verknüpft mit dem ersten. Ein Versand, den eine Regel angelegt hat, wird neu aus der Regel zusammengestellt; jeder andere, etwa einer aus dem E-Mail-Dialog, geht erneut an dieselben Empfänger mit demselben Betreff, Text und denselben Anhängen, und seine Regel bleibt nur als Verweis.

## Die Vorlage Rechnung per E-Mail beim Buchen

**Vorlage laden** in der Liste der Versandregeln lädt die Vorlage „Rechnung per E-Mail beim Buchen“ für ein Unternehmen, auf Deutsch oder Englisch, mit dem Absenderkonto und einer wahlweisen BCC-Adresse. Sie legt an:

- das Anhangfeld **Rechnungs-PDF** (`invoice_pdf`) an der Ausgangsrechnung, schreibgeschützt und nach dem Buchen nicht änderbar, das das beim Buchen gespeicherte PDF hält. Das Feld gehört zu den Rechnungen, nicht zur App: Das Entfernen von Versandbote lässt es und die Verweise auf die gespeicherten PDFs stehen;
- die E-Mail-Vorlagen „Versandbote: Rechnung per E-Mail“ und „Versandbote: Invoice by E-Mail“ im HTML-Modus, jede nur angelegt, wenn es sie nicht gibt, und nie überschrieben; die Regel nimmt die der gewählten Sprache als Standard und beide nach Sprache, sodass eine Rechnung auf Englisch den englischen Text erhält; eine Vorlage trägt alle vier Formulierungen der Zahlung;
- die Regel: Ausgangsrechnung, Ereignis Buchen, das Unternehmen, Rückgaben nicht versenden, Empfänger aus dem Kontakt der Rechnung, die Vorlage, die gespeicherte Datei aus dem Feld Rechnungs-PDF, die eine E-Rechnung enthalten muss, und Gespeicherte Datei aus dem E-Mail-Dialog senden.

Erneutes Laden ändert nichts, was es gibt, auch nicht, was eine Person seitdem geändert hat. Welche App das hybride PDF mit der eingebetteten E-Rechnung im Feld speichert, wählt die Site: Mit PDF on Submit tut es eine Zeile für Ausgangsrechnung mit dem Feld `invoice_pdf` in seinen Einstellungen; die Vorlage sagt, wenn eine solche Zeile fehlt oder keine solche App installiert ist.

## Die Vorlage Mahnung per E-Mail auf Anfrage

**Vorlage laden** bietet auch „Mahnung per E-Mail auf Anfrage“ an, auf Deutsch oder Englisch, für ein Unternehmen. Sie legt die E-Mail-Vorlagen „Versandbote: Mahnung per E-Mail“ und „Versandbote: Dunning by E-Mail“ im HTML-Modus für Mahnung an, jede nur, wenn es sie nicht gibt, und nie überschrieben, und die Regel: Mahnung, Ereignis Von Hand, das Unternehmen, Empfänger aus dem Kontakt der Mahnung, die Vorlage der gewählten Sprache als Standard und beide nach Sprache, den Ausdruck der Mahnung als Anhang im Standard-Druckformat von Mahnung und, abgeschaltet, die Rechnungen der Mahnung als verknüpfte Anhänge: ihr gespeichertes PDF, das seine E-Rechnung tragen muss, wo die Rechnungen das Feld der Vorlage Rechnung per E-Mail haben; auf einer Site ohne dieses Feld einen frischen Ausdruck jeder Rechnung im Standard-Druckformat von Ausgangsrechnung, der nicht das zuvor gesendete PDF ist und keine E-Rechnung trägt ([Verknüpfte Dokumente](#verknüpfte-dokumente)). Erneutes Laden ändert nichts, was es gibt.

Die Regel versendet nie von selbst beim Buchen. Eine Mahnung geht hinaus, wenn eine Person die Regel unter **Nach Regel senden** in ihrem Formular wählt oder wenn die Forderungs-App Forderungsbote sie für eine Stufe versendet, deren Aktion die Regel nennt; das Druckformat der Stufe, wo ihre Aktion eines nennt, ersetzt für diese Mahnung das Standard-Druckformat ([Schnittstellen](interfaces.md#mahnschreiben-für-forderungsbote)). Eine Mahnung wird je Regel einmal versendet; das Formular der Mahnung zeigt den Versand.

Der Text nennt die Rechnungen der Mahnung, ihren Betrag und, wo Forderungsbote eine an der Mahnung gespeichert hat, die Zahlungsfrist; auf einer Site ohne Forderungsbote oder bei einer Mahnung ohne Frist entfällt der Satz zur Frist.

ERPNext übernimmt die Kontakt-E-Mail der Rechnung in eine daraus erstellte Mahnung, setzt die Kontaktperson der Mahnung aber bei jedem Speichern neu auf den Hauptkontakt des Kunden; das Schreiben richtet sich an diese Person. Bei einer Mahnung nimmt der E-Mail-Kanal deshalb zuerst die E-Mail der Kontaktperson und die übernommene Kontakt-E-Mail nur, wenn die Mahnung keine Kontaktperson hat oder diese keine E-Mail.

## Der E-Mail-Dialog

Hat eine aktive Regel des Dokumenttyps **Gespeicherte Datei aus dem E-Mail-Dialog senden** und gilt sie für das Dokument, ist der E-Mail-Dialog des Desks für dieses Dokument der von Versandbote, ob er aus dem Menü des Formulars oder über die Schaltfläche Neue E-Mail der Zeitleiste geöffnet wird:

- **Ein gebuchtes Dokument** oder eines, dessen Typ sich nicht buchen lässt, öffnet Frappes Dialog sofort, mit gesperrtem Senden, bis der Server geantwortet hat: Seine Schaltfläche Senden und E-Mail planen sind deaktiviert, und sein Senden selbst, das auch Strg+S erreicht, lehnt mit einer Meldung ab; nach der Antwort des Servers und Frappes Wiederherstellung eines ungesendeten Entwurfs ist die gespeicherte Datei der Regel angehängt und ausgewählt, der Ausdruck, den Frappe anhängen würde, abgewählt, und der Empfänger, den Frappe aus dem Formular eingetragen hat, durch die Empfänger der Regel ersetzt (ihre festen Adressen, ihr Feld des Dokuments oder den Kontakt des Dokuments) und, wo diese keinen ergeben, durch die Kontakt-E-Mail des Dokuments. Empfänger, die ein Aufrufer selbst gesetzt hat, bleiben. Lässt sich der Server nicht fragen, sagt der Dialog das, und das Senden bleibt gesperrt, wie bei einem Dialog, der mit einer Meldung geschlossen wurde. Ein zweiter Klick, während der Dialog offen ist oder noch gezeigt wird, zeigt denselben Dialog.
- **Ein Entwurf** öffnet keinen nutzbaren Dialog: Der Dialog schließt sich wieder, auch wenn Frappe ihn noch zeigt, ohne seinen ungesendeten Text zu behalten, und Eine Meldung sagt, dass ein Entwurf nicht versendet wird und dass das maßgebliche PDF mit seiner eingebetteten E-Rechnung beim Buchen entsteht.
- **Ein gebuchtes Dokument, dessen gespeicherte Datei fehlt**, öffnet keinen nutzbaren Dialog: Der Dialog schließt sich wieder, und Eine Meldung nennt das Feld der fehlenden Datei und sagt, dass das Dokument nicht versendet wird. Dasselbe gilt, wenn die Datei nicht die ist, die ein früherer Versand übergeben hat.

Auf dem Server gilt dasselbe für jeden Aufrufer der Methode des Dialogs: Ein Ausdruck wird durch die gespeicherte Datei ersetzt, ein Entwurf abgelehnt, wenn ein Ausdruck oder seine gespeicherte Datei mitginge (eine bloße Notiz zu einem Entwurf geht hinaus), und eine fehlende oder geänderte gespeicherte Datei abgelehnt, damit nie ein frischer Ausdruck ohne die eingebettete E-Rechnung an ihrer Stelle hinausgeht. Ein Versand hinterlässt einen Versand mit der Herkunft E-Mail-Dialog; das Formular des Dokuments sagt das über seinen Feldern; Frappes eigene Prüfung des Rechts, das Dokument per E-Mail zu senden, kommt zuerst. Ein solcher Versand, auf Anfrage erneut gesendet, geht an dieselben Empfänger mit dem, was die Person geschrieben hat. Wer im Dialog die E-Mail-Vorlage der Regel wählt, erhält dieselbe Textquelle wie die Regel.

Das Antworten auf eine bestehende Kommunikation und ihr Weiterleiten behalten Frappes eigenen Dialog, ebenso der Dialog, den Frappe nach Senden rückgängig machen mit den wiederhergestellten Empfängern und Anhängen erneut öffnet, und jedes Dokument, für das keine solche Regel gilt, auch ein storniertes. Gelten mehrere solche Regeln für ein Dokument, kommt die, die sein Unternehmen nennt, vor einer für alle Unternehmen, dann entscheidet der Titel; Dialog und Server wählen dieselbe. Das Speichern oder Löschen einer Regel leert den Boot, den Frappe für jeden Benutzer behält, sodass der Desk die Änderung beim nächsten Laden erfährt.

Frappe bietet keinen Hook, bevor sich sein E-Mail-Dialog öffnet, deshalb umhüllt das Desk-Skript der App den einen Konstruktor, den das Menü, die Druckansicht und die Zeitleiste nutzen, gibt Frappes Composer sofort zurück, wie Aufrufer es erwarten, `frappe.views.CommunicationComposer`, und übergibt Frappes eigene Optionen für den Anhang (`attach_document_print`, `selected_attachments`) und die Empfänger; ohne diesen Konstruktor wird nichts umhüllt. Die Serverseite geht über den Hook `override_whitelisted_methods` an der Methode des Dialogs ([Schnittstellen](interfaces.md#der-e-mail-dialog)). Keines davon umfasst die Benachrichtigung von Frappe, die automatische Wiederholung oder Python-Code, der die E-Mail-Funktionen von Frappe direkt aufruft: Sie senden, was in ihnen eingerichtet ist.

## Nach Regel senden

Im Formular eines gebuchten Dokuments mit Regeln listet das Menü **Nach Regel senden** jede Regel, die für das Dokument gilt und es noch nicht versendet hat; die Wahl einer Regel versendet das Dokument nach einer Bestätigung nach dieser Regel. Über den Feldern nennt das Formular, was jede Regel versendet hat und mit welchem Status, und bietet einem Versandbote Manager oder System Manager, der das Dokument per E-Mail senden darf, für einen fehlgeschlagenen Versand **Erneut senden** an. Ein storniertes Dokument oder ein Entwurf bietet keine Regel an. Eine Regel versendet ein Dokument einmal, auch aus diesem Menü; zwei gleichzeitige Klicks erhalten denselben Versand.

## Versandziele

Ein Kanal, der Dokumente an einen Dienst übergibt, etwa der HTTP-Kanal, sendet an ein **Versandziel** (Dispatch Target): seine Basis-URL, die Art der Authentifizierung (keine, ein Geheimnis im Header, Basic-Authentifizierung oder OAuth2 Client Credentials) mit ihren Feldern und das Geheimnis, das verschlüsselt gespeichert und in keiner Liste gezeigt wird. Ändert sich Schema, Host oder Port einer Adresse, muss das Geheimnis erneut eingegeben werden. Eine Regel eines solchen Kanals nennt ihr Ziel im Feld Versandziel. Der Versandbote Manager pflegt die Ziele und deaktiviert eines, das nicht mehr genutzt wird; niemand löscht eines. Ein Ziel des Kanals E-Mail an eine geheime Adresse hält statt einer Basis-URL diese Adresse. Wie ein Kanal einer anderen App eines nutzt, beschreiben die [Schnittstellen](interfaces.md#versandziele).

## Was ein Versand belegt

Der Hash eines Versands umfasst Betreff und Text, wie Versandbote sie der Warteschlange übergeben hat, und den SHA-256 jedes Anhangs in diesem Augenblick. Die E-Mail-Warteschlange fügt danach Fußzeile und Signatur des Kontos hinzu, sodass der Hash nicht die Bytes auf der Leitung umfasst. Eine E-Mail in der Warteschlange oder eine versendete E-Mail ist keine zugegangene: Der Datensatz zeigt, was dem Kanal übergeben wurde und was der Kanal gemeldet hat ([Haftungsausschluss](disclaimer.md)).

## Die App entfernen

Ein Versand kann eine Unterlage sein, die ein Unternehmen aufbewahren muss. Das Entfernen der App wird deshalb abgelehnt, solange es Versände gibt. Exportieren Sie sie zuerst; um die App mit ihnen zu entfernen, setzen Sie `versandbote_remove_dispatches` in der Konfiguration der Site auf 1 (`bench --site <site> set-config versandbote_remove_dispatches 1`). Ein Probelauf des Entfernens löscht nichts: Die Zeilen der für Versände erzeugten PDFs gehen in der Transaktion des Entfernens, ihre Dateien auf der Platte erst, wenn sie festgeschrieben ist.
