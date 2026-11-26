"""Sends the Run's single message to the user's Telegram chat."""

from __future__ import annotations

import json
import time
import urllib.request
from typing import Callable

from yafb.retry import retried


class TelegramError(Exception):
    pass


class TelegramNotifier:
    def __init__(self, token: str, chat_id: int, *, sleep: Callable[[float], None] = time.sleep):
        self._token = token
        self._url = f"https://api.telegram.org/bot{token}/sendMessage"
        self._chat_id = chat_id
        self._sleep = sleep

    def send(self, text: str) -> None:
        body = json.dumps({"chat_id": self._chat_id, "text": text}).encode()

        def post() -> None:
            try:
                request = urllib.request.Request(self._url, data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(request, timeout=30) as response:
                    ok = json.loads(response.read()).get("ok")
            except Exception as error:
                # The token is part of the URL; make sure it can never reach the logs via an error message.
                raise TelegramError(str(error).replace(self._token, "<token>")) from None
            if not ok:
                raise TelegramError("Telegram rejected the message")

        # Sending twice is harmless, so failures are retried like any read.
        retried(post, self._sleep, "Telegram sendMessage")
