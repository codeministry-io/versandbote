"""The content of a stored file as it lies on the site. Frappe's File.get_content decodes a file it takes for text and
drops a byte order mark, so that a bank statement or an XML in another encoding would reach the recipient changed."""

from pathlib import Path

from versandbote.core import filetypes, photos

REMOTE = ("http://", "https://")


def file_content(file) -> bytes:
	if file.get("content") or str(file.file_url or "").startswith(REMOTE):
		content = file.get_content()
		return content.encode("utf-8") if isinstance(content, str) else content
	return Path(file.get_full_path()).read_bytes()


def is_photo(file) -> bool:
	return filetypes.kind_of(file_content(file)) in photos.KINDS
