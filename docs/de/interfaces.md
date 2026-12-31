<!-- translated from docs/en/interfaces.md sha256 8693958d6c5d820ee45ffe26da862e62ec8dc36b6fbcf0702f6af4384c19599b -->
# Schnittstellen

[English](../en/interfaces.md)

Diese Seite ist der Vertrag zwischen Versandbote und den anderen Apps einer Site, Schnittstellenversion 1. Sie nennt, worauf sich andere Apps verlassen dürfen, was Versandbote von anderen Apps liest und was es auf einer Site über seine eigenen DocTypes hinaus ändert. Jede Schnittstelle trägt ihren Stand: **verfügbar** seit der genannten Version, oder **geplant**, das heißt beschlossen, aber noch nicht gebaut, und nichts darf sich darauf verlassen. Eine Änderung an einer Schnittstelle ändert diese Seite im selben Pull Request.

Versandbote importiert keine andere App der Familie, und keine App der Familie importiert Versandbote beim Import ihrer Module. Eine App, die Versandbote nutzt, prüft `"versandbote" in frappe.get_installed_apps()` und sucht die Funktion erst beim Aufruf mit `frappe.get_attr`; eine App, die einen Kanal anbietet, nennt ihn in einem Hook, den Versandbote liest.

## Übersicht

| Schnittstelle | Art | Richtung | Stand |
|---|---|---|---|
| [Ein Dokument versenden](#ein-dokument-versenden) | `versandbote.api.send` | andere Apps rufen Versandbote | verfügbar seit 0.1.0 |
| [Einen fehlgeschlagenen Versand wiederholen](#einen-fehlgeschlagenen-versand-wiederholen) | `versandbote.api.retry` | andere Apps rufen Versandbote | verfügbar seit 0.1.0 |
| [Ein Dokument auf Anfrage erneut senden](#ein-dokument-auf-anfrage-erneut-senden) | `versandbote.api.send_again` | andere Apps rufen Versandbote | verfügbar seit 0.1.0 |
| [Ein Dokument als anderweitig versendet markieren](#ein-dokument-als-anderweitig-versendet-markieren) | `versandbote.api.mark_as_sent` | andere Apps rufen Versandbote | verfügbar seit 0.2.0 |
| [Eine Regel vor dem Versand prüfen](#eine-regel-vor-dem-versand-prüfen) | `versandbote.api.check_rule` | andere Apps rufen Versandbote | verfügbar seit 0.1.0 |
| [Die Versände eines Dokuments](#die-versände-eines-dokuments) | `versandbote.api.dispatches` | andere Apps rufen Versandbote | verfügbar seit 0.1.0 |
| [Die Schnittstelle beschreiben](#die-schnittstelle-beschreiben) | `versandbote.api.describe` | andere Apps rufen Versandbote | verfügbar seit 0.1.0 |
| [Mahnschreiben für Forderungsbote](#mahnschreiben-für-forderungsbote) | Hooks `forderungsbote_dispatch_channels`, `forderungsbote_dispatch_rules`, `versandbote.api.dunning_rules`, `dunning_rule_options`, `rule_title` | Versandbote bietet an, Forderungsbote liest | verfügbar seit 0.1.0 |
| [Einen Kanal anmelden](#einen-kanal-anmelden) | Hook `versandbote_channels` | andere Apps bieten an, Versandbote liest | verfügbar seit 0.1.0 |
| [Der Versanddatensatz](#der-versanddatensatz) | DocType `Dispatch` | andere Apps lesen | verfügbar seit 0.1.0 |
| [Versandziele](#versandziele) | DocType `Dispatch Target`, `versandbote.api.target_endpoint` | Kanäle lesen | verfügbar seit 0.1.0 |
| [Die Lastschrift-Angabe einer Zahlungsweise](#die-lastschrift-angabe-einer-zahlungsweise) | Feld von `Mode of Payment`, beim Namen gelesen | Versandbote liest | verfügbar seit 0.1.0 |
| [Der E-Mail-Dialog](#der-e-mail-dialog) | `override_whitelisted_methods` | Versandbote ändert die Site | verfügbar seit 0.1.0 |

## Ein Dokument versenden

`versandbote.api.send(doctype, name, *, rule=None, channel=None, recipients=None, cc=None, bcc=None, subject=None, message=None, attachments=None, print_format=None, sender_account=None, target=None, ignore_permissions=False)` versendet ein Dokument sofort und gibt sein `Dispatch`-Dokument zurück. Stand: verfügbar seit 0.1.0.

- **Mit einer Regel** (`rule`: der Name einer `Dispatch Rule`): Die Regel bestimmt Empfänger, Absender, Text und Anhänge; keines der anderen optionalen Argumente darf angegeben sein, außer `print_format` bei einer Regel, deren Anhang ein Druckformat ist: Es ersetzt das Druckformat der Regel (oder, wo die Regel keines nennt, das Standard-Druckformat des DocTypes) für diesen Versand und wird an ihm festgehalten, sodass eine Wiederholung dasselbe druckt. Die Regel muss aktiv sein, zum DocType des Dokuments gehören und für das Dokument gelten, das gebucht sein muss, wenn sein DocType sich buchen lässt, und nicht storniert sein darf. Ein Dokument wird von derselben Regel höchstens einmal versendet: Gibt es schon einen Versand dieser Regel und dieses Dokuments, wird er unverändert zurückgegeben, gleich in welchem Status.
- **Mit einem Kanal** (`channel`: der Name eines angemeldeten Kanals, etwa `email`): Die Argumente sagen, was versendet wird. `recipients`, `cc` und `bcc` sind Listen von Adressen; ohne `recipients` gilt der Kontakt des Dokuments, wie der Kanal ihn liest. `subject` und `message` sind der Text (HTML bei E-Mail). `attachments` ist eine Liste von Namen von `File`-Dokumenten, die am Dokument hängen; `print_format` fügt ein PDF des Dokuments in diesem Druckformat hinzu. `sender_account` ist das ausgehende `Email Account` für den E-Mail-Kanal; ohne es versendet das ausgehende Standardkonto von Frappe. `target` ist der Name eines aktiven `Dispatch Target` des Kanals, nötig für einen Kanal, der an eines sendet, und abgelehnt für jeden anderen; eine Regel nennt ihr Ziel selbst. Ein storniertes oder nicht gebuchtes Dokument wird abgelehnt. Jeder Aufruf ist ein neuer Versand.
- Genau eines von `rule` und `channel` ist angegeben.
- **Rechte.** Die Person der Sitzung braucht das Recht `email` am Dokument, es sei denn, der Aufrufer übergibt `ignore_permissions=True` für einen Versand, den er selbst freigegeben hat.
- **Transaktion.** Die Funktion schreibt in der Transaktion des Aufrufers und schließt sie nie ab und rollt sie nie zurück; der Versand und was der Kanal in die Warteschlange gestellt hat, werden zusammen mit der Arbeit des Aufrufers festgeschrieben oder zurückgerollt. Ein Fehler des Kanals wird bis zu einem Sicherungspunkt der Funktion zurückgerollt, als Versand mit dem Status Failed und seinem Fehler festgehalten und zurückgegeben; er wird nicht ausgelöst.
- **Zwei Anfragen zugleich.** Die Funktion sperrt zuerst die Regel. Zwei Aufrufe für dieselbe Regel und dasselbe Dokument im selben Augenblick geben denselben Versand zurück; ein Aufruf, dessen Transaktion die Datenbank gelesen hat, bevor der andere festgeschrieben war, löst stattdessen `frappe.QueryDeadlockError` aus und gibt den vorhandenen Versand zurück, wenn er in einer neuen Transaktion wiederholt wird.
- **Ablehnungen** lösen aus: `frappe.DoesNotExistError` für ein Dokument, eine Regel, einen Kanal oder ein Ziel, das es nicht gibt, `frappe.PermissionError` ohne das Recht und `frappe.ValidationError` für jede andere Anfrage, die sich nicht versenden lässt, etwa eine Regel, deren Bedingung nicht gilt, oder einen Versand ohne Empfänger.
- **Bei der Übergabe** prüft Versandbote Regel und Dokument erneut; eine Regel, die deaktiviert ist oder nicht mehr gilt, ein storniertes Dokument oder ein Entwurf beenden den Versand als `Not Sent` mit dem Grund in `error`.
- **Eine gespeicherte Datei, die noch nicht da ist.** Hängt eine Regel eine Datei an, die in einem Feld des Dokuments gespeichert ist, und ist das Feld noch leer, wird der Versand mit dem Status Waiting zurückgegeben; Versandbote versendet ihn, sobald die Datei angehängt ist, spätestens mit seinem Durchlauf alle fünf Minuten.

## Einen fehlgeschlagenen Versand wiederholen

`versandbote.api.retry(dispatch, *, ignore_permissions=False)` versendet einen Versand mit dem Status Failed erneut, als denselben Versand und nur an die Empfänger, die der Kanal nicht als versendet gemeldet hat, und gibt ihn zurück; der frühere Versuch bleibt im Versand erhalten; ein Versand in einem anderen Status wird unverändert zurückgegeben. Die Funktion braucht das Recht `email` am Dokument des Versands und schreibt wie `send` in der Transaktion des Aufrufers. Erneut gesendet, wird ein Versand einer Regel neu aus der Regel und dem Dokument zusammengestellt, wie sie dann sind. Stand: verfügbar seit 0.1.0.

## Ein Dokument auf Anfrage erneut senden

`versandbote.api.send_again(dispatch, reason, *, ignore_permissions=False)` versendet das Dokument eines Versands absichtlich noch einmal, nachdem dieser Versand abgeschlossen ist (`Sent`, `Failed`, `Unknown` oder `Not Sent`): ein neuer Versand mit der Herkunft `Send Again`, dem Grund `reason` (Pflicht) und einem Verweis auf den ersten in `previous`, neu zusammengestellt aus der Regel oder, ohne Regel, aus dem ersten Versand. Die Funktion braucht das Recht `email` am Dokument und schreibt wie `send` in der Transaktion des Aufrufers. Stand: verfügbar seit 0.1.0.

## Ein Dokument als anderweitig versendet markieren

`versandbote.api.mark_as_sent(rule, doctype, name, reason, *, ignore_permissions=False)` hält fest, dass ein Dokument auf anderem Weg versendet wurde, etwa durch das zuvor genutzte System, sodass die Regel es nie versendet, und gibt die Namen der Versände zurück, die das sagen: einen für das Dokument oder, bei einer Regel mit einem Versand je Anhang, einen für jede angehängte Datei. Jeder hat die Herkunft `Sent Elsewhere`, den Status `Not Sent`, den Grund `reason` (Pflicht) in `error` und die Dateien mit ihrem SHA-256, sodass ein Ziel, das jede Datei nur einmal nimmt, sie als versendet zählt. Ein Versand der Regel, der wartet oder fehlgeschlagen ist, wird zu diesem Datensatz; ein übergebener kommt unverändert zurück. Ein Entwurf lässt sich vor dem Buchen markieren; ein storniertes Dokument, ein Dokument eines anderen DocTypes als dem der Regel und, bei einer Regel mit einem Versand je Anhang, ein Dokument ohne Datei werden abgelehnt. Es braucht das Recht `email` am Dokument und schreibt wie `send` in der Transaktion des Aufrufers. Stand: verfügbar seit 0.2.0.

## Eine Regel vor dem Versand prüfen

`versandbote.api.check_rule(rule, doctype, name=None, *, ignore_permissions=False)` gibt den Ablehnungscode zurück, auf den ein Versand nach der Regel träfe, oder `None`, wenn nichts entgegensteht; es legt nichts an, hält nichts fest, versendet nichts und löst für eine Regel oder ein Dokument, das es nicht beurteilen kann, nie aus: Es antwortet mit einem Code. Ohne `name` prüft es die Regel für den DocType, mit `name` auch für dieses Dokument. Es führt die Funktionen aus, die `send` ausführt, bevor es einen Versand anlegt, und, soweit sie nur lesen, die der Übergabe: Es ermittelt die Empfänger genau wie der Versand, aus dem Kontakt des Dokuments (seine Kontakt-E-Mail, sonst die E-Mail seiner Kontaktperson; bei einer Mahnung zuerst die Kontaktperson), aus dem Feld des Dokuments oder aus den festen Adressen, sodass `no_recipient` einem Aufrufer vor dem Versand sagt, dass ein Dokument keinen Empfänger hat; es prüft die E-Mail-Vorlage der Sprache des Dokuments und die gespeicherten Dateien des Dokuments und seiner verknüpften Dokumente, wie der Versand sie prüft. Mit `name` fragt es wie `send` nach dem Recht `email` am Dokument, außer mit `ignore_permissions=True`, und antwortet ohne es `not_permitted`; keine Ausnahme gehört zu seinem Vertrag. Stand: verfügbar seit 0.1.0.

| Code | Bedeutung | Geprüft |
|---|---|---|
| `rule_unknown` | es gibt keine Versandregel dieses Namens, etwa eine gelöschte, die eine andere App noch nennt | immer |
| `document_unknown` | den DocType gibt es nicht oder, mit `name`, kein Dokument dieses Namens darin, etwa ein inzwischen gelöschtes | immer |
| `not_permitted` | die Person darf das Dokument nicht per E-Mail senden, ohne `ignore_permissions=True` | mit `name` |
| `rule_sends_by_itself` | das Ereignis der Regel versendet von selbst (Buchen), sodass ein Aufrufer, der den Zeitpunkt des Versands entscheidet, sie nicht nutzen darf | immer |
| `another_rule_sends_by_itself` | eine andere aktive Regel versendet dieselben Dokumente von selbst beim Buchen, sodass sie zweimal hinausgingen; `rules_sending_by_itself` nennt sie | immer |
| `rule_disabled` | die Regel ist deaktiviert | immer |
| `rule_other_doctype` | die Regel gehört zu einem anderen DocType | immer |
| `template_not_html` | eine E-Mail-Vorlage der Regel ist nicht im HTML-Modus | immer |
| `template_other_doctype` | eine E-Mail-Vorlage der Regel nennt einen anderen DocType | immer |
| `document_cancelled` | das Dokument ist storniert | mit `name` |
| `document_draft` | das Dokument lässt sich buchen und ist nicht gebucht | mit `name` |
| `rule_does_not_apply` | Unternehmen, Rückgaben-Einstellung oder Bedingung der Regel gelten nicht für das Dokument | mit `name` |
| `document_before_start` | das Dokument ist aus der Zeit vor dem Tag, an dem die Regel beginnt | mit `name` |
| `condition_error` | die Bedingung der Regel lässt sich für das Dokument nicht auswerten | mit `name` |
| `channel_unknown` | keine installierte App bietet den Kanal der Regel an | mit `name` |
| `no_recipient` | die Regel findet keinen Empfänger für das Dokument | mit `name` |
| `recipient_invalid` | ein Empfänger, CC oder BCC des E-Mail-Kanals ist keine E-Mail-Adresse | mit `name` |
| `stored_file_missing` | eine gespeicherte Datei, die die Regel anhängt, des Dokuments oder eines verknüpften Dokuments, ist noch nicht angehängt | mit `name` |
| `linked_document_cancelled` | ein verknüpftes Dokument, dessen Datei die Regel anhängt, ist storniert | mit `name` |
| `linked_document_not_readable` | die Person darf ein verknüpftes Dokument, dessen Datei die Regel anhängt, nicht lesen | mit `name` |
| `stored_file_changed` | eine gespeicherte Datei ist nicht die, die ein Versand ihres Dokuments zuvor übergeben hat | mit `name` |
| `stored_pdf_too_large` | ein gespeichertes PDF muss eine E-Rechnung tragen und ist zu groß zum Öffnen | mit `name` |
| `einvoice_missing` | ein gespeichertes PDF muss eine E-Rechnung tragen und trägt keine | mit `name` |
| `file_type_not_accepted` | eine gespeicherte Datei ist, nach ihrem Inhalt beurteilt, von keinem Typ, den die Regel annimmt | mit `name` |
| `file_too_large` | eine gespeicherte Datei ist größer, als die Regel annimmt | mit `name` |
| `attachments_too_large` | die gespeicherten Dateien sind zusammen größer, als eine E-Mail tragen darf (20 MB) | mit `name` |

`rule_sends_by_itself` und `another_rule_sends_by_itself` gelten für jeden DocType, sodass eine Regel auf Anfrage neben einer Regel (oder Vorlage), die dieselben Dokumente beim Buchen versendet, Schwester-Apps verweigert wird, was beabsichtigt ist; sie gelten für Aufrufer, die selbst entscheiden, wann ein Dokument hinausgeht, etwa Forderungsbote für eine Stufe, die auf Bestätigung versendet; `send` selbst versendet nach einer solchen Regel weiterhin, wenn darum gebeten, wie Nach Regel senden im Desk. `versandbote.api.rules_sending_by_itself(rule, doctype=None, name=None, *, ignore_permissions=False)` gibt die anderen Regeln als `[{"name": ..., "title": ...}]` zurück, für ein Dokument, wenn `doctype` und `name` angegeben sind; für ein Dokument, das die Person nicht lesen darf, gibt es eine leere Liste zurück, da es etwas über das Dokument verrät, ob die Bedingung einer anderen Regel gilt. Server-Code, der den Versand bereits entschieden hat, etwa eine Automatisierung von Forderungsbote, die `check_rule` mit `ignore_permissions=True` aufruft, gibt hier ebenfalls `ignore_permissions=True` mit. `send` lehnt `rule_other_doctype` und den Zustand des Dokuments (`document_cancelled`, `document_draft`, `rule_disabled`, `rule_does_not_apply`) ab, indem es auslöst, bevor es einen Versand anlegt; auf die anderen Codes trifft es bei der Übergabe, wo sie den Versand mit dem Grund fehlschlagen lassen oder ihn, bei `stored_file_missing`, warten lassen. Eine bestandene Prüfung ist kein Versprechen: Eine Vorlage, die einen leeren Wert ausgibt, ein Ausdruck über der Grenze, der Kanal selbst oder eine Änderung zwischen Prüfung und Versand können den Versand noch fehlschlagen lassen.

## Die Versände eines Dokuments

`versandbote.api.dispatches(doctype, name, *, ignore_permissions=False)` gibt je Versand des Dokuments ein Dict zurück, den neuesten zuerst: `name`, `rule` (oder `None`), `rule_title` (der lesbare Name der Regel oder `None`), `channel`, `origin`, `status` (einer von `Waiting`, `Queued`, `Sent`, `Failed`, `Unknown`, `Not Sent`, wie [der Versanddatensatz](#der-versanddatensatz) sie beschreibt) und `modified`, die Zeit seiner letzten Änderung. Ein Aufrufer fragt damit, ob ein Dokument hinausgegangen ist, etwa vor einer späteren Mahnstufe, ohne die Tabellen der App zu lesen. Es braucht das Recht, das Dokument zu lesen, wie das Lesen seiner Versände, außer mit `ignore_permissions=True` für Server-Code, der die Entscheidung trägt; es schreibt nichts. Stand: verfügbar seit 0.1.0.

## Die Schnittstelle beschreiben

`versandbote.api.describe()` gibt `{"app": "versandbote", "version": ..., "interface": 1, "functions": [...]}` zurück: die Version der App, die Version dieser Schnittstelle, die sich nur mit einer inkompatiblen Änderung ändert, und die Namen der Funktionen von `versandbote.api`, die diese Seite beschreibt. Ein Aufrufer prüft diese, statt Signaturen auszuprobieren. Stand: verfügbar seit 0.1.0.

## Mahnschreiben für Forderungsbote

Die Forderungs-App Forderungsbote lässt jede Mahnstufe nennen, was mit einer Mahnung geschieht; eine Aktion einer Stufe kann einen Kanal und eine Versandregel nennen. Versandbote erklärt beides in seiner `hooks.py`, die Forderungsbote liest; keine der Apps importiert die andere. Stand: verfügbar seit 0.1.0.

- **`forderungsbote_dispatch_channels = ["email"]`**: die Kanäle, die Versandbote für eine Aktion einer Stufe anbietet.
- **`forderungsbote_dispatch_rules = "versandbote.api.dunning_rules"`**: `versandbote.api.dunning_rules(dunning_type=None)` gibt die Namen der aktiven Versandregeln für `Dunning` zurück, die auf Anfrage versenden (Ereignis Von Hand); eine Regel, die von selbst beim Buchen versendet, wird nie angeboten, da sie jede Mahnung versenden würde, was auch immer ihre Stufe entscheidet. Mit einer Mahnart lässt es die Regeln eines anderen Unternehmens als das der Mahnart aus; eine Regel mit Bedingung bleibt in der Liste, weil eine Bedingung je Mahnung beurteilt wird, was `check_rule(rule, "Dunning", name)` beantwortet.
- **Der anzuzeigende Name** (`versandbote.api.rule_title(rule)`). Eine Regel ist mit einem Hash benannt; ihr lesbarer Name ist das Feld `title` von `Dispatch Rule`, das der Desk in Verweisen zeigt. `rule_title` gibt ihn jedem zurück, der die Regel lesen darf oder Dokumente ihres DocTypes und, wo die Regel ein Unternehmen nennt, dieses Unternehmen (ein Accounts User, der Mahnungen liest, sieht die Titel der Regeln für Mahnungen der Unternehmen, die er lesen darf), und `None` für eine unbekannte Regel, eine Regel, deren DocType es nicht mehr gibt, oder jeden anderen; es löst nichts aus. `dunning_rule_options` und `rules_sending_by_itself` listen nur die Regeln, deren Titel die Person so sehen darf, und `rules_sending_by_itself` antwortet `[]` für eine unbekannte Regel, einen unbekannten DocType oder ein unbekanntes Dokument. `dispatches` gibt ihn mit jedem Versand als `rule_title` zurück. `versandbote.api.dunning_rule_options(dunning_type=None)` gibt die Regeln von `dunning_rules` mit ihren Titeln als Optionen eines Felds zurück, `[{"value": name, "label": title}]`; `dunning_rules` und `check_rule` geben weiterhin Namen und Codes zurück, wie mit der Forderungs-App vereinbart.
- **Versand.** Forderungsbote oder eine Person versendet eine Mahnung mit `send("Dunning", name, rule=rule)` und gibt `print_format` mit, wenn die Aktion der Stufe eines nennt. Dieselbe Regel und Mahnung ergeben denselben Versand, wie oft auch immer aufgerufen; das Formular der Mahnung zeigt ihn wie das Formular einer Rechnung.
- **Die Vorlage „Mahnung per E-Mail auf Anfrage“** legt eine solche Regel an ([Versand](sending.md#die-vorlage-mahnung-per-e-mail-auf-anfrage)).

## Einen Kanal anmelden

Eine App bietet einen Kanal an, indem sie in ihrer `hooks.py` ein Objekt nennt: `versandbote_channels = ["<app>.<modul>.CHANNEL"]`. Versandbote liest `frappe.get_hooks("versandbote_channels")` und löst jeden Eintrag erst beim Versenden mit `frappe.get_attr` auf, sodass die App, die den Kanal anbietet, nichts von Versandbote importiert. Versandbote bietet seine eigenen Kanäle, `email`, `http` und `secret_email`, auf dieselbe Weise an. Stand: verfügbar seit 0.1.0, die Attribute `uses_recipients` und `hands_over_once` und was zu ihnen gehört seit 0.2.0.

Das Objekt hat diese Attribute:

| Attribut | Typ | Bedeutung |
|---|---|---|
| `name` | str | der Schlüssel des Kanals, Kleinbuchstaben, Ziffern und `_`, eindeutig auf der Site, etwa `email`; er steht in Regeln und Versänden und ändert sich nie |
| `label` | str | der englische Name, den der Desk zeigt und übersetzt, etwa `E-Mail` |
| `uses_target` | bool | ob ein Versand über den Kanal ein `Dispatch Target` nennt |
| `uses_recipients` | bool, wahlweise | ob ein Versand Empfänger hat; ab Werk `True`. Mit `False` geht die Nachricht nur an ihr Ziel, und eine Regel oder ein Aufruf mit Empfängern wird abgelehnt |
| `hands_over_once` | bool, wahlweise | ob sich nicht zurückrollen lässt, was `send` tut, etwa eine Anfrage an einen Dienst; ab Werk `False`. Mit `True` wird der Versand in einem eigenen Job übergeben, vor Beginn von `send` als `Unknown` festgehalten und bleibt es, wenn `send` auslöst; nur eine Antwort ändert ihn, und nichts wiederholt ihn von selbst |
| `send(message)` | aufrufbar | übergibt dem Kanal eine Nachricht und gibt ein Dict zurück (unten); löst aus, wenn es nicht geht |
| `status(reference_type, reference_name)` | aufrufbar | der Status einer früher übergebenen Nachricht: ein Dict (unten), oder `None`, solange sich nichts geändert hat |
| `contact(document)` | aufrufbar | die Empfänger, die der Kanal dem Kontakt eines Dokuments entnimmt, als Liste von Zeichenketten; eine leere Liste, wenn es keine gibt |

`message` ist ein Dict: `dispatch` (der Name des Versands), `document_type`, `document_name`, `recipients`, `cc` und `bcc` (Listen von str; ein erneut gesendeter Versand nennt nur die Empfänger, die nicht als versendet gemeldet sind), `email_template` (str oder `None`), `subject` (str), `message` (str, HTML), `attachments` (Liste von Dicts mit `file`, dem Namen der `File`, `file_name`, `sha256`, dem SHA-256 ihres Inhalts in hexadezimalen Kleinbuchstaben, und `size` in Bytes), `sender_account` und `sender_name` (str oder `None`) und `target` (der Name des `Dispatch Target`, an das die Nachricht geht, bei einem Kanal mit `uses_target`, sonst `None`). Es trägt außerdem `key`, einen Text, der bei jedem Versuch des Versands gleich ist und sich von jedem anderen unterscheidet, für einen Dienst, der eine Wiederholung erkennt, `request` (ein Dict mit `body`, `path`, `file_field` und `fields` einer Regel des HTTP-Kanals, sonst `None`) und in jedem Anhang `source_sha256`, den SHA-256 der gespeicherten Datei, wo aus einem Foto ein PDF wurde, sonst denselben wie `sha256`.

`send` gibt ein Dict mit `status` (`"Queued"`, `"Sent"` oder, mit einem `error`, der sagt warum, `"Failed"`, wenn nichts hinausging, und `"Unknown"`, wenn es niemand sagen kann), `reference_type` und `reference_name` (DocType und Name des eigenen Datensatzes des Kanals zur Nachricht, etwa ein `Email Queue`, oder `None`) und wahlweise `response`, einen kurzen Text der Antwort des Dienstes ohne Geheimnisse, `sender_account` zurück, dem Konto, das der Kanal benutzt hat, `communication`, dem Namen einer `Communication`, die er angelegt hat, und `recipients`, einem Dict jeder Adresse, die der Kanal ausgelassen hat, mit dem Status `"Failed"`. `status` gibt ein Dict mit `status` (`"Queued"`, `"Sent"`, `"Failed"` oder `"Unknown"`, Letzteres, wenn der eigene Datensatz des Kanals verschwunden ist), wahlweise `error` (str) und wahlweise `recipients` zurück, einem Dict jeder Adresse mit ihrem Status (`"Queued"`, `"Sent"`, `"Failed"` oder `"Unknown"`). Versandbote prüft beide Formen und hält einen Kanal, der anders antwortet, als fehlgeschlagen fest.

## Der Versanddatensatz

Jeder Versand hinterlässt ein `Dispatch`-Dokument mit dem Namen `DSP-00001` und so fort. Andere Apps lesen es beim Namen; nur Versandbote schreibt es, und niemand löscht es. Ein Dokument, das ein Versand nennt, lässt sich nicht löschen, solange es den Versand gibt, weil Frappe ein Dokument behält, auf das ein anderes verweist. Wer das Dokument lesen darf, darf seine Versände lesen, und sonst niemand (die Hooks `has_permission` und `permission_query_conditions` von Versandbote); eine Liste der Versände lässt die Dokumenttypen aus, die die Person nur mit einer Einschränkung liest ([Versand](sending.md#rollen)). Stand: verfügbar seit 0.1.0.

| Feld | Bedeutung |
|---|---|
| `document_type`, `document_name` | das versendete Dokument |
| `rule` | die `Dispatch Rule`, nach der es versendet wurde, leer bei einem Versand über einen Kanal |
| `channel` | der Name des Kanals |
| `target` | das `Dispatch Target`, an das er ging, bei einem Kanal, der an eines sendet |
| `origin` | `Rule`, `Request` (ein Versand über einen Kanal), `E-Mail Dialog`, `Send Again` oder `Sent Elsewhere` |
| `status` | `Waiting`, `Queued`, `Sent`, `Failed`, `Unknown` oder `Not Sent` ([Versand](sending.md#status)) |
| `error` | warum der Versand fehlgeschlagen ist oder nicht versendet wurde |
| `test_mode` | 1 bei einem Versand einer Regel im Testbetrieb: Es ging nichts hinaus |
| `file` | die eine `File`, die er sendet, bei einer Regel mit einem Versand je Anhang |
| `request` | was eine HTTP-Anfrage außer der Datei trug, als JSON ohne Zugangsdaten |
| `previous`, `reason` | bei einem erneuten Senden auf Anfrage: der erste Versand und der Grund |
| `sender_account` | das ausgehende `Email Account` |
| `recipients` | Untertabelle `Dispatch Recipient`: `kind` (`To`, `CC`, `BCC`), `address`, `status` und `postal_address`, ein Verweis auf eine `Address` für einen Kanal, der Briefe versendet |
| `email_template` | das `Email Template`, aus dem Betreff und Text erzeugt wurden |
| `subject`, `message` | Betreff und Text genau so, wie sie dem Kanal übergeben wurden; die E-Mail-Warteschlange fügt danach Fußzeile und Signatur hinzu |
| `communication` | die `Communication` in der Zeitleiste des Dokuments, bei einer E-Mail |
| `attachments` | Untertabelle `Dispatch Attachment`: `file`, `file_name`, `sha256`, `source_sha256` (der gespeicherten Datei, wo ein Foto als PDF hinausging) und `size`, erhoben bei der Übergabe der Nachricht |
| `content_hash` | der SHA-256 über Betreff, Text und die Hashes der Anhänge |
| `attempts` | Untertabelle `Dispatch Attempt`, eine Zeile je Übergabe: `attempted_on`, `status`, `reference_type` und `reference_name` (der eigene Datensatz des Kanals, etwa der Eintrag der `Email Queue`), `content_hash`, `error`, `response` (die kurze Antwort eines Dienstes) sowie `subject`, `message`, `recipients` und `attachments`, wie dieser Versuch sie übergeben hat |
| `queued_on`, `sent_on` | wann die Nachricht dem Kanal zuletzt übergeben wurde und wann der Kanal sie als versendet gemeldet hat |

## Versandziele

Ein `Dispatch Target` hält einen Endpunkt, an den ein Kanal sendet: einen Titel, den Kanal, zu dem es gehört, eine Basis-URL, die Art der Authentifizierung mit ihren Feldern, ein Geheimnis in einem verschlüsselten Passwortfeld und einen Schalter Deaktiviert. Es ist der Ort, an dem ein Kanal, der Dokumente an einen Dienst übergibt, etwa ein Anbieter für Briefe per Post oder eine Übergabe über HTTP, sein Konto hält. Die Arten der Authentifizierung sind `No Authentication`, `Header Secret` (ein Header-Name, das Geheimnis ist sein Wert), `Basic` (ein Benutzername, das Geheimnis ist das Passwort) und `OAuth2 Client Credentials` (eine Token-URL, eine Client-ID und wahlweise ein Scope, das Geheimnis ist das Client-Geheimnis); ein Kanal, der eine andere Art braucht, würde dem Ziel Felder hinzufügen. Stand: verfügbar seit 0.1.0; die Kanäle `http` und `secret_email`, `allow_http`, `secret_address` und `once_per_file` seit 0.2.0. Ein Ziel von `secret_email` hält eine E-Mail-Adresse im verschlüsselten Feld `secret_address` und keine Basis-URL; `once_per_file` verhindert, dass eine Datei mit demselben Inhalt zweimal an das Ziel geht ([Versand](sending.md#ein-versand-je-anhang)).

- **Wer es pflegt.** Der Versandbote Manager und der System Manager legen Ziele an und ändern sie; niemand löscht eines, es wird stattdessen deaktiviert, und eine Regel oder ein Versand, der darauf verweist, behält es. Sonst liest es niemand.
- **Was das Speichern prüft.** Die Basis-URL und die Token-URL sind `https`-Adressen oder, wo das Ziel es erlaubt, `http`-Adressen zu einem internen Host, mit Host und ohne Benutzer, Passwort, Abfrage oder Fragment; ein Header-Name ist ein HTTP-Token (RFC 9110); jede Art der Authentifizierung hat die Felder und das Geheimnis, die sie braucht, und ein Ziel ohne Authentifizierung hält kein Geheimnis. Keine Meldung wiederholt die Adresse oder den Header.
- **Das Geheimnis** liegt verschlüsselt außerhalb der Tabelle, wie Frappe jedes Passwortfeld hält, wird in keiner Liste gezeigt, und der Änderungsverlauf hält an seiner Stelle Sternchen. Ein System Manager kann es dennoch über die eigenen Methoden von Frappe für Passwörter lesen, wie bei jedem Passwortfeld; wer System Manager sein darf, dem wird es anvertraut. Bevor ein Fehlertext eines Versands im Versand oder im Fehlerprotokoll gespeichert wird, maskiert Versandbote darin das Geheimnis des Ziels dieses Versands und entschlüsselt nur dieses: wie es ist, URL-kodiert, in JSON maskiert und bei Basic den Header-Wert (base64 von Benutzer:Geheimnis). Ein Token oder ein anderer Wert, den der Kanal während der Übergabe oder bei seiner Antwort auf `status` erhält, etwa ein OAuth2-Zugriffstoken, wird nur maskiert, wenn der Kanal ihn mit `versandbote.api.mask(value)` anmeldet, erst beim Aufruf gesucht wie `target_endpoint`; die Anmeldung gilt bis zum Ende dieses Schritts, einschließlich der Ablaufverfolgung, die der Durchlauf dafür schreibt, und wird außerhalb eines solchen Schritts ignoriert. Werte unter vier Zeichen werden nicht maskiert, und ein Geheimnis, das der Kanal auf andere Weise umformt, wird nicht erkannt. Das Entfernen der App löscht die verschlüsselten Werte mit der Tabelle.
- **Wie ein Kanal-Anbieter es nutzt.** Der Kanal setzt `uses_target = True`. Eine Regel des Kanals und jeder Aufruf von `send` über ihn müssen ein aktives Ziel dieses Kanals nennen; Versandbote lehnt alles andere ab, bevor es die Nachricht übergibt, und gibt den Namen als `message["target"]` weiter. Der Kanal liest den Endpunkt auf dem Server mit `versandbote.api.target_endpoint(name)`, erst beim Aufruf mit `frappe.get_attr` gesucht, das `base_url`, `authentication`, `header_name`, `username`, `token_url`, `client_id`, `scope` und `secret` zurückgibt und ein deaktiviertes Ziel ablehnt. Der Kanal sendet nur an Adressen an oder unter der Basis-URL, verglichen an einer Grenze von Schema, Host, Port und Pfad, sodass `https://archive.example.com` kein Präfix von `https://archive.example.com.example.net` ist; `versandbote.core.targets.within(base_url, url)` macht diesen Vergleich. Er protokolliert das Geheimnis nie und gibt es nie in seiner Antwort zurück, die der Versand festhält.

## Die Lastschrift-Angabe einer Zahlungsweise

Versandbote liest, was die Schwester-App Forderungsbote an ERPNext anfügt: das Häkchen `sepa_direct_debit` an `Mode of Payment`, das eine Zahlungsweise als per SEPA-Lastschrift eingezogen erklärt, und das Mandat `sepa_mandate` an `Sales Invoice`. Ist Forderungsbote installiert, fragt es `forderungsbote.api.is_sepa_direct_debit(mode_of_payment)`, erst beim Aufruf gesucht; gibt es diese Funktion im installierten Stand nicht oder lehnt sie die sendende Person mangels Rechten an Mode of Payment ab, und ohne Forderungsbote, liest es das Häkchen beim Namen, wenn es das gibt, ohne Rücksicht auf die Rechte der sendenden Person, da die Formulierung keinen Datensatz einer Zahlungsweise offenlegt. Es legt keines der Felder selbst an und gibt Vorlagen die Variable `payment_wording`: `settled`, wenn auf das Dokument nichts mehr offen ist, `direct_debit`, wenn jede Zeile seines Zahlungsplans mit einem Betrag eine per Lastschrift eingezogene Zahlungsweise hat und das Dokument ein Mandat nennt, `neutral`, wenn es kein Mandat nennt oder es die Angabe auf der Site nicht gibt, und sonst `transfer`. Stand: verfügbar seit 0.1.0.

## Der E-Mail-Dialog

Damit der E-Mail-Dialog des Desks die gespeicherte Datei eines Dokuments statt eines neuen Drucks versendet, umhüllt Versandbote Frappes freigegebene Methode `frappe.core.doctype.communication.email.make` über den Hook `override_whitelisted_methods`. Frappe ruft die letzte Überschreibung einer Methode auf, die die installierten Apps nennen; Versandbote gibt jeden Aufruf an die Überschreibung einer App weiter, die in den Hooks vor ihr steht, sonst an die Methode von Frappe, sodass eine frühere Überschreibung weiter wirkt; eine App, die nach Versandbote steht, übernimmt die Methode von ihr. Die Hülle führt zuerst Frappes Prüfung des Rechts `email` aus, nimmt dieselben HTTP-Methoden an wie die Methode von Frappe, gibt jedes Argument unverändert weiter und berührt nur `print_format`, `print_html` und `attachments`, und lehnt einen Entwurf ab, für den eine solche Regel gilt; sie berührt sie nur für ein gebuchtes Dokument oder eines, dessen Typ sich nicht buchen lässt, für das eine Regel mit „Gespeicherte Datei aus dem E-Mail-Dialog senden“ gilt; ein solcher Versand hinterlässt einen Versanddatensatz mit der Herkunft `E-Mail Dialog`. Sie umfasst Aufrufer der Methode über HTTP, etwa den E-Mail-Dialog des Desks, nicht die Benachrichtigung von Frappe, die automatische Wiederholung oder direkte Aufrufe in Python ([Versand](sending.md#der-e-mail-dialog)). Stand: verfügbar seit 0.1.0.
