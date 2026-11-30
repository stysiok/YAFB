"""`python3 -m yafb [--practice]`: perform one Run now.

Exit codes: 0 bought / practised / budget too low, 1 Run failed or the message could not be sent, 2 bad config.
"""

from __future__ import annotations

import argparse
import logging
import os
import random
import sys
import tomllib
from pathlib import Path

from yafb.config import TELEGRAM_TOKEN, ConfigError, load_config, read_secrets
from yafb.kraken import KrakenExchange
from yafb.net import prefer_ipv4
from yafb.run import Outcome, run
from yafb.telegram import TelegramNotifier

CONFIG_DIR = Path(os.environ.get("YAFB_CONFIG_DIR", Path.home() / ".config" / "yafb"))

log = logging.getLogger("yafb")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="yafb", description="Buy the Minimum Order of one random Coin on Kraken.")
    parser.add_argument("--practice", action="store_true",
                        help="validate the order without buying, even if config.toml says live = true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stdout)
    prefer_ipv4()

    try:
        config = load_config(CONFIG_DIR / "config.toml", read_secrets(CONFIG_DIR / "secrets.env", os.environ))
    except ConfigError as error:
        log.error("%s", error)
        _report_config_error(error)
        return 2

    live = config.live and not args.practice
    log.info("Starting %s Run for %s", "live" if live else "practice", ", ".join(config.watchlist))
    exchange = KrakenExchange(config.kraken_api_key, config.kraken_api_secret)
    notifier = TelegramNotifier(config.telegram_bot_token, config.telegram_chat_id)
    try:
        outcome = run(config.watchlist, exchange, notifier, live=live, rng=random.SystemRandom())
    except Exception:
        log.exception("Could not send the Telegram message; the Run's result is logged above")
        return 1
    return 1 if outcome is Outcome.FAILED else 0


def _report_config_error(error: ConfigError) -> None:
    """Best effort: if the Telegram settings themselves are usable, still send the Run's one message."""
    try:
        token = read_secrets(CONFIG_DIR / "secrets.env", os.environ).get("TELEGRAM_BOT_TOKEN", "")
        chat_id = tomllib.loads((CONFIG_DIR / "config.toml").read_text()).get("telegram_chat_id")
        if TELEGRAM_TOKEN.fullmatch(token) and isinstance(chat_id, int) and not isinstance(chat_id, bool):
            TelegramNotifier(token, chat_id).send(f"❌ Run failed, nothing bought\nConfiguration problem: {error}")
    except Exception as notify_error:
        log.error("Could not report the configuration problem on Telegram: %s", notify_error)


if __name__ == "__main__":
    sys.exit(main())
