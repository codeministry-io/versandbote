"""The status of a dispatch, and how the status of an entry of Frappe's e-mail queue becomes one.

Frappe sets an entry of the e-mail queue to Not Sent, Sending, Sent, Partially Sent or Error. It retries an entry that
failed with Not Sent or Partially Sent until its retry limit and only then sets Error, so only Sent and Error are final.
"""

WAITING = "Waiting"
QUEUED = "Queued"
SENT = "Sent"
FAILED = "Failed"
STATUSES = (WAITING, QUEUED, SENT, FAILED)
# The longest error a dispatch keeps; the rest is in the Error Log of the channel.
LONGEST_ERROR = 500
QUEUE_GONE = "The entry of the e-mail queue no longer exists."


def short_error(text: str | None) -> str:
	"""The last line of an error that says something, such as the last line of a traceback, cut to a length a list
	shows."""
	found = [line.strip() for line in (text or "").splitlines() if line.strip()]
	return found[-1][:LONGEST_ERROR] if found else ""


def from_email_queue(status: str | None, error: str | None = None) -> dict:
	"""The status of a dispatch for the status of its entry of the e-mail queue, None when the entry is gone."""
	if status is None:
		return {"status": FAILED, "error": QUEUE_GONE}
	if status == "Sent":
		return {"status": SENT}
	if status == "Error":
		return {"status": FAILED, "error": short_error(error) or "Error"}
	return {"status": QUEUED}
