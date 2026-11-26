import random
from decimal import Decimal

from yafb.run import Market, MarketLookup, OrderReceipt, Outcome, run


class FakeExchange:
    def __init__(self, markets, balance, unknown=(), fail_on=None):
        self._markets = markets
        self._balance = Decimal(balance)
        self._unknown = list(unknown)
        self._fail_on = fail_on
        self.orders = []

    def markets(self, coins):
        if self._fail_on == "markets":
            raise RuntimeError("Kraken unreachable")
        return MarketLookup(found=list(self._markets), unknown=self._unknown)

    def eur_balance(self):
        if self._fail_on == "balance":
            raise RuntimeError("EAPI:Invalid key")
        return self._balance

    def buy(self, pair, volume, validate):
        if self._fail_on == "buy":
            raise RuntimeError("EOrder:Insufficient funds")
        self.orders.append((pair, volume, validate))
        return OrderReceipt(description=f"buy {volume} {pair} @ market", txids=[] if validate else ["OTX-1"])


class FakeNotifier:
    def __init__(self):
        self.messages = []

    def send(self, text):
        self.messages.append(text)


BTC = Market(coin="BTC", pair="XXBTZEUR", ask=Decimal("55357.8"), ordermin=Decimal("0.00006"),
             costmin=Decimal("0.45"), lot_decimals=8)


def test_practice_run_validates_the_minimum_order_of_the_only_affordable_coin():
    exchange = FakeExchange([BTC], balance="100")
    notifier = FakeNotifier()

    outcome = run(["BTC"], exchange, notifier, live=False, rng=random.Random(1))

    assert outcome is Outcome.PRACTISED
    assert exchange.orders == [("XXBTZEUR", Decimal("0.00006"), True)]
    assert len(notifier.messages) == 1
    assert notifier.messages[0].startswith("🧪")
    assert "BTC" in notifier.messages[0]


def test_live_run_places_the_order_and_reports_what_was_spent():
    exchange = FakeExchange([BTC], balance="100")
    notifier = FakeNotifier()

    outcome = run(["BTC"], exchange, notifier, live=True, rng=random.Random(1))

    assert outcome is Outcome.BOUGHT
    assert exchange.orders == [("XXBTZEUR", Decimal("0.00006"), False)]
    [message] = notifier.messages
    assert message.startswith("✅")
    assert "0.00006 BTC" in message
    assert "3.32 €" in message  # 0.00006 × 55357.8 = 3.321468
    assert "OTX-1" in message


def test_minimum_order_is_raised_to_meet_the_minimum_cost_rounded_up_to_lot_precision():
    # ordermin costs only 0.10 €, below costmin 0.45 € → 0.45 / 100 = 0.0045 → rounded up to 3 decimals = 0.005
    cheap = Market(coin="ABC", pair="ABCEUR", ask=Decimal("100"), ordermin=Decimal("0.001"),
                   costmin=Decimal("0.45"), lot_decimals=3)
    exchange = FakeExchange([cheap], balance="100")

    run(["ABC"], exchange, FakeNotifier(), live=True, rng=random.Random(1))

    assert exchange.orders == [("ABCEUR", Decimal("0.005"), False)]


def test_budget_too_low_places_no_order_and_says_how_much_is_needed():
    # BTC Minimum Order costs 3.32 €; with the 1 % safety margin it needs 3.36 € (3.3547 rounded up)
    exchange = FakeExchange([BTC], balance="3.34")
    notifier = FakeNotifier()

    outcome = run(["BTC"], exchange, notifier, live=True, rng=random.Random(1))

    assert outcome is Outcome.BUDGET_TOO_LOW
    assert exchange.orders == []
    [message] = notifier.messages
    assert message.startswith("⚠️")
    assert "3.34 €" in message
    assert "3.36 €" in message


def test_pick_is_random_among_affordable_coins_and_every_affordable_coin_can_be_picked():
    eth = Market(coin="ETH", pair="XETHZEUR", ask=Decimal("2500"), ordermin=Decimal("0.002"),
                 costmin=Decimal("0.45"), lot_decimals=8)  # 5.00 €
    doge = Market(coin="DOGE", pair="XDGEUR", ask=Decimal("0.05"), ordermin=Decimal("50"),
                  costmin=Decimal("0.45"), lot_decimals=8)  # 2.50 €
    pricey = Market(coin="XYZ", pair="XYZEUR", ask=Decimal("1000"), ordermin=Decimal("1"),
                    costmin=Decimal("0.45"), lot_decimals=8)  # 1000 €, never Affordable with 10 €

    picked = set()
    for seed in range(50):
        exchange = FakeExchange([pricey, eth, doge], balance="10")
        run(["XYZ", "ETH", "DOGE"], exchange, FakeNotifier(), live=True, rng=random.Random(seed))
        [(pair, _, _)] = exchange.orders
        picked.add(pair)

    assert picked == {"XETHZEUR", "XDGEUR"}


import pytest


@pytest.mark.parametrize("fail_on, reason", [
    ("markets", "Kraken unreachable"),
    ("balance", "EAPI:Invalid key"),
    ("buy", "EOrder:Insufficient funds"),
])
def test_exchange_failure_is_reported_as_failed_with_the_reason(fail_on, reason):
    exchange = FakeExchange([BTC], balance="100", fail_on=fail_on)
    notifier = FakeNotifier()

    outcome = run(["BTC"], exchange, notifier, live=True, rng=random.Random(1))

    assert outcome is Outcome.FAILED
    [message] = notifier.messages
    assert message.startswith("❌")
    assert reason in message


def test_coins_not_found_on_kraken_are_mentioned_in_the_message():
    exchange = FakeExchange([BTC], balance="100", unknown=["FOO"])
    notifier = FakeNotifier()

    run(["BTC", "FOO"], exchange, notifier, live=True, rng=random.Random(1))

    [message] = notifier.messages
    assert message.startswith("✅")
    assert "Not found on Kraken: FOO" in message


def test_run_fails_when_no_watchlist_coin_is_found_on_kraken():
    exchange = FakeExchange([], balance="100", unknown=["FOO", "BAR"])
    notifier = FakeNotifier()

    outcome = run(["FOO", "BAR"], exchange, notifier, live=True, rng=random.Random(1))

    assert outcome is Outcome.FAILED
    assert exchange.orders == []
    [message] = notifier.messages
    assert message.startswith("❌")
    assert "Not found on Kraken: FOO, BAR" in message


def test_notification_failure_propagates_after_the_order_was_placed():
    class BrokenNotifier:
        def send(self, text):
            raise OSError("Telegram unreachable")

    exchange = FakeExchange([BTC], balance="100")

    with pytest.raises(OSError, match="Telegram unreachable"):
        run(["BTC"], exchange, BrokenNotifier(), live=True, rng=random.Random(1))

    assert len(exchange.orders) == 1


def test_coins_not_found_on_kraken_are_still_mentioned_when_a_later_step_fails():
    exchange = FakeExchange([BTC], balance="100", unknown=["FOO"], fail_on="balance")
    notifier = FakeNotifier()

    run(["BTC", "FOO"], exchange, notifier, live=True, rng=random.Random(1))

    [message] = notifier.messages
    assert "EAPI:Invalid key" in message
    assert "Not found on Kraken: FOO" in message


def test_failed_order_warns_that_it_may_have_gone_through_instead_of_claiming_nothing_was_bought():
    exchange = FakeExchange([BTC], balance="100", fail_on="buy")
    notifier = FakeNotifier()

    run(["BTC"], exchange, notifier, live=True, rng=random.Random(1))

    [message] = notifier.messages
    assert "nothing bought" not in message
    assert "check Kraken" in message


def test_minimum_order_keeps_a_margin_above_the_minimum_cost_so_a_small_dip_is_not_rejected():
    # costmin 0.45 € × 1.01 = 0.4545 € at ask 1 → 0.4545, rounded up to 2 decimals = 0.46 (not 0.45)
    coin = Market(coin="ABC", pair="ABCEUR", ask=Decimal("1"), ordermin=Decimal("0.01"),
                  costmin=Decimal("0.45"), lot_decimals=2)
    exchange = FakeExchange([coin], balance="100")

    run(["ABC"], exchange, FakeNotifier(), live=True, rng=random.Random(1))

    assert exchange.orders == [("ABCEUR", Decimal("0.46"), False)]
