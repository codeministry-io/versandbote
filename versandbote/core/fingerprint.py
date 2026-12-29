"""What a dispatch keeps of what it sent: the SHA-256 of each attachment, written as `sha256sum` writes it, so that a
downloaded file can be checked against the record with `sha256sum --check`, and one hash over the whole message."""

import hashlib
import json
from collections.abc import Iterable


def digest(content: bytes) -> str:
	return hashlib.sha256(content).hexdigest()


def attachment_lines(attachments: Iterable[tuple[str, str]]) -> str:
	"""One line per attachment of (SHA-256, file name): the hash, two spaces and the file name."""
	return "\n".join(f"{sha256}  {file_name}" for sha256, file_name in attachments)


def content_hash(subject: str, message: str, digests: Iterable[str]) -> str:
	"""The SHA-256 over subject, message and the hashes of the attachments in their order."""
	canonical = json.dumps([subject, message, list(digests)], ensure_ascii=False, separators=(",", ":"))
	return digest(canonical.encode("utf-8"))


def rule_key(rule: str, document_type: str, document_name: str) -> str:
	"""The key of the one dispatch a rule may make for a document, unique on the site."""
	return digest("\x1f".join((rule, document_type, document_name)).encode("utf-8"))
