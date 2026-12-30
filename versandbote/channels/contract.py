"""The contract of a channel, without Frappe (docs/en/interfaces.md, "Register a channel").

A channel is any object with the attributes below; an app that offers one names it in its hook versandbote_channels and
imports nothing of Versandbote. Versandbote checks the object when it reads the hook, and every answer of the channel
before it records it, so that a channel that answers otherwise fails one dispatch and is never trusted."""

import re
from collections.abc import Iterable, Mapping

NAME = re.compile(r"[a-z][a-z0-9_]*")
CALLABLES = ("send", "status", "contact")
AFTER_SEND = ("Queued", "Sent")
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


def check_sent(result: object) -> dict:
	"""The answer of `send`, as Versandbote records it."""
	if not isinstance(result, Mapping) or result.get("status") not in AFTER_SEND:
		raise ContractError("sent_shape", repr(result))
	reference_type, reference_name = result.get("reference_type"), result.get("reference_name")
	if not (_optional_text(reference_type) and _optional_text(reference_name)):
		raise ContractError("sent_shape", repr(result))
	if (reference_type is None) != (reference_name is None):
		raise ContractError("sent_shape", repr(result))
	if not (_optional_text(result.get("sender_account")) and _optional_text(result.get("communication"))):
		raise ContractError("sent_shape", repr(result))
	recipients = _recipient_statuses(result, "sent_shape")
	return {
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
