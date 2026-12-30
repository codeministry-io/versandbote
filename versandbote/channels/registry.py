"""The channels of the site: every object named in the hook versandbote_channels of an installed app, checked against
the contract (contract.py). The hook is read anew at each call, so a channel of an app installed later is found."""

import frappe
from frappe import _

from versandbote import messages
from versandbote.channels import contract

HOOK = "versandbote_channels"


def channels() -> dict[str, object]:
	return contract.collect(frappe.get_attr(path) for path in frappe.get_hooks(HOOK))


def channel(name: str) -> object:
	found = channels().get(name or "")
	if found is None:
		raise frappe.DoesNotExistError(_(messages.RULE_PROBLEMS["channel_unknown"]))
	return found
