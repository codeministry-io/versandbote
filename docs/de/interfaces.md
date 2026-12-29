<!-- translated from docs/en/interfaces.md sha256 81c489f311ad372a4f8b0e7ff20bf00f7740e2c43d13ad6d557bc86450d8bcfa -->
# Schnittstellen

[English](../en/interfaces.md)

Diese Seite ist der Vertrag zwischen Versandbote und den anderen Apps einer Site, Schnittstellenversion 1. Sie nennt, worauf sich andere Apps verlassen dürfen, was Versandbote von anderen Apps liest und was es auf einer Site über seine eigenen DocTypes hinaus ändert. Jede Schnittstelle trägt ihren Stand: **verfügbar** seit der genannten Version, oder **geplant**, das heißt beschlossen, aber noch nicht gebaut, und nichts darf sich darauf verlassen. Eine Änderung an einer Schnittstelle ändert diese Seite im selben Pull Request.

Versandbote importiert keine andere App der Familie, und keine App der Familie importiert Versandbote beim Import ihrer Module. Eine App, die Versandbote nutzt, prüft `"versandbote" in frappe.get_installed_apps()` und sucht die Funktion erst beim Aufruf mit `frappe.get_attr`; eine App, die einen Kanal anbietet, nennt ihn in einem Hook, den Versandbote liest.

## Übersicht

| Schnittstelle | Art | Richtung | Stand |
|---|---|---|---|
| [Ein Dokument versenden](#ein-dokument-versenden) | `versandbote.api.send` | andere Apps rufen Versandbote | geplant |
| [Einen fehlgeschlagenen Versand wiederholen](#einen-fehlgeschlagenen-versand-wiederholen) | `versandbote.api.retry` | andere Apps rufen Versandbote | geplant |
| [Einen Kanal anmelden](#einen-kanal-anmelden) | Hook `versandbote_channels` | andere Apps bieten an, Versandbote liest | geplant |
| [Der Versanddatensatz](#der-versanddatensatz) | DocType `Dispatch` | andere Apps lesen | geplant |
| [Versandziele](#versandziele) | DocType `Dispatch Target`, `versandbote.api.target_endpoint` | Kanäle lesen | geplant |
| [Die Lastschrift-Angabe einer Zahlungsweise](#die-lastschrift-angabe-einer-zahlungsweise) | Feld von `Mode of Payment`, beim Namen gelesen | Versandbote liest | geplant |
| [Der E-Mail-Dialog](#der-e-mail-dialog) | `override_whitelisted_methods` | Versandbote ändert die Site | geplant |

## Ein Dokument versenden

`versandbote.api.send(doctype, name, *, rule=None, channel=None, recipients=None, bcc=None, subject=None, message=None, attachments=None, print_format=None, sender_account=None, target=None, ignore_permissions=False)` versendet ein Dokument sofort und gibt sein `Dispatch`-Dokument zurück. Stand: geplant.

- **Mit einer Regel** (`rule`: der Name einer `Dispatch Rule`): Die Regel bestimmt Empfänger, Absender, Text und Anhänge; keines der anderen optionalen Argumente darf angegeben sein. Die Regel muss aktiv sein, zum DocType des Dokuments gehören, und ihre Bedingung muss für das Dokument gelten. Ein Dokument wird von derselben Regel höchstens einmal versendet: Gibt es schon einen Versand dieser Regel und dieses Dokuments, wird er unverändert zurückgegeben, gleich in welchem Status.
- **Mit einem Kanal** (`channel`: der Name eines angemeldeten Kanals, etwa `email`): Die Argumente sagen, was versendet wird. `recipients` ist eine Liste von Adressen; ohne sie gilt der Kontakt des Dokuments, wie der Kanal ihn liest. `subject` und `message` sind der Text (HTML bei E-Mail). `attachments` ist eine Liste von Namen von `File`-Dokumenten, die am Dokument hängen; `print_format` fügt ein PDF des Dokuments in diesem Druckformat hinzu. `sender_account` ist das ausgehende `Email Account` für den E-Mail-Kanal. `target` ist der Name eines `Dispatch Target` für einen Kanal, der eines braucht. Jeder Aufruf ist ein neuer Versand.
- Genau eines von `rule` und `channel` ist angegeben.
- **Rechte.** Die Person der Sitzung braucht das Recht `email` am Dokument, es sei denn, der Aufrufer übergibt `ignore_permissions=True` für einen Versand, den er selbst freigegeben hat.
- **Transaktion.** Die Funktion schreibt in der Transaktion des Aufrufers und schließt sie nie ab und rollt sie nie zurück; der Versand und was der Kanal in die Warteschlange gestellt hat, werden zusammen mit der Arbeit des Aufrufers festgeschrieben oder zurückgerollt. Ein Fehler des Kanals wird bis zu einem Sicherungspunkt der Funktion zurückgerollt, als Versand mit dem Status Failed und seinem Fehler festgehalten und zurückgegeben; er wird nicht ausgelöst.
- **Ablehnungen** lösen aus: `frappe.DoesNotExistError` für ein Dokument, eine Regel, einen Kanal oder ein Ziel, das es nicht gibt, `frappe.PermissionError` ohne das Recht und `frappe.ValidationError` für jede andere Anfrage, die sich nicht versenden lässt, etwa eine Regel, deren Bedingung nicht gilt, oder einen Versand ohne Empfänger.
- **Eine gespeicherte Datei, die noch nicht da ist.** Hängt eine Regel eine Datei an, die in einem Feld des Dokuments gespeichert ist, und ist das Feld noch leer, wird der Versand mit dem Status Waiting zurückgegeben; Versandbote versendet ihn, sobald die Datei angehängt ist.

## Einen fehlgeschlagenen Versand wiederholen

`versandbote.api.retry(dispatch, *, ignore_permissions=False)` versendet einen Versand mit dem Status Failed erneut, als denselben Versand, und gibt ihn zurück; ein Versand in einem anderen Status wird unverändert zurückgegeben. Die Funktion braucht das Recht `email` am Dokument des Versands und schreibt wie `send` in der Transaktion des Aufrufers. Stand: geplant.

## Einen Kanal anmelden

Eine App bietet einen Kanal an, indem sie in ihrer `hooks.py` ein Objekt nennt: `versandbote_channels = ["<app>.<modul>.CHANNEL"]`. Versandbote liest `frappe.get_hooks("versandbote_channels")` und löst jeden Eintrag erst beim Versenden mit `frappe.get_attr` auf, sodass die App, die den Kanal anbietet, nichts von Versandbote importiert. Stand: geplant.

Das Objekt hat diese Attribute:

| Attribut | Typ | Bedeutung |
|---|---|---|
| `name` | str | der Schlüssel des Kanals, Kleinbuchstaben, Ziffern und `_`, eindeutig auf der Site, etwa `email`; er steht in Regeln und Versänden und ändert sich nie |
| `label` | str | der englische Name, den der Desk zeigt und übersetzt, etwa `E-Mail` |
| `uses_target` | bool | ob ein Versand über den Kanal ein `Dispatch Target` nennt |
| `send(message)` | aufrufbar | übergibt dem Kanal eine Nachricht und gibt ein Dict zurück (unten); löst aus, wenn es nicht geht |
| `status(reference_type, reference_name)` | aufrufbar | der Status einer früher übergebenen Nachricht: ein Dict (unten), oder `None`, solange sich nichts geändert hat |
| `contact(document)` | aufrufbar | die Empfänger, die der Kanal dem Kontakt eines Dokuments entnimmt, als Liste von Zeichenketten; eine leere Liste, wenn es keine gibt |

`message` ist ein Dict: `dispatch` (der Name des Versands), `document_type`, `document_name`, `recipients` (Liste von str), `bcc` (Liste von str), `subject` (str), `message` (str), `attachments` (Liste von Dicts mit `file`, dem Namen der `File`, `file_name` und `sha256`, dem SHA-256 ihres Inhalts in hexadezimalen Kleinbuchstaben), `sender_account` (str oder `None`) und `target` (str oder `None`).

`send` gibt ein Dict mit `status` (`"Queued"` oder `"Sent"`), `reference_type` und `reference_name` (DocType und Name des eigenen Datensatzes des Kanals zur Nachricht, etwa ein `Email Queue`, oder `None`) und wahlweise `sender_account` zurück, dem Konto, das der Kanal benutzt hat. `status` gibt ein Dict mit `status` (`"Queued"`, `"Sent"` oder `"Failed"`) und wahlweise `error` (str) zurück. Versandbote prüft beide Formen und hält einen Kanal, der anders antwortet, als fehlgeschlagen fest.

## Der Versanddatensatz

Jeder Versand hinterlässt ein `Dispatch`-Dokument. Andere Apps lesen es beim Namen; nur Versandbote schreibt es, und niemand löscht es. Stand: geplant.

| Feld | Bedeutung |
|---|---|
| `document_type`, `document_name` | das versendete Dokument |
| `rule` | die `Dispatch Rule`, nach der es versendet wurde, leer bei einem Versand über einen Kanal |
| `channel` | der Name des Kanals |
| `status` | `Waiting` (auf eine gespeicherte Datei), `Queued`, `Sent` oder `Failed` |
| `recipients`, `bcc` | die Adressen, eine je Zeile |
| `sender_account` | das ausgehende `Email Account` |
| `subject`, `message` | der Text, wie er versendet wurde |
| `attachments` | eine Zeile je Anhang: sein SHA-256 und sein Dateiname |
| `content_hash` | der SHA-256 über Betreff, Nachricht und die Hashes der Anhänge |
| `reference_type`, `reference_name` | der eigene Datensatz des Kanals zur Nachricht, etwa der Eintrag in der `Email Queue` |
| `queued_on`, `sent_on` | wann die Nachricht dem Kanal übergeben wurde und wann der Kanal sie als versendet gemeldet hat |
| `error` | warum der Versand fehlgeschlagen ist |
| `attempts` | wie oft die Nachricht dem Kanal übergeben wurde |

## Versandziele

Ein `Dispatch Target` hält einen Endpunkt, an den ein Kanal sendet, mit einem verschlüsselten Geheimnis. Ein Kanal mit `uses_target` liest ein Ziel mit `versandbote.api.target_endpoint(name)`, das die Basis-URL, den Header-Namen und das Geheimnis zurückgibt, nur auf dem Server. Stand: geplant.

## Die Lastschrift-Angabe einer Zahlungsweise

Versandbote liest ein Feld, das die Schwester-App Forderungsbote an ERPNexts `Mode of Payment` anfügt: das Häkchen, das eine Zahlungsweise als per SEPA-Lastschrift eingezogen erklärt. Versandbote liest es beim Namen und nur, wenn es das Feld gibt, und gibt Vorlagen die Variable `payment_wording`: `direct_debit`, wenn jede Zeile des Zahlungsplans des Dokuments eine Zahlungsweise mit gesetztem Häkchen hat, sonst `transfer`, und `neutral`, wenn es das Feld auf der Site nicht gibt. Stand: geplant.

## Der E-Mail-Dialog

Damit der E-Mail-Dialog des Desks die gespeicherte Datei eines Dokuments statt eines neuen Drucks versendet, umhüllt Versandbote Frappes freigegebene Methode `frappe.core.doctype.communication.email.make` über den Hook `override_whitelisted_methods`. Nur eine App einer Site kann eine Methode überschreiben; eine App, die dieselbe Methode überschreibt, steht im Konflikt mit Versandbote. Stand: geplant.
