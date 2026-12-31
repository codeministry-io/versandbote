"""A photo made into a PDF of one page, without Frappe: upright as the camera held it, whole, on paper of a common size,
and nothing else changed."""

import io
from unittest import TestCase

from PIL import Image
from pypdf import PdfReader

from versandbote.core import filetypes, photos


def photo(
	kind: str = "JPEG", size: tuple[int, int] = (300, 600), mode: str = "RGB", colour="white", **options
) -> bytes:
	kept = io.BytesIO()
	Image.new(mode, size, colour).save(kept, kind, **options)
	return kept.getvalue()


def turned() -> bytes:
	"""A photo the camera stored lying, with the note to turn it."""
	image = Image.new("RGB", (600, 300), "white")
	note = image.getexif()
	note[0x0112] = 6
	kept = io.BytesIO()
	image.save(kept, "JPEG", exif=note)
	return kept.getvalue()


class PhotoTest(TestCase):
	def test_a_photo_becomes_one_page_that_fits_a4(self):
		for content, wide in (
			(photo(), False),
			(photo("PNG"), False),
			(photo(size=(600, 300)), True),
			(turned(), False),
		):
			with self.subTest(wide=wide):
				made = photos.as_pdf(content)
				self.assertEqual(filetypes.kind_of(made), "PDF")
				(page,) = PdfReader(io.BytesIO(made)).pages
				width, height = float(page.mediabox.width), float(page.mediabox.height)
				self.assertEqual(width > height, wide)
				self.assertLessEqual(max(width, height), 842.5)
				self.assertLessEqual(min(width, height), 595.5)
				self.assertEqual(sorted(page.images[0].image.size), [300, 600])

	def test_a_transparent_ground_becomes_white(self):
		made = photos.as_pdf(photo("PNG", mode="RGBA", colour=(0, 0, 0, 0)))
		(page,) = PdfReader(io.BytesIO(made)).pages
		self.assertGreater(min(page.images[0].image.convert("RGB").getpixel((5, 5))), 250)

	def test_what_is_no_readable_photo_is_refused(self):
		for content in (b"\xff\xd8\xff\xe0broken", b"%PDF-1.7", b""):
			with self.subTest(content=content), self.assertRaises(photos.UnreadablePhoto):
				photos.as_pdf(content)
