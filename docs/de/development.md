<!-- translated from docs/en/development.md sha256 434d9e6fa2c014b87b9db976617714c5d5e084e10f955e7080bc12afe26d01dd -->
# Entwicklung

[English](../en/development.md)

## Einrichtung

Die App braucht Python 3.14. Die Tests ohne Bench, die Linter und die Sicherheitswerkzeuge kommen aus `requirements-dev.txt`:

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pre-commit install
```

## Tests

- **Ohne Bench:** `pytest --cov` führt die Tests der Module ohne Frappe aus und die Tests, die die Dateien der App, das Menü, die Übersetzungen und die Dokumentation lesen. Zeilen und Verzweigungen der Module ohne Frappe sind zu 100 % abgedeckt, und der Lauf schlägt darunter fehl. Ohne Bench laufen nur die Testdateien, die unter `testpaths` in `pyproject.toml` stehen; `test_app_files.py` schlägt fehl, wenn dort eine Testdatei ohne Frappe fehlt.
- **Mit Bench:** `bench --site <site> run-tests --app versandbote` führt alle Tests aus, auch die auf der Site. Eine Bench braucht eine Datenbank und mehrere Gigabyte Speicher; der CI-Job „Frappe site (ERPNext v16)“ baut eine aus Frappe und ERPNext `version-16`, installiert die App auf einer frischen Site, migriert zweimal, führt die Tests aus, entfernt die App und prüft die Site ohne sie (`versandbote/tests/ci.py`).
- **Ein Site-Test hinterlässt die Site, wie er sie vorgefunden hat.** Jedes Modul mit Site-Tests erklärt `setUpModule, tearDownModule = site_guard()` aus `versandbote/tests/helpers.py`: Das Modul schlägt fehl, wenn es Zeilen der beobachteten DocTypes zurücklässt; `test_site_test_files.py` prüft, dass jedes Modul das erklärt. Eine Testklasse erbt nie die Tests einer anderen Testklasse, weil Frappe sonst die Einrichtung der zweiten Klasse und damit ihr Zurückrollen überspringt.
- **Die PDF-Bibliothek.** Die App liest PDFs mit der Bibliothek, die Frappe installiert, und legt keine eigene Version fest; die CI führt die Tests ohne Bench mit der Version aus, die eine Site von Frappe 16 hat, und mit der neueren, die `requirements-dev.txt` festlegt.
- **Die Bibliotheken für Anfragen und Fotos.** Der HTTP-Kanal nutzt requests und die Fotos Pillow, beide von Frappe installiert; für eine Site legt die App keine Version fest. `requirements-dev.txt` legt je eine für die Tests ohne Bench fest.
- **Die Forderungs-App.** Die Tests auf der Site legen die beiden Felder von Forderungsbote, die sie lesen (`Sales Invoice.sepa_mandate`, `Mode of Payment.sepa_direct_debit`), an, wo es nicht installiert ist und der Site fehlen, und entfernen am Ende jedes Moduls nur, was sie angelegt haben; ein Feld, das eine andere App angelegt hat, bleibt. Jedes Feld, das sie anlegen, trägt eine feste Markierung in seiner Beschreibung, sodass ein Lauf ein markiertes Feld, das ein abgebrochener Lauf hinterlassen hat, entfernt, bevor er sein eigenes anlegt; ein Feld ohne die Markierung wird nie angefasst. Die CI installiert Forderungsbote danach, festgelegt auf einen Commit seines main, in zwei Reihenfolgen: nach dieser App auf der Site der Tests und vor ihr auf einer zweiten Site; auf beiden führt sie nur das gemeinsame Modul `test_dunning_receivables` aus.
- **Kein Test hängt vom echten Datum, von zufälligen Namen oder von der Reihenfolge des Anlegens innerhalb einer Sekunde ab.**

## Linter

`pre-commit run --all-files` führt die Prüfungen aus `.pre-commit-config.yaml` aus, darunter `ruff` (Tabs, 110 Zeichen, doppelte Anführungszeichen, siehe `pyproject.toml`) und `zizmor` für die Workflows. Die CI führt zusätzlich die Semgrep-Regeln von Frappe aus.

## Übersetzungen

Die Ausgangstexte der Oberfläche sind englisch. Jeder Text, den ein Nutzer liest, hat eine deutsche Zeile in `versandbote/translations/de.csv`; `test_translations.py` schlägt für einen Text ohne Zeile fehl und für eine Zeile, deren Text die App nicht mehr hat. Die Beschriftung jedes Felds der DocTypes der App hat eine zweite Zeile mit ihrem DocType als dritter Spalte, dem Kontext, in dem der Desk eine Beschriftung übersetzt, damit die Übersetzung eines kurzen Texts durch eine andere App nie die Beschriftung dieser App ändert.

Die Dokumentation gibt es auf Englisch (`docs/en/`, `README.md`, `CHANGELOG.md`) und auf Deutsch (`docs/de/`, `README.de.md`, `CHANGELOG.de.md`). `test_docs.py` hält sie im Gleichschritt:

- Jede englische Seite hat eine deutsche Seite gleichen Namens und umgekehrt.
- Beide haben dieselben Überschriften in derselben Reihenfolge und auf denselben Ebenen.
- Jede Seite verlinkt ihren Spiegel.
- Die erste Zeile jeder deutschen Seite nennt die englische Seite, aus der sie übersetzt ist, und deren SHA-256, etwa `<!-- translated from docs/en/index.md sha256 … -->`. Der Test schlägt fehl, bis die deutsche Seite nachgezogen ist und ihre erste Zeile den neuen SHA-256 trägt; die Fehlermeldung zeigt die Zeile, die der Test erwartet.

## Eine Änderung

- Test zuerst: ein Commit mit dem fehlschlagenden Test vor dem Commit, der ihn grün macht.
- Ein Pull Request, ein Thema, mit seiner Dokumentation in beiden Sprachen und seiner Zeile in beiden Änderungsprotokollen.
- Die CI muss vor einem Merge grün sein: Tests mit und ohne Bench, Linter und die Sicherheitsprüfungen.

Die Regeln eines Beitrags stehen in [CONTRIBUTING.md](../../CONTRIBUTING.md) und [AGENTS.md](../../AGENTS.md).
