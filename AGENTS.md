# Notes for coding agents

Coding agents may work on this project, for maintainers and contributors alike. The person who opens a pull request remains responsible for it and must understand the change. This file is the entry point; the rules are in [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/en/development.md](docs/en/development.md) and apply to people and agents alike.

## What an agent needs to know

- **Project:** a Frappe app for Frappe 16 and ERPNext 16 at the root of the repository, Python 3.14, tabs, `ruff`. It is meant to send any document through a channel and to keep a record of every dispatch ([docs/en/index.md](docs/en/index.md)).
- **Structure:** see [docs/en/architecture.md](docs/en/architecture.md). Modules without a Frappe import are covered to 100 % by the tests without a bench and are listed under `[tool.coverage.run] source` in `pyproject.toml`.
- **Tests:** in `versandbote/tests/`. The tests without a bench run with `pytest --cov`; the tests on a site run with a bench, which the CI provides (`.github/workflows/app.yml`). Do not build a bench locally when memory is short; `pytest --cov` and `pre-commit run --all-files` are enough locally.
- **Languages:** code, comments, commit messages and pull requests are English. The user interface has English source texts and a complete German translation in `versandbote/translations/de.csv`. The documentation is English with a German mirror; `test_docs.py` fails when they drift apart.
- **Commits:** English, imperative, lower case, without prefixes and without trailers, completing "If applied, this commit will …".

## Guard rails

1. **Test first, visible in the history.** First a commit with the failing test, then the commit that makes it pass. No test is weakened, skipped or deleted to get green.
2. **Never twice, never lost.** A document is sent at most once by the same rule, and a failed sending is recorded, never swallowed.
3. **A submit never fails because of a sending.** Sending runs after the commit of the document.
4. **No real data.** No real names, companies, addresses, credentials or host names in code, tests, fixtures, logs, issues, commits or pull requests. Test data is invented; addresses use `example.com`.
5. **No secrets.** An agent never asks for, reads, stores or logs a password, API key, token or certificate of a real system.
6. **One pull request, one topic.** Documentation in both languages and the changelog entry in both changelogs come in the same pull request.
7. **Nothing unreviewed on `main`.** Every change reaches `main` through a pull request with green CI.
8. **Pinned dependencies.** Whatever is added is pinned exactly and justified; actions by commit SHA with the version as a comment.
9. **New DocTypes and custom fields only with the maintainer's approval.**
10. **No mention of AI tools.** Code, documentation, commits and pull requests do not name AI tools, coding agents or assistants as authors of or contributors to a change, not even in trailers or footers.
11. **Name only what the app builds on.** Frappe and ERPNext and the apps of this family may be named; other products are not.
12. **The documentation describes what exists.** Planned behaviour is not described as if it were built.
13. **No import of another app of the family.** Other apps are read by name at call time and through declared hooks, and every such interface is documented.

## Recurring tasks

- **A text in the user interface:** English source text in the code, its German row in `versandbote/translations/de.csv`; `test_translations.py` checks both directions.
- **A page of the documentation:** the English page under `docs/en/`, the German page of the same name under `docs/de/` with the same headings and a link to each other, and the first line of the German page as the failing `test_docs.py` shows it.
