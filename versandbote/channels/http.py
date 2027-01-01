"""The built-in channel HTTP Request: it hands a stored file of a document, or the fields of a rule as JSON without a
file, to a service at the address of a Dispatch Target, in one POST request. It has no recipients, and because what it
sends has left the site when the request ends, it hands over only once (contract.hands_over_once): an ending that does
not say whether the service has the document is Unknown and never repeated by itself.

Each request carries the header Idempotency-Key, the same for every attempt of a dispatch, so that a service that
knows the header keeps a repeated document once. A site that sends no e-mails, because they are muted or its queue is
suspended, such as a restored copy of a live site, makes no request either. The credentials come from the target when
the request is made and appear in no error, response or record."""

import frappe
from frappe import _
from frappe.utils import cint, strip_html

from versandbote import files, messages
from versandbote.core import fingerprint, http


def file_content(name: str) -> bytes:
	return files.file_content(frappe.get_doc("File", name))


def sends_nothing() -> bool:
	"""Whether the site sends no e-mails at the moment; what leaves it past Frappe's queue stays here then too."""
	return bool(frappe.are_emails_muted() or cint(frappe.db.get_default("suspend_email_queue")))


def failed(text: str) -> dict:
	return {"status": "Failed", "error": text}


class HttpChannel:
	name = "http"
	label = messages.HTTP_LABEL
	uses_target = True
	uses_recipients = False
	hands_over_once = True

	def send(self, message: dict) -> dict:
		secrets: list[str] = []
		try:
			prepared = self.prepared(message, secrets)
		except http.NotHandedOver as error:
			return failed(_(messages.HTTP_PROBLEMS[error.code]))
		except Exception as error:
			return failed(strip_html(str(error)) or type(error).__name__)
		answer = http.post(**prepared)
		found = {"status": answer.status}
		if answer.code:
			found["error"] = _(messages.HTTP_PROBLEMS[answer.code]).format(answer.http_status)
		if answer.http_status:
			found["response"] = http.short_response(answer.http_status, answer.text, secrets)
		return found

	def prepared(self, message: dict, secrets: list[str]) -> dict:
		"""The request of a message, complete before anything of it leaves the site."""
		if sends_nothing():
			raise http.NotHandedOver("http_muted")
		request = message["request"]
		endpoint = frappe.get_attr("versandbote.api.target_endpoint")(message["target"])
		secrets += secrets_of(endpoint)
		for secret in secrets:
			frappe.get_attr("versandbote.api.mask")(secret)
		url = http.join(endpoint["base_url"], request["path"])
		if url is None:
			raise http.NotHandedOver("http_path_invalid")
		body, content_type = http.compose(request, self.file_of(message))

		def mask(token: str) -> None:
			secrets.append(token)
			frappe.get_attr("versandbote.api.mask")(token)

		return {
			"url": url,
			"body": body,
			"content_type": content_type,
			"headers": {**http.authentication(endpoint, mask), "Idempotency-Key": message["key"]},
		}

	def file_of(self, message: dict) -> tuple[str, bytes] | None:
		"""The one file of a request, still the one the dispatch recorded; None for a request without a file."""
		if message["request"]["body"] == http.JSON:
			return None
		if len(message["attachments"]) != 1:
			raise http.NotHandedOver("http_one_file")
		(attachment,) = message["attachments"]
		content = file_content(attachment["file"])
		if fingerprint.digest(content) != attachment["sha256"]:
			raise http.NotHandedOver("http_file_changed")
		return attachment["file_name"], content

	def status(self, reference_type: str, reference_name: str) -> dict | None:
		return None

	def contact(self, document) -> list[str]:
		return []


def secrets_of(endpoint: dict) -> list[str]:
	"""Every form of the secret of a target, and the parts of one that carries its scheme, such as "Token abc"."""
	from versandbote.core.targets import forms_of

	secret = endpoint["secret"] or ""
	forms = forms_of(secret, endpoint["username"] or endpoint["client_id"])
	return [*forms, *(form for part in secret.split()[1:] for form in forms_of(part))]


CHANNEL = HttpChannel()
