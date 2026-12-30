"""Small valid PDFs for the tests, one with an embedded XML file as a hybrid e-invoice has: Frappe reads a PDF that
is attached as a File, and a rule may require the embedded e-invoice."""

from io import BytesIO


def minimal_pdf(text: str) -> bytes:
	stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
	objects = [
		b"<< /Type /Catalog /Pages 2 0 R >>",
		b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
		b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
		b"/Resources << /Font << /F1 5 0 R >> >> >>",
		b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
		b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
	]
	output = bytearray(b"%PDF-1.4\n")
	offsets = []
	for number, body in enumerate(objects, start=1):
		offsets.append(len(output))
		output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
	xref = len(output)
	output += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
	output += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
	output += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
	return bytes(output)


def plain_pdf(text: str = "An invented invoice") -> bytes:
	return minimal_pdf(text)


def hybrid_pdf(
	text: str = "An invented hybrid invoice with its embedded e-invoice", name: str = "factur-x.xml"
) -> bytes:
	"""A PDF with an XML file embedded, by default under the name of a Factur-X invoice."""
	from pypdf import PdfReader, PdfWriter

	writer = PdfWriter(clone_from=PdfReader(BytesIO(minimal_pdf(text))))
	writer.add_attachment(name, b"<?xml version='1.0'?><Invoice>invented</Invoice>")
	output = BytesIO()
	writer.write(output)
	return output.getvalue()
