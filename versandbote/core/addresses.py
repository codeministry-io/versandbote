"""Addresses as a person types them into a rule or a document field: separated by commas, semicolons or line
breaks, each once, in the order given."""

import re

SEPARATORS = re.compile(r"[,;\n]+")
# A plain check of an e-mail address: one @, no spaces or brackets, a dot in the domain. The mail server decides the
# rest; this only keeps a typing error out of a rule.
EMAIL = re.compile(r"[^@\s<>,;\"]+@[^@\s<>,;\"]+\.[^@\s<>,;\".]+")


def split(text: str | None) -> tuple[str, ...]:
	"""The addresses of a text, stripped, without empty entries and each once."""
	found: list[str] = []
	for part in SEPARATORS.split(text or ""):
		address = part.strip()
		if address and address.lower() not in {known.lower() for known in found}:
			found.append(address)
	return tuple(found)


def invalid_emails(addresses: tuple[str, ...] | list[str]) -> tuple[str, ...]:
	"""The addresses that are no e-mail address."""
	return tuple(address for address in addresses if not EMAIL.fullmatch(address))


def lines(addresses: tuple[str, ...] | list[str]) -> str:
	"""The addresses as the Dispatch keeps them: one per line."""
	return "\n".join(addresses)
