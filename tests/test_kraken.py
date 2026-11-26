import json
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from yafb.kraken import KrakenError, KrakenExchange, sign
from yafb.run import Market

SECRET = "kQH5HW/8p1uGOVjbgWA7FunAmGO8lsSUXNsu3eow76sz84Q18fWxnyRzBHCd3pd5nE9qa99HAZtuZuj6F1huXg=="

# Trimmed from real /0/public/AssetPairs and /0/public/Ticker responses.
ASSET_PAIRS = {"error": [], "result": {
    "XXBTZEUR": {"altname": "XBTEUR", "wsname": "XBT/EUR", "base": "XXBT", "quote": "ZEUR",
                 "ordermin": "0.00006", "costmin": "0.45", "lot_decimals": 8, "status": "online"},
    "XXBTZUSD": {"altname": "XBTUSD", "wsname": "XBT/USD", "base": "XXBT", "quote": "ZUSD",
                 "ordermin": "0.00006", "costmin": "0.5", "lot_decimals": 8, "status": "online"},
    "XETHZEUR": {"altname": "ETHEUR", "wsname": "ETH/EUR", "base": "XETH", "quote": "ZEUR",
                 "ordermin": "0.002", "costmin": "0.45", "lot_decimals": 8, "status": "online"},
    "XDGEUR": {"altname": "XDGEUR", "wsname": "XDG/EUR", "base": "XXDG", "quote": "ZEUR",
               "ordermin": "50", "costmin": "0.45", "lot_decimals": 8, "status": "online"},
}}
TICKER = {"error": [], "result": {
    "XXBTZEUR": {"a": ["55357.80000", "1", "1.000"], "c": ["55360.30000", "0.00026902"]},
    "XDGEUR": {"a": ["0.051675400", "18745", "18745.000"], "c": ["0.051687800", "3749.5"]},
}}


class FakeTransport:
    """Answers by URL path; each path has a queue of responses (dicts are JSON, exceptions are raised)."""

    def __init__(self, responses):
        self.responses = {path: list(queue) for path, queue in responses.items()}
        self.calls = []

    def __call__(self, url, data, headers):
        path = url.split("api.kraken.com", 1)[1].split("?", 1)[0]
        self.calls.append((url, data, headers))
        response = self.responses[path].pop(0)
        if isinstance(response, Exception):
            raise response
        return json.dumps(response).encode()


def exchange(transport, nonce=1616492376594):
    return KrakenExchange(api_key="KEY", api_secret=SECRET, transport=transport,
                          clock=lambda: nonce / 1000, sleep=lambda seconds: None)


def test_signature_matches_krakens_documented_example():
    # Worked example from Kraken's REST API authentication docs.
    nonce = "1616492376594"
    body = "nonce=1616492376594&ordertype=limit&pair=XBTUSD&price=37500&type=buy&volume=1.25"

    assert sign("/0/private/AddOrder", nonce, body, SECRET) == (
        "4/dpxb3iT4tp/ZCVEwSnEsLxx0bqyhLpdfOpc6fn7OR8+UClSV5n9E6aSS8MPtnRfp32bAb0nmbRn6H8ndwLUQ=="
    )


def test_markets_resolve_common_symbols_to_eur_pairs_priced_at_the_ask():
    transport = FakeTransport({"/0/public/AssetPairs": [ASSET_PAIRS], "/0/public/Ticker": [TICKER]})

    lookup = exchange(transport).markets(["btc", "DOGE", "FOO"])

    assert lookup.found == [
        Market(coin="BTC", pair="XXBTZEUR", ask=Decimal("55357.80000"), ordermin=Decimal("0.00006"),
               costmin=Decimal("0.45"), lot_decimals=8),
        Market(coin="DOGE", pair="XDGEUR", ask=Decimal("0.051675400"), ordermin=Decimal("50"),
               costmin=Decimal("0.45"), lot_decimals=8),
    ]
    assert lookup.unknown == ["FOO"]
    ticker_url = transport.calls[1][0]
    assert ticker_url.endswith("?pair=XXBTZEUR,XDGEUR")


def test_eur_balance_is_read_with_a_signed_private_request():
    transport = FakeTransport({"/0/private/Balance": [{"error": [], "result": {"ZEUR": "123.4567", "XXBT": "0.1"}}]})

    balance = exchange(transport, nonce=1700000000123).eur_balance()

    assert balance == Decimal("123.4567")
    [(url, data, headers)] = transport.calls
    assert url == "https://api.kraken.com/0/private/Balance"
    assert data == b"nonce=1700000000123"
    assert headers["API-Key"] == "KEY"
    # Wiring check: the signing algorithm itself is pinned by the documented-example test above.
    assert headers["API-Sign"] == sign("/0/private/Balance", "1700000000123", "nonce=1700000000123", SECRET)


def test_eur_balance_is_zero_when_the_account_holds_no_euro():
    transport = FakeTransport({"/0/private/Balance": [{"error": [], "result": {"XXBT": "0.1"}}]})

    assert exchange(transport).eur_balance() == Decimal("0")


@pytest.mark.parametrize("validate", [True, False])
def test_buy_sends_a_market_order_for_the_exact_volume(validate):
    result = {"descr": {"order": "buy 50.00000000 XDGEUR @ market"}}
    if not validate:
        result["txid"] = ["OUF4EM-FRGI2-MQMWZD"]
    transport = FakeTransport({"/0/private/AddOrder": [{"error": [], "result": result}]})

    receipt = exchange(transport).buy("XDGEUR", Decimal("50.00000000"), validate=validate)

    [(_, data, _)] = transport.calls
    sent = parse_qs(data.decode())
    assert sent["pair"] == ["XDGEUR"]
    assert sent["type"] == ["buy"]
    assert sent["ordertype"] == ["market"]
    assert sent["volume"] == ["50"]  # plain fixed-point, never 5E+1
    assert sent.get("validate") == (["true"] if validate else None)
    assert receipt.description == "buy 50.00000000 XDGEUR @ market"
    assert receipt.txids == ([] if validate else ["OUF4EM-FRGI2-MQMWZD"])


def test_reads_are_retried_and_succeed_on_the_third_attempt():
    ok = {"error": [], "result": {"ZEUR": "10"}}
    transport = FakeTransport({"/0/private/Balance": [OSError("timed out"), {"error": ["EService:Unavailable"]}, ok]})

    assert exchange(transport).eur_balance() == Decimal("10")
    assert len(transport.calls) == 3


def test_reads_give_up_after_three_attempts_with_krakens_error():
    busy = {"error": ["EService:Busy"]}
    transport = FakeTransport({"/0/private/Balance": [busy, busy, busy]})

    with pytest.raises(KrakenError, match="EService:Busy"):
        exchange(transport).eur_balance()
    assert len(transport.calls) == 3


def test_the_order_is_never_retried():
    transport = FakeTransport({"/0/private/AddOrder": [OSError("timed out"), {"error": [], "result": {}}]})

    with pytest.raises(OSError, match="timed out"):
        exchange(transport).buy("XXBTZEUR", Decimal("0.00006"), validate=False)
    assert len(transport.calls) == 1


def test_permanent_kraken_errors_are_not_retried():
    transport = FakeTransport({"/0/private/Balance": [{"error": ["EAPI:Invalid key"]}]})

    with pytest.raises(KrakenError, match="EAPI:Invalid key"):
        exchange(transport).eur_balance()
    assert len(transport.calls) == 1


def test_pairs_without_a_websocket_name_are_ignored_instead_of_breaking_the_lookup():
    pairs = {"error": [], "result": {**ASSET_PAIRS["result"],
                                     "XXBTZEUR.d": {"altname": "XBTEUR.d", "base": "XXBT", "quote": "ZEUR"}}}
    transport = FakeTransport({"/0/public/AssetPairs": [pairs], "/0/public/Ticker": [TICKER]})

    lookup = exchange(transport).markets(["BTC"])

    assert [m.pair for m in lookup.found] == ["XXBTZEUR"]


def test_a_placed_order_keeps_its_txid_even_if_kraken_omits_the_description():
    transport = FakeTransport({"/0/private/AddOrder": [{"error": [], "result": {"txid": ["OTX-9"]}}]})

    receipt = exchange(transport).buy("XXBTZEUR", Decimal("0.00006"), validate=False)

    assert receipt.txids == ["OTX-9"]
