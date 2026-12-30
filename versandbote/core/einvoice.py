"""Whether a PDF carries an embedded e-invoice, without Frappe: a hybrid e-invoice is a PDF/A-3 with the invoice as an
XML file embedded under a name its standard fixes. Only the embedded files are looked at, not the pages.

The names: factur-x.xml (Factur-X 1.0 and ZUGFeRD 2.1 and later), zugferd-invoice.xml (ZUGFeRD 2.0),
ZUGFeRD-invoice.xml (ZUGFeRD 1.0) and xrechnung.xml (the XRechnung profile of ZUGFeRD); they are compared without
regard to case."""

from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

EINVOICE_NAMES = frozenset({"factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml"})
# The largest stored PDF that is opened to look for its e-invoice; a larger one is refused unread.
LARGEST_PDF = 20 * 1024 * 1024


def embedded_einvoice(content: bytes) -> list[str]:
	"""The names of the e-invoices embedded in a PDF; an empty list for a PDF without one or for no PDF at all."""
	try:
		names = list(PdfReader(BytesIO(content)).attachments)
	except PdfReadError, ValueError, OSError:
		return []
	return sorted(name for name in names if name.lower() in EINVOICE_NAMES)
