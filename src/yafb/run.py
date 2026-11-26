"""One daily Run: pick an Affordable Coin from the Watchlist and buy its Minimum Order."""

from __future__ import annotations

import enum
import logging
import random
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, Decimal
from typing import Protocol

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Market:
    """A Coin's EUR Pair on the exchange, with what is needed to size a Minimum Order."""

    coin: str
    pair: str
    ask: Decimal
    ordermin: Decimal
    costmin: Decimal
    lot_decimals: int


@dataclass(frozen=True)
class MarketLookup:
    found: list[Market]
    unknown: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class OrderReceipt:
    description: str
    txids: list[str]


class Exchange(Protocol):
    def markets(self, coins: list[str]) -> MarketLookup: ...
    def eur_balance(self) -> Decimal: ...
    def buy(self, pair: str, volume: Decimal, validate: bool) -> OrderReceipt: ...


class Notifier(Protocol):
    def send(self, text: str) -> None: ...


class Outcome(enum.Enum):
    BOUGHT = "bought"
    PRACTISED = "practised"
    BUDGET_TOO_LOW = "budget_too_low"
    FAILED = "failed"


def run(watchlist: list[str], exchange: Exchange, notifier: Notifier, *, live: bool,
        rng: random.Random) -> Outcome:
    """Execute one Run and report its Outcome in exactly one message.

    Exchange failures become a Failed Outcome; a failure to send the message propagates to the caller.
    """
    unknown: list[str] = []
    try:
        lookup = exchange.markets(watchlist)
        unknown = lookup.unknown
        outcome, message = _buy_from(lookup.found, exchange, live=live, rng=rng)
    except OrderUncertain as error:
        log.exception("Order failed")
        outcome, message = Outcome.FAILED, (
            f"❌ Run failed while placing the order\n{error.__cause__}\n"
            f"The order may still have gone through, check Kraken before the next Run"
        )
    except Exception as error:  # any other exchange problem ends the Run as Failed, never silently
        log.exception("Run failed")
        outcome, message = Outcome.FAILED, f"❌ Run failed, nothing bought\n{error}"
    if unknown:
        message += f"\nNot found on Kraken: {', '.join(unknown)}"
    log.info("Run finished: %s\n%s", outcome.value, message)
    notifier.send(message)
    return outcome


class OrderUncertain(Exception):
    """Placing the order failed in a way that does not prove nothing was bought (e.g. a timeout)."""


def _buy_from(markets: list[Market], exchange: Exchange, *, live: bool,
              rng: random.Random) -> tuple[Outcome, str]:
    if not markets:
        return Outcome.FAILED, "❌ Run failed, nothing bought\nNo coin from the Watchlist is traded on Kraken in EUR"
    budget = exchange.eur_balance()
    affordable = [m for m in markets if required_budget(m) <= budget]
    if not affordable:
        cheapest = min(required_budget(m) for m in markets)
        return Outcome.BUDGET_TOO_LOW, (
            f"⚠️ Budget too low, nothing bought\n"
            f"Kraken balance: {_eur(budget)} €\n"
            f"Cheapest Minimum Order needs: {_eur_up(cheapest)} €"
        )
    pick = rng.choice(affordable)
    volume = minimum_order(pick)
    try:
        receipt = exchange.buy(pick.pair, volume, validate=not live)
    except Exception as error:
        raise OrderUncertain() from error
    cost = _eur(volume * pick.ask)
    if live:
        return Outcome.BOUGHT, (
            f"✅ Bought {plain(volume)} {pick.coin} at {_eur(pick.ask)} €\n"
            f"Spent ≈ {cost} €\n"
            f"Order: {', '.join(receipt.txids)}"
        )
    return Outcome.PRACTISED, (
        f"🧪 Practice run, nothing bought\n"
        f"Would buy {plain(volume)} {pick.coin} at {_eur(pick.ask)} €\n"
        f"Would spend ≈ {cost} €"
    )


def minimum_order(market: Market) -> Decimal:
    """Smallest volume satisfying ordermin and costmin (plus margin), rounded up to the Pair's lot precision."""
    volume = max(market.ordermin, market.costmin * SAFETY_MARGIN / market.ask)
    step = Decimal(1).scaleb(-market.lot_decimals)
    return volume.quantize(step, rounding=ROUND_CEILING)


SAFETY_MARGIN = Decimal("1.01")  # covers the trading fee and price movement before the market order fills


def required_budget(market: Market) -> Decimal:
    """EUR that must be available for a Coin to count as Affordable."""
    return minimum_order(market) * market.ask * SAFETY_MARGIN


def plain(amount: Decimal) -> str:
    """Fixed-point text without trailing zeros or exponent: 50 → '50', 0.00006000 → '0.00006'."""
    text = format(amount, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _eur(amount: Decimal) -> str:
    return f"{amount.quantize(Decimal('0.01'))}"


def _eur_up(amount: Decimal) -> str:
    return f"{amount.quantize(Decimal('0.01'), rounding=ROUND_CEILING)}"
