# Development

[Deutsch](../de/development.md)

## Set-up

The app needs Python 3.14. The tests without a bench, the linters and the security tools come from `requirements-dev.txt`:

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pre-commit install
```

## Tests

- **Without a bench:** `pytest --cov` runs the tests of the modules without Frappe and the tests that read the files of the app, the menu, the translations and the documentation. Lines and branches of the modules without Frappe are covered to 100 %, and the run fails below that. Only the test files listed under `testpaths` in `pyproject.toml` run without a bench; `test_app_files.py` fails when a test file without Frappe is missing there.
- **With a bench:** `bench --site <site> run-tests --app versandbote` runs every test, including those on the site. A bench needs a database and several gigabytes of memory; the CI job "Frappe site (ERPNext v16)" builds one from Frappe and ERPNext `version-16`, installs the app on a fresh site, migrates twice, runs the tests, removes the app and checks the site without it (`versandbote/tests/ci.py`).
- **A site test leaves the site as it found it.** Every module of site tests declares `setUpModule, tearDownModule = site_guard()` from `versandbote/tests/helpers.py`: the module fails when it leaves rows of the watched DocTypes behind; `test_site_test_files.py` checks that every module declares it. A test class never inherits the tests of another test class, because Frappe would skip the set-up of the second class and with it its rollback.
- **The PDF library.** The app reads PDFs with the library Frappe installs and pins no version of its own; the CI runs the tests without a bench with the version a site of Frappe 16 has and with the newer one `requirements-dev.txt` pins.
- **The libraries for requests and photos.** The HTTP channel uses requests and the photos Pillow, both installed by Frappe; the app pins no version for a site. `requirements-dev.txt` pins one of each for the tests without a bench.
- **The receivables app.** The site tests make the two fields of Forderungsbote they read (`Sales Invoice.sepa_mandate`, `Mode of Payment.sepa_direct_debit`) where it is not installed and the site lacks them, and remove at the end of each module only what they made; a field another app made stays. Each field they make carries a fixed mark in its description, so that a run removes a marked field a killed run left behind before it makes its own; a field without the mark is never touched. The CI then installs Forderungsbote, pinned to a commit of its main, in two orders: after this app on the site of the tests, and before it on a second site; on both it runs the joint module `test_dunning_receivables` only.
- **No test depends on the real date, on random names or on the order of creation within a second.**

## Linters

`pre-commit run --all-files` runs the checks of `.pre-commit-config.yaml`, among them `ruff` (tabs, 110 characters, double quotes, see `pyproject.toml`) and `zizmor` for the workflows. The CI also runs the semgrep rules of Frappe.

## Translations

The source texts of the user interface are English. Every text a user reads has a German row in `versandbote/translations/de.csv`; `test_translations.py` fails for a text without one, and for a row whose text the app no longer has. The label of each field of the app's DocTypes has a second row with its DocType as the third column, the context the desk translates a label in, so that another app's translation of a short text never changes this app's label.

The documentation exists in English (`docs/en/`, `README.md`, `CHANGELOG.md`) and German (`docs/de/`, `README.de.md`, `CHANGELOG.de.md`). `test_docs.py` keeps them in step:

- Every English page has a German page of the same name and the other way round.
- Both have the same headings, in the same order and at the same levels.
- Each page links its mirror.
- The first line of each German page names the English page it was translated from and the SHA-256 of that page, such as `<!-- translated from docs/en/index.md sha256 … -->`. The test fails until the German page is updated and its first line carries the new SHA-256; the failure message shows the line the test expects.

## A change

- Test first: a commit with the failing test before the commit that makes it pass.
- One pull request, one topic, with its documentation in both languages and its row in both changelogs.
- The CI must be green before a merge: tests with and without a bench, linters and the security checks.

See [CONTRIBUTING.md](../../CONTRIBUTING.md) and [AGENTS.md](../../AGENTS.md) for the rules of a contribution.
