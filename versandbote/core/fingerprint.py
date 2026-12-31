"""What a dispatch keeps of what it sent: the SHA-256 of each attachment as it was when it was handed to the channel,
one hash over subject, text and those attachment hashes, and the key of the one dispatch a rule may make for a
document. Frappe's e-mail queue adds the footer and the signature of the account to the text afterwards, so the hash
covers the text as Versandbote handed it over, not the bytes on the wire."""

import hashlib
import json
from collections.abc import Iterable


def digest(content: bytes) -> str:
	return hashlib.sha256(content).hexdigest()


def content_hash(subject: str, message: str, digests: Iterable[str]) -> str:
	"""The SHA-256 over subject, message and the hashes of the attachments in their order."""
	canonical = json.dumps([subject, message, list(digests)], ensure_ascii=False, separators=(",", ":"))
	return digest(canonical.encode("utf-8"))


def dispatch_key(site: str, dispatch: str, created: str) -> str:
	"""The key a service may tell a repeated hand-over of the same dispatch by: the same for every attempt of a
	dispatch, and another one for a dispatch of the same name on a site made anew."""
	return digest("\x1f".join((site, dispatch, created)).encode("utf-8"))


def rule_key(rule: str, document_type: str, document_name: str, file: str | None = None) -> str:
	"""The key of the one dispatch a rule may make for a document, unique on the site; with a file, of the one it may
	make for that file of the document, for a rule that sends each attachment by itself."""
	parts = (rule, document_type, document_name) + ((file,) if file else ())
	return digest("\x1f".join(parts).encode("utf-8"))
