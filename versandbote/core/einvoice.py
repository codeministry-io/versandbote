"""Whether a PDF carries an embedded e-invoice, without Frappe: a hybrid e-invoice (ZUGFeRD, Factur-X) is a PDF/A-3
with the invoice as an XML file embedded in it. Only the embedded files are looked at, not the pages."""

from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError


def embedded_xml(content: bytes) -> list[str]:
	"""The names of the XML files embedded in a PDF; an empty list for a PDF without one or for no PDF at all."""
	try:
		names = list(PdfReader(BytesIO(content)).attachments)
	except PdfReadError, ValueError, OSError:
		return []
	return sorted(name for name in names if name.lower().endswith(".xml"))
