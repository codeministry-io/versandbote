"""One request over HTTP to a service, without Frappe: how it is addressed, authenticated and composed, and what its
ending says about whether the document arrived.

A request is made once. No redirect is followed, because it could lead the document and the credentials elsewhere, and
nothing is repeated here. The one question after an ending without an answer is whether the service may have the
document: the body notices when the connection begins to read it, so an ending before that moment handed nothing over
(Failed), and any ending after it leaves it open (Unknown). A status of the service is taken as it is: a refusal is
Failed, and a status a service also gives after it kept the document, such as 500 or 504, is Unknown.

An exception of the HTTP library is never put into words, since its text can repeat an address or a header; an ending
is a code messages.py words."""

import html
import io
import json
import re
from base64 import b64encode
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import requests
from requests.exceptions import InvalidHeader, InvalidURL, SSLError
from urllib3.filepost import encode_multipart_formdata

from versandbote.core import filetypes, targets

MULTIPART = "Multipart Form"
RAW = "Raw File"
JSON = "JSON Without a File"
BODIES = (MULTIPART, RAW, JSON)
# The name of a form field: no space, quote or control character, which would break out of the header of its part.
FIELD_NAME = re.compile(r"[^\s\"\\\x00-\x1f\x7f]+")
# Seconds until a connection must stand, and between two pieces of an answer.
TIMEOUT = (10, 60)
# How much of an answer is read, and how much of it is kept.
READ_OF_RESPONSE = 2048
LONGEST_RESPONSE = 200
SENT, FAILED, UNKNOWN = "Sent", "Failed", "Unknown"
MOVED = frozenset({300, 301, 302, 304, 305, 307, 308})
# The statuses that say the service did not take the request, although they are those of an error of the server.
SERVER_REFUSALS = frozenset({501, 503, 505})
CODES = (
	"http_not_reached",
	"http_not_secured",
	"http_request_invalid",
	"http_no_answer",
	"http_moved",
	"http_refused",
	"http_unclear",
	"http_no_token",
	"http_path_invalid",
	"http_one_file",
	"http_file_changed",
	"http_muted",
)


class NotHandedOver(Exception):
	"""What stands in the way before anything reaches the service; `code` is one of CODES."""

	def __init__(self, code: str):
		super().__init__(code)
		self.code = code


@dataclass(frozen=True)
class Answer:
	"""How a request ended: Sent, Failed or Unknown, the code of the reason, the status of the service if it gave
	one, and the beginning of its text as it came."""

	status: str
	code: str | None
	http_status: int | None = None
	text: str = ""


class Body(io.BytesIO):
	"""The body of a request, which knows whether the connection began to read it."""

	begun = False

	def read(self, *arguments) -> bytes:
		self.begun = True
		return super().read(*arguments)


def join(base_url: str, path: str) -> str | None:
	"""The address of a path below a base URL, or None for a path that carries a query or leads elsewhere."""
	if targets.UNSAFE.search(path) or "?" in path or "#" in path:
		return None
	if any(part.replace("%2e", ".").replace("%2E", ".") in (".", "..") for part in path.split("/")):
		return None
	path = path.strip("/") + ("/" if path.rstrip("/") and path.endswith("/") else "")
	return f"{base_url.rstrip('/')}/{path}" if path else base_url


def compose(request: Mapping, file: tuple[str, bytes] | None) -> tuple[bytes, str]:
	"""The body of a request and its content type, from its kind of body and fields and the one file it carries."""
	fields = [(name, value) for name, value in request["fields"]]
	if request["body"] == JSON:
		return json.dumps(dict(fields), ensure_ascii=False).encode("utf-8"), "application/json"
	name, content = file
	media_type = filetypes.media_type(content)
	if request["body"] == RAW:
		return content, media_type
	return encode_multipart_formdata([*fields, (request["file_field"], (name, content, media_type))])


def basic(username: str, secret: str) -> str:
	return "Basic " + b64encode(f"{username}:{secret}".encode()).decode()


def authentication(endpoint: Mapping, mask: Callable[[str], object] = lambda value: None) -> dict[str, str]:
	"""The headers a target authenticates with; a token the token address issues is told to `mask` at once."""
	kind = endpoint["authentication"]
	if kind == targets.IN_HEADER:
		return {endpoint["header_name"]: endpoint["secret"]}
	if kind == targets.BASIC:
		return {"Authorization": basic(endpoint["username"], endpoint["secret"])}
	if kind == targets.OAUTH2:
		token = issued_token(endpoint)
		mask(token)
		return {"Authorization": f"Bearer {token}"}
	return {}


def issued_token(endpoint: Mapping) -> str:
	form = {"grant_type": "client_credentials"}
	if endpoint.get("scope"):
		form["scope"] = endpoint["scope"]
	try:
		response = requests.post(
			endpoint["token_url"],
			data=form,
			headers={"Authorization": basic(endpoint["client_id"], endpoint["secret"])},
			auth=_as_it_is,
			allow_redirects=False,
			timeout=TIMEOUT,
		)
		token = response.json()["access_token"] if response.status_code == 200 else None
	except Exception as error:
		raise NotHandedOver("http_no_token") from error
	if not isinstance(token, str) or not token:
		raise NotHandedOver("http_no_token")
	return token


def _as_it_is(request):
	"""Leaves the headers as given: without it the library adds credentials for the host from a file of the machine."""
	return request


def of_status(status: int) -> tuple[str, str | None]:
	"""What the status of a service says about the document, with the code of the reason."""
	if 200 <= status < 300:
		return SENT, None
	if status in MOVED:
		return FAILED, "http_moved"
	if (400 <= status < 500 and status != 409) or status in SERVER_REFUSALS:
		return FAILED, "http_refused"
	return UNKNOWN, "http_unclear"


def post(url: str, body: bytes, content_type: str, headers: Mapping[str, str]) -> Answer:
	"""Makes one POST request and says how it ended; it never raises for an ending of the connection."""
	sent = Body(body)
	try:
		response = requests.post(
			url,
			data=sent,
			headers={"User-Agent": "Versandbote", "Content-Type": content_type, **headers},
			auth=_as_it_is,
			allow_redirects=False,
			timeout=TIMEOUT,
			stream=True,
		)
	except InvalidHeader, InvalidURL, UnicodeError:
		return Answer(FAILED, "http_request_invalid")
	except Exception as error:
		if sent.begun:
			return Answer(UNKNOWN, "http_no_answer")
		return Answer(FAILED, "http_not_secured" if isinstance(error, SSLError) else "http_not_reached")
	with response:
		status, code = of_status(response.status_code)
		return Answer(status, code, response.status_code, _beginning(response))


def _beginning(response) -> str:
	"""The beginning of the text of an answer; one that breaks off changes nothing about its status."""
	try:
		return response.raw.read(READ_OF_RESPONSE, decode_content=True).decode("utf-8", "replace")
	except Exception:
		return ""


def short_response(status: int, text: str, secrets) -> str:
	"""The status and the beginning of an answer in one line, without markup and with every secret masked."""
	plain = " ".join(re.sub(r"<[^>]*>", " ", targets.redact(html.unescape(text), secrets)).split())
	return (f"HTTP {status}: {plain}" if plain else f"HTTP {status}")[:LONGEST_RESPONSE]
