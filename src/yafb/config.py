"""Loads ~/.config/yafb/config.toml and the secrets passed in as environment variables."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    watchlist: list[str]
    telegram_chat_id: int
    live: bool
    kraken_api_key: str
    kraken_api_secret: str
    telegram_bot_token: str


def read_secrets(path: Path, environ: Mapping[str, str]) -> dict[str, str]:
    """KEY=VALUE lines from secrets.env (systemd EnvironmentFile syntax), overridden by real environment variables."""
    values: dict[str, str] = {}
    try:
        text = path.read_text() if path.exists() else ""
    except OSError as error:
        raise ConfigError(f"Cannot read {path}: {error.strerror}") from None
    if text:
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            values[key.strip()] = value
    return {**values, **environ}


SECRET_NAMES = ("KRAKEN_API_KEY", "KRAKEN_API_SECRET", "TELEGRAM_BOT_TOKEN")
TELEGRAM_TOKEN = re.compile(r"\d+:[\w-]+")


def load_config(path: Path, env: Mapping[str, str]) -> Config:
    try:
        data = tomllib.loads(path.read_text())
    except FileNotFoundError:
        raise ConfigError(f"Config file not found: {path}") from None
    except OSError as error:
        raise ConfigError(f"Cannot read {path}: {error.strerror}") from None
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path} is not valid TOML: {error}") from None

    watchlist = data.get("watchlist")
    if not isinstance(watchlist, list) or not watchlist or not all(isinstance(c, str) and c for c in watchlist):
        raise ConfigError(f'{path}: watchlist must be a non-empty list of coin symbols, e.g. ["BTC", "ETH"]')

    chat_id = data.get("telegram_chat_id")
    if not isinstance(chat_id, int) or isinstance(chat_id, bool):
        raise ConfigError(f"{path}: telegram_chat_id must be a number")

    live = data.get("live", False)
    if not isinstance(live, bool):
        raise ConfigError(f"{path}: live must be true or false (without quotes)")

    missing = [name for name in SECRET_NAMES if not env.get(name)]
    if missing:
        raise ConfigError(f"Missing secrets: {', '.join(missing)} (set them in ~/.config/yafb/secrets.env)")

    if not TELEGRAM_TOKEN.fullmatch(env["TELEGRAM_BOT_TOKEN"]):
        # Never echo the value: it is a secret, and a malformed one may still be mostly correct.
        raise ConfigError("TELEGRAM_BOT_TOKEN does not look like a bot token (expected 123456:ABC-xyz, no spaces or comments)")

    return Config(
        watchlist=list(dict.fromkeys(coin.upper() for coin in watchlist)),
        telegram_chat_id=chat_id,
        live=live,
        kraken_api_key=env["KRAKEN_API_KEY"],
        kraken_api_secret=env["KRAKEN_API_SECRET"],
        telegram_bot_token=env["TELEGRAM_BOT_TOKEN"],
    )
