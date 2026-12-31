"""A photo made into a PDF of one page, without Frappe, for a recipient that takes no photos. The picture stays whole
and is not scaled down: it is turned upright as the camera noted, put on white where it is transparent, and kept as a
JPEG of high quality on a page that fits A4. It is a new file beside the photo, which stays the original."""

import io

from PIL import Image, ImageOps

KINDS = frozenset({"JPEG", "PNG"})
QUALITY = 95
# A4 in inches, its short side first.
SHORT_SIDE, LONG_SIDE = 8.27, 11.69


class UnreadablePhoto(ValueError):
	"""A file that is no photo, a broken one, or one too large to open."""


def as_pdf(content: bytes) -> bytes:
	try:
		with Image.open(io.BytesIO(content), formats=("JPEG", "PNG")) as photo:
			upright = ImageOps.exif_transpose(photo).convert("RGBA")
	except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
		raise UnreadablePhoto from error
	page = Image.new("RGB", upright.size, "white")
	page.paste(upright, mask=upright.getchannel("A"))
	short, long = sorted(page.size)
	kept = io.BytesIO()
	page.save(kept, "PDF", quality=QUALITY, resolution=max(short / SHORT_SIDE, long / LONG_SIDE))
	return kept.getvalue()
