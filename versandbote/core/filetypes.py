"""The type of a file read from its first bytes, without Frappe. The name of a file and the type a browser gave it say
nothing here: both can be changed without changing the file."""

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


def kind_of(content: bytes) -> str | None:
	"""The type of a file by its first bytes, or None for one that is none of the known types."""
	return next((kind for kind, signatures in SIGNATURES if content.startswith(signatures)), None)


def media_type(content: bytes) -> str:
	return MEDIA_TYPES.get(kind_of(content), "application/octet-stream")
