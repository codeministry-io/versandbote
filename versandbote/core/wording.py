"""Which wording of payment an e-mail about a document takes, without Frappe.

The sibling app Forderungsbote declares on a Mode of Payment that it is collected by SEPA direct debit, and names the
mandate of an invoice. An invoice with nothing outstanding, because it is paid, settled by an advance or paid at the
point of sale, asks for nothing. An invoice whose every row of its payment schedule names a mode collected by direct
debit, and that names a mandate, announces the direct debit; an invoice that names no mandate, or a site without the
declaration, takes the neutral wording, which neither announces a debit nor asks for a transfer; any other invoice asks
for a transfer."""

from collections.abc import Collection, Sequence
from decimal import Decimal

DIRECT_DEBIT = "direct_debit"
TRANSFER = "transfer"
NEUTRAL = "neutral"
SETTLED = "settled"
WORDINGS = (DIRECT_DEBIT, TRANSFER, NEUTRAL, SETTLED)


def payment_wording(
	modes: Sequence[str | None],
	collected: Collection[str] | None,
	*,
	mandate: str | None,
	outstanding: Decimal,
) -> str:
	"""`modes`: the mode of payment of each row of the payment schedule; `collected`: the modes declared as collected
	by direct debit, or None when the site has no such declaration; `mandate`: the mandate the invoice names, if any;
	`outstanding`: what is still to pay."""
	if outstanding <= 0:
		return SETTLED
	if collected is None:
		return NEUTRAL
	if modes and all(mode in collected for mode in modes):
		return DIRECT_DEBIT if mandate else NEUTRAL
	return TRANSFER
