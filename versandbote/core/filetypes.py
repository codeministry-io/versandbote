"""The type of a file read from its first bytes, without Frappe. The name of a file and the type a browser gave it say
nothing here: both can be changed without changing the file."""

import re

SIGNATURES = (
	("PDF", (b"%PDF-",)),
	("TIFF", (b"II*\x00", b"MM\x00*")),
	("JPEG", (b"\xff\xd8\xff",)),
	("PNG", (b"\x89PNG\r\n\x1a\n",)),
	("XML", (b"<?xml", b"\xef\xbb\xbf<?xml")),
	("ZIP", (b"PK\x03\x04",)),
)
KINDS = tuple(kind for kind, _signatures in SIGNATURES)
MEDIA_TYPES = {
	"PDF": "application/pdf",
	"TIFF": "image/tiff",
	"JPEG": "image/jpeg",
	"PNG": "image/png",
	"XML": "application/xml",
	"ZIP": "application/zip",
}


SEPARATORS = re.compile(r"[,;\s]+")


def _names(text: str | None) -> tuple[str, ...]:
	return tuple(dict.fromkeys(name.upper() for name in SEPARATORS.split(text or "") if name))


def accepted(text: str | None) -> tuple[str, ...]:
	"""The known types of a text such as "PDF, TIFF", each once; empty for a rule that accepts every type."""
	return tuple(name for name in _names(text) if name in KINDS)


def unknown(text: str | None) -> tuple[str, ...]:
	"""What a text of types names that is no known type."""
	return tuple(name for name in _names(text) if name not in KINDS)


def problem(content: bytes, types: tuple[str, ...], largest: int) -> str | None:
	"""Why a file does not fit the types and the largest size in bytes a rule accepts, or None; empty types accept
	every type and 0 every size."""
	if types and kind_of(content) not in types:
		return "file_type_not_accepted"
	if largest and len(content) > largest:
		return "file_too_large"
	return None


def kind_of(content: bytes) -> str | None:
	"""The type of a file by its first bytes, or None for one that is none of the known types."""
	return next((kind for kind, signatures in SIGNATURES if content.startswith(signatures)), None)


def media_type(content: bytes) -> str:
	return MEDIA_TYPES.get(kind_of(content), "application/octet-stream")
