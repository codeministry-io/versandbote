"""The status of a dispatch and of each of its recipients, and how the status of an entry of Frappe's e-mail queue
becomes one.

Frappe sets an entry of the e-mail queue to Not Sent, Sending, Sent, Partially Sent or Error, and each recipient of it
to Sent once the mail went to that recipient. It retries an entry that failed until its retry limit and only then sets
Error, so only Sent and Error are final. An entry that no longer exists, because a person deleted it or the log was
cleared, leaves it unknown whether the mail went out: such a dispatch is Unknown and is not offered for sending again,
so that nothing is sent twice by accident."""

from collections.abc import Mapping

WAITING = "Waiting"
QUEUED = "Queued"
SENT = "Sent"
FAILED = "Failed"
UNKNOWN = "Unknown"
NOT_SENT = "Not Sent"
STATUSES = (WAITING, QUEUED, SENT, FAILED, UNKNOWN, NOT_SENT)
RECIPIENT_STATUSES = (QUEUED, SENT, FAILED, UNKNOWN)
# The longest error a dispatch keeps.
LONGEST_ERROR = 500
QUEUE_GONE = "The entry of the e-mail queue no longer exists, so whether the mail went out is unknown."


def short_error(text: str | None) -> str:
	"""The last line of an error that says something, such as the last line of a traceback, cut to a length a list
	shows."""
	found = [line.strip() for line in (text or "").splitlines() if line.strip()]
	return found[-1][:LONGEST_ERROR] if found else ""


def from_email_queue(status: str | None, error: str | None = None, recipients: Mapping | None = None) -> dict:
	"""The status of a dispatch and of its recipients for the status of its entry of the e-mail queue and of the
	recipients of that entry (address: status of the row); a `status` of None means the entry is gone."""
	rows = {address.lower(): row for address, row in (recipients or {}).items()}
	if status is None:
		return {"status": UNKNOWN, "error": QUEUE_GONE, "recipients": dict.fromkeys(rows, UNKNOWN)}
	if status == "Sent":
		return {"status": SENT, "error": None, "recipients": dict.fromkeys(rows, SENT)}
	if status == "Error":
		each = {address: SENT if row == "Sent" else FAILED for address, row in rows.items()}
		failed = FAILED in each.values() or not each
		return {
			"status": FAILED if failed else SENT,
			"error": (short_error(error) or "Error") if failed else None,
			"recipients": each,
		}
	return {"status": QUEUED, "error": None, "recipients": {}}
