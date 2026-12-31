"""The type of a file read from its content, without Frappe: never from its name, which anybody may change."""

from unittest import TestCase

from versandbote.core import filetypes
from versandbote.tests.pdfs import minimal_pdf

SAMPLES = {
	"PDF": minimal_pdf("An invented receipt"),
	"TIFF": b"II*\x00rest",
	"JPEG": b"\xff\xd8\xff\xe0rest",
	"PNG": b"\x89PNG\r\n\x1a\nrest",
	"XML": b'\xef\xbb\xbf<?xml version="1.0"?><a/>',
	"ZIP": b"PK\x03\x04rest",
}


class FileTypeTest(TestCase):
	def test_each_type_is_told_by_its_first_bytes(self):
		self.assertEqual(
			{kind: filetypes.kind_of(content) for kind, content in SAMPLES.items()}, {k: k for k in SAMPLES}
		)
		self.assertEqual(filetypes.kind_of(b"MM\x00*rest"), "TIFF")
		self.assertEqual(sorted(SAMPLES), sorted(filetypes.KINDS))

	def test_any_other_content_has_no_type_whatever_its_name_says(self):
		for content in (b"", b"PDF-1.7", b"text %PDF-1.7", b":20:STARTUMS", b"<html></html>"):
			with self.subTest(content=content):
				self.assertIsNone(filetypes.kind_of(content))

	def test_the_media_type_a_service_is_told(self):
		self.assertEqual(filetypes.media_type(SAMPLES["PDF"]), "application/pdf")
		self.assertEqual(filetypes.media_type(SAMPLES["JPEG"]), "image/jpeg")
		self.assertEqual(filetypes.media_type(b"a;b"), "application/octet-stream")
