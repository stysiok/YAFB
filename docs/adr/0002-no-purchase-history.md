# No purchase history; the order is never retried

YAFB keeps no record of past Runs: the Pick is uniformly random among Affordable Coins and Kraken itself is the history. Because the bot cannot check whether an earlier attempt went through, placing the order is never retried — a timeout after Kraken accepted the order would otherwise buy twice. Read-only calls (prices, pairs, balance) and the Telegram message are retried, since repeating them is harmless.

## Consequences

- A failed or ambiguous order is reported as Failed and the bot simply tries again the next day.
- "Least recently bought" picking and a `/history` command were rejected because they would need this history; adding them later means introducing storage first.
