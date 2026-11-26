"""Kraken REST client: just the four calls a Run needs, using only the standard library."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import urllib.parse
import urllib.request
from decimal import Decimal
from typing import Callable

from yafb.retry import retried
from yafb.run import Market, MarketLookup, OrderReceipt, plain

API = "https://api.kraken.com"

# Kraken names a few coins differently from everyone else.
KRAKEN_SYMBOLS = {"BTC": "XBT", "DOGE": "XDG"}

Transport = Callable[[str, "bytes | None", dict], bytes]


def urllib_transport(url: str, data: bytes | None, headers: dict) -> bytes:
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def sign(path: str, nonce: str, body: str, secret: str) -> str:
    """Kraken's API-Sign: HMAC-SHA512(path + SHA256(nonce + body)) keyed with the base64-decoded secret."""
    digest = hashlib.sha256((nonce + body).encode()).digest()
    mac = hmac.new(base64.b64decode(secret), path.encode() + digest, hashlib.sha512)
    return base64.b64encode(mac.digest()).decode()


class KrakenError(Exception):
    pass


# Kraken error prefixes that mean "try again later"; anything else (bad key, permissions, arguments) is permanent.
TRANSIENT_KRAKEN_ERRORS = ("EService:", "EAPI:Rate limit", "EGeneral:Temporary")


def is_transient(error: Exception) -> bool:
    if isinstance(error, KrakenError):
        return str(error).startswith(TRANSIENT_KRAKEN_ERRORS)
    return isinstance(error, (OSError, ValueError))  # network trouble, or a non-JSON error page


class KrakenExchange:
    def __init__(self, api_key: str, api_secret: str, *, transport: Transport = urllib_transport,
                 clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep):
        self._key = api_key
        self._secret = api_secret
        self._transport = transport
        self._clock = clock
        self._sleep = sleep

    def markets(self, coins: list[str]) -> MarketLookup:
        pairs = self._public("/0/public/AssetPairs")
        eur_pairs = {info["wsname"]: (name, info) for name, info in pairs.items()
                     if info.get("wsname") and info.get("status", "online") == "online"}
        resolved, unknown = [], []
        for coin in (c.upper() for c in coins):
            match = eur_pairs.get(f"{KRAKEN_SYMBOLS.get(coin, coin)}/EUR")
            if match:
                resolved.append((coin, *match))
            else:
                unknown.append(coin)
        if not resolved:
            return MarketLookup(found=[], unknown=unknown)

        tickers = self._public("/0/public/Ticker?pair=" + ",".join(name for _, name, _ in resolved))
        found = [
            Market(coin=coin, pair=name, ask=Decimal(tickers[name]["a"][0]),
                   ordermin=Decimal(info["ordermin"]), costmin=Decimal(info.get("costmin", "0")),
                   lot_decimals=int(info["lot_decimals"]))
            for coin, name, info in resolved
        ]
        return MarketLookup(found=found, unknown=unknown)

    def eur_balance(self) -> Decimal:
        result = retried(lambda: self._private("/0/private/Balance", {}), self._sleep, "Kraken Balance",
                         is_transient)
        return Decimal(result.get("ZEUR", "0"))

    def buy(self, pair: str, volume: Decimal, validate: bool) -> OrderReceipt:
        params = {"pair": pair, "type": "buy", "ordertype": "market", "volume": plain(volume)}
        if validate:
            params["validate"] = "true"
        result = self._private("/0/private/AddOrder", params)  # never retried: see docs/adr/0002
        return OrderReceipt(description=result.get("descr", {}).get("order", ""),
                            txids=list(result.get("txid", [])))

    def _private(self, path: str, params: dict[str, str]) -> dict:
        nonce = str(int(self._clock() * 1000))
        body = urllib.parse.urlencode({"nonce": nonce, **params})
        headers = {
            "User-Agent": "yafb",
            "API-Key": self._key,
            "API-Sign": sign(path, nonce, body, self._secret),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        return self._parse(self._transport(API + path, body.encode(), headers))

    def _public(self, path: str) -> dict:
        return retried(lambda: self._parse(self._transport(API + path, None, {"User-Agent": "yafb"})),
                       self._sleep, f"Kraken {path}", is_transient)

    @staticmethod
    def _parse(raw: bytes) -> dict:
        payload = json.loads(raw)
        if payload.get("error"):
            raise KrakenError(", ".join(payload["error"]))
        return payload["result"]
