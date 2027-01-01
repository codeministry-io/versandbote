"""What a Dispatch Target may hold, without Frappe: an endpoint a channel sends to, the way the channel authenticates
there (none, a secret in a header, basic authentication, or OAuth2 client credentials) and its secret. A base URL is an http or https address with a host. It names no user, because the secret belongs in its
own field, which Frappe keeps encrypted, and no query or fragment, because what a channel sends is addressed below it.
Each check returns a code that messages.py words, or None; no message repeats the address or the header, since
either may hold a mistyped secret."""

import json
import re
from base64 import b64encode
from ipaddress import ip_address
from urllib.parse import quote, quote_plus, urlsplit

from versandbote.core.addresses import invalid_emails, split

SCHEMES = frozenset({"http", "https"})
DEFAULT_PORTS = {"http": 80, "https": 443}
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


# The channel of this app that makes a request to the base URL of a target (channels/http.py).
HTTP = "http"
# The channel of this app that sends a mail to the encrypted address of a target (channels/secret_email.py).
HIDDEN_EMAIL = "secret_email"
# The endings of a host name that no public name server answers for.
INTERNAL_ENDINGS = (".internal", ".local", ".localdomain", ".localhost", ".lan", ".home.arpa", ".svc")


def internal(host: str) -> bool:
	"""Whether a host lies inside a network of one's own: a private or loopback address, a name without a dot, or
	one with an ending reserved for such networks."""
	try:
		address = ip_address(host)
	except ValueError:
		return "." not in host or host.endswith(INTERNAL_ENDINGS)
	return address.is_private and not address.is_link_local


def unencrypted_problem(url: str, allowed: bool) -> str | None:
	"""Why an address must not be used without encryption, or None: only a target that allows it, and only inside."""
	parts = urlsplit(url)
	if parts.scheme != "http":
		return None
	if not allowed:
		return "http_not_allowed"
	return None if internal(parts.hostname or "") else "http_not_internal"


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
	missing base URL without a channel is left to the desk, which refuses an empty required field itself."""
	if values.get("channel") == HIDDEN_EMAIL:
		return _address_problem(values, has_secret)
	if values.get("secret_address"):
		return "secret_address_not_used"
	base_url = values.get("base_url") or ""
	if values.get("channel") and not base_url:
		return "base_url_missing"
	problem = base_url_problem(base_url) if base_url else None
	if problem:
		return problem
	return _unencrypted(values) or _authentication_problem(values, has_secret)


def _address_problem(values: dict, has_secret: bool) -> str | None:
	"""A target of a secret address holds that one address and nothing of an endpoint. An address kept before comes
	back from the desk as asterisks and was checked when it was entered."""
	address = values.get("secret_address") or ""
	if values.get("base_url"):
		return "base_url_not_used"
	if not address:
		return "secret_address_missing"
	if address.strip("*") and (len(split(address)) != 1 or invalid_emails(split(address))):
		return "secret_address_invalid"
	return _authentication_problem(values, has_secret)


def _unencrypted(values: dict) -> str | None:
	"""The addresses the channel HTTP Request uses must be encrypted; another channel answers for its own."""
	if values.get("channel") != HTTP:
		return None
	urls = [values["base_url"], values.get("token_url") if values.get("authentication") == OAUTH2 else None]
	found = (unencrypted_problem(url or "", bool(values.get("allow_http"))) for url in urls)
	return next((problem for problem in found if problem), None)


def _authentication_problem(values: dict, has_secret: bool) -> str | None:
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


def _place(url: str | None) -> tuple | None:
	"""Where an address leads: its scheme, host and port; None without an address."""
	if not url:
		return None
	try:
		parts = urlsplit(url)
		return parts.scheme, parts.hostname, parts.port or DEFAULT_PORTS.get(parts.scheme)
	except ValueError:
		return (url,)


def _places(values: dict) -> tuple:
	"""Where a target sends its secret: to its base URL, and to its token address once the authentication uses it."""
	token_url = values.get("token_url") if values.get("authentication") == OAUTH2 else None
	return _place(values.get("base_url")), _place(token_url)


def leads_elsewhere(before: dict, values: dict) -> bool:
	"""Whether a changed target would send its secret to another place than before, so that a secret nobody entered
	again must not stay. An address that was empty before counts as another place, or clearing it first would be a way
	around."""
	return any(new and new != old for old, new in zip(_places(before), _places(values), strict=True))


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
