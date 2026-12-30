"""What a Dispatch Target may hold, without Frappe: an endpoint a channel sends to, the way the channel authenticates
there (none, a secret in a header, basic authentication, or OAuth2 client credentials) and its secret. A base URL is an http or https address with a host. It names no user, because the secret belongs in its
own field, which Frappe keeps encrypted, and no query or fragment, because what a channel sends is addressed below it.
Each check returns a code that messages.py words, or None; no message repeats the address or the header, since
either may hold a mistyped secret."""

import json
import re
from base64 import b64encode
from urllib.parse import quote, quote_plus, urlsplit

SCHEMES = frozenset({"http", "https"})
# Python's parser drops spaces, tabs and line breaks silently, and a backslash reads as a slash to some clients and not
# to others; an address with one of them is refused before it is parsed.
UNSAFE = re.compile(r"[\s\x00-\x1f\x7f\\]")
# The name of an HTTP header: a token of RFC 9110, section 5.6.2.
TOKEN = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")


def base_url_problem(url: str) -> str | None:
	if UNSAFE.search(url):
		return "base_url_invalid"
	try:
		parts = urlsplit(url)
		port = parts.port
	except ValueError:
		return "base_url_invalid"
	if port == 0:
		return "base_url_invalid"
	if parts.scheme not in SCHEMES:
		return "base_url_scheme"
	if not parts.hostname:
		return "base_url_host"
	if "@" in parts.netloc:
		return "base_url_user_info"
	if "?" in url.split("#", 1)[0]:
		return "base_url_query"
	if "#" in url:
		return "base_url_fragment"
	return None


NONE = "No Authentication"
IN_HEADER = "Header Secret"
BASIC = "Basic"
OAUTH2 = "OAuth2 Client Credentials"
AUTHENTICATIONS = (NONE, IN_HEADER, BASIC, OAUTH2)
# The shortest secret that is masked in an error text; a shorter one would mask ordinary words.
SHORTEST_MASKED = 4
MASK = "****"


def target_problem(values: dict, has_secret: bool) -> str | None:
	"""Why a target cannot be saved, or None: its base URL first, then what its kind of authentication needs. A
	missing base URL is left to the desk, which refuses an empty required field itself."""
	problem = base_url_problem(values.get("base_url") or "") if values.get("base_url") else None
	if problem:
		return problem
	kind = values.get("authentication") or NONE
	if kind == NONE:
		return "secret_not_used" if has_secret else None
	if kind == IN_HEADER:
		header = values.get("header_name") or ""
		if not header:
			return "header_name_missing"
		if not TOKEN.fullmatch(header):
			return "header_name_invalid"
	if kind == BASIC and not values.get("username"):
		return "username_missing"
	if kind == OAUTH2:
		if not values.get("token_url") or base_url_problem(values["token_url"]):
			return "token_url_invalid"
		if not values.get("client_id"):
			return "client_id_missing"
	return None if has_secret else "secret_missing"


def forms_of(secret: str, username: str | None = None) -> list[str]:
	"""Every form in which a secret can reach an error text: as it is, URL-encoded, escaped inside JSON (with and
	without the optional escape of a slash), and, with a user name, the value of a Basic header (base64 of
	user:secret)."""
	if not secret:
		return []
	escaped = json.dumps(secret)[1:-1]
	found = [secret, quote(secret, safe=""), quote_plus(secret), escaped, escaped.replace("/", "\\/")]
	if username:
		found.append(b64encode(f"{username}:{secret}".encode()).decode())
	return found


def redact(text: str | None, secrets) -> str:
	"""An error text with every secret replaced by a mask, so that no secret reaches a dispatch or a log."""
	found = text or ""
	for secret in sorted(
		{secret for secret in secrets if secret and len(secret) >= SHORTEST_MASKED}, key=len, reverse=True
	):
		found = found.replace(secret, MASK)
	return found


def within(base_url: str, url: str) -> bool:
	"""Whether an address lies at or below a base URL: same scheme, host and port, and a path that continues the base
	path at a boundary, so that https://archive.example.com is no prefix of https://archive.example.com.example.net."""
	base, other = urlsplit(base_url), urlsplit(url)
	if (base.scheme, base.hostname, base.port) != (other.scheme, other.hostname, other.port):
		return False
	prefix = base.path.rstrip("/")
	return other.path == prefix or other.path.startswith(prefix + "/")
