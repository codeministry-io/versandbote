"""The contract of a channel, without Frappe (docs/en/interfaces.md, "Register a channel").

A channel is any object with the attributes below; an app that offers one names it in its hook versandbote_channels and
imports nothing of Versandbote. Versandbote checks the object when it reads the hook, and every answer of the channel
before it records it, so that a channel that answers otherwise fails one dispatch and is never trusted."""

import re
from collections.abc import Iterable, Mapping

NAME = re.compile(r"[a-z][a-z0-9_]*")
CALLABLES = ("send", "status", "contact")
# What a channel may say of itself beyond the attributes it must have, with what holds when it says nothing.
FLAGS = {"uses_recipients": True, "hands_over_once": False}
AFTER_SEND = ("Queued", "Sent")
# What `send` answers instead of raising when it knows more than that something went wrong: nothing went out, or
# nobody can say; both need an error that says why.
AFTER_SEND_WITH_ERROR = ("Failed", "Unknown")
AFTER_STATUS = ("Queued", "Sent", "Failed", "Unknown")
RECIPIENT_STATUSES = ("Queued", "Sent", "Failed", "Unknown")


class ContractError(ValueError):
	"""A channel or an answer of a channel that breaks the contract; `code` says how, for messages.py."""

	def __init__(self, code: str, detail: str = ""):
		super().__init__(f"{code}: {detail}" if detail else code)
		self.code = code
		self.detail = detail


def check_channel(channel: object) -> None:
	name = getattr(channel, "name", None)
	if not isinstance(name, str) or not NAME.fullmatch(name):
		raise ContractError("channel_name", repr(name))
	label = getattr(channel, "label", None)
	if not isinstance(label, str) or not label.strip():
		raise ContractError("channel_label", name)
	if not isinstance(getattr(channel, "uses_target", None), bool):
		raise ContractError("channel_uses_target", name)
	for attribute in CALLABLES:
		if not callable(getattr(channel, attribute, None)):
			raise ContractError("channel_callable", f"{name}.{attribute}")
	for flag, default in FLAGS.items():
		if not isinstance(getattr(channel, flag, default), bool):
			raise ContractError("channel_flag", f"{name}.{flag}")


def uses_recipients(channel: object) -> bool:
	"""Whether a sending through the channel has recipients; one that sends to its target only has none."""
	return getattr(channel, "uses_recipients", FLAGS["uses_recipients"])


def hands_over_once(channel: object) -> bool:
	"""Whether the channel hands a message to the outside at once, so that a hand-over that was begun can neither be
	rolled back nor repeated without the risk of a second one."""
	return getattr(channel, "hands_over_once", FLAGS["hands_over_once"])


def collect(channels: Iterable[object]) -> dict[str, object]:
	"""The channels by name, each checked; a name offered twice is refused."""
	found: dict[str, object] = {}
	for channel in channels:
		check_channel(channel)
		if channel.name in found:
			raise ContractError("channel_twice", channel.name)
		found[channel.name] = channel
	return found


def _optional_text(value: object) -> bool:
	return value is None or (isinstance(value, str) and bool(value))


def _outcome(result: Mapping) -> bool:
	"""Whether the status of an answer of `send` goes with its error, and its response is a text."""
	status, error, response = result.get("status"), result.get("error"), result.get("response")
	if response is not None and not isinstance(response, str):
		return False
	if status in AFTER_SEND_WITH_ERROR:
		return isinstance(error, str) and bool(error.strip())
	return status in AFTER_SEND and error is None


def check_sent(result: object) -> dict:
	"""The answer of `send`, as Versandbote records it."""
	if not isinstance(result, Mapping) or not _outcome(result):
		raise ContractError("sent_shape", repr(result))
	reference_type, reference_name = result.get("reference_type"), result.get("reference_name")
	if not (_optional_text(reference_type) and _optional_text(reference_name)):
		raise ContractError("sent_shape", repr(result))
	if (reference_type is None) != (reference_name is None):
		raise ContractError("sent_shape", repr(result))
	if not (_optional_text(result.get("sender_account")) and _optional_text(result.get("communication"))):
		raise ContractError("sent_shape", repr(result))
	recipients = _recipient_statuses(result, "sent_shape")
	told = {key: result[key] for key in ("error", "response") if result.get(key) is not None}
	return {
		**told,
		"recipients": recipients,
		"status": result["status"],
		"reference_type": reference_type,
		"reference_name": reference_name,
		"sender_account": result.get("sender_account"),
		"communication": result.get("communication"),
	}


def check_status(result: object) -> dict | None:
	"""The answer of `status`: None while nothing changed."""
	if result is None:
		return None
	if not isinstance(result, Mapping) or result.get("status") not in AFTER_STATUS:
		raise ContractError("status_shape", repr(result))
	error = result.get("error")
	if error is not None and not isinstance(error, str):
		raise ContractError("status_shape", repr(result))
	return {
		"status": result["status"],
		"error": error or None,
		"recipients": _recipient_statuses(result, "status_shape"),
	}


def _recipient_statuses(result: Mapping, code: str) -> dict:
	"""The status of each recipient an answer names, by address in lower case."""
	recipients = result.get("recipients") or {}
	if not isinstance(recipients, Mapping) or not all(
		isinstance(address, str) and state in RECIPIENT_STATUSES for address, state in recipients.items()
	):
		raise ContractError(code, repr(result))
	return {address.lower(): state for address, state in recipients.items()}


def check_contact(result: object) -> tuple[str, ...]:
	"""The answer of `contact`: a list of strings."""
	if not isinstance(result, list | tuple) or not all(isinstance(entry, str) for entry in result):
		raise ContractError("contact_shape", repr(result))
	return tuple(entry for entry in result if entry.strip())
