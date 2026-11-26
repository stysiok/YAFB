"""Retry for calls that are safe to repeat (reads, notifications). Never wrap the order with this."""

from __future__ import annotations

import logging
from typing import Callable, TypeVar

T = TypeVar("T")
log = logging.getLogger(__name__)

ATTEMPTS = 3
PAUSE_SECONDS = 5.0


def retried(call: Callable[[], T], sleep: Callable[[float], None], what: str,
            transient: Callable[[Exception], bool] = lambda error: True) -> T:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return call()
        except Exception as error:
            if attempt == ATTEMPTS or not transient(error):
                raise
            log.warning("%s failed (attempt %d of %d): %s", what, attempt, ATTEMPTS, error)
            sleep(PAUSE_SECONDS * attempt)
    raise AssertionError("unreachable")
