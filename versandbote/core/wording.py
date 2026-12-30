"""Which wording of payment an e-mail about a document takes, without Frappe.

The sibling app Forderungsbote declares on a Mode of Payment that it is collected by SEPA direct debit, and names the
mandate of an invoice. An invoice with nothing outstanding, because it is paid, settled by an advance or paid at the
point of sale, asks for nothing. An invoice whose every row of its payment schedule that carries an amount names a
mode collected by direct debit, and that names a mandate, announces the direct debit, as Forderungsbote writes it into
the e-invoice; an invoice that names no mandate, or a site without the declaration, takes the neutral wording, which
neither announces a debit nor asks for a transfer; any other invoice asks for a transfer."""

from collections.abc import Callable, Sequence
from decimal import Decimal

DIRECT_DEBIT = "direct_debit"
TRANSFER = "transfer"
NEUTRAL = "neutral"
SETTLED = "settled"
WORDINGS = (DIRECT_DEBIT, TRANSFER, NEUTRAL, SETTLED)


def payment_wording(
	rows: Sequence[tuple[str | None, Decimal]],
	collected: Callable[[str | None], bool] | None,
	*,
	mandate: str | None,
	outstanding: Decimal,
) -> str:
	"""`rows`: the mode of payment and the amount of each row of the payment schedule; `collected`: whether a mode is
	collected by direct debit, or None when the site has no such declaration; `mandate`: the mandate the invoice
	names, if any; `outstanding`: what is still to pay."""
	if outstanding <= 0:
		return SETTLED
	if collected is None:
		return NEUTRAL
	modes = [mode for mode, amount in rows if amount > 0]
	if modes and all(collected(mode) for mode in modes):
		return DIRECT_DEBIT if mandate else NEUTRAL
	return TRANSFER
