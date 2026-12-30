"""How long a sending waits for its stored file, without Frappe."""

from datetime import datetime, timedelta

DEFAULT_HOURS = 4


def waited_too_long(since: datetime | None, hours: int | None, now: datetime) -> bool:
	"""Whether a dispatch that has waited since `since` has waited longer than its rule allows; a rule without hours
	waits the default."""
	if since is None:
		return False
	return now - since > timedelta(hours=hours if hours and hours > 0 else DEFAULT_HOURS)
