# YAFB

Yet Another Finance Bot. Once a day, it buys the **smallest amount Kraken allows** of **one random coin** from your watchlist, then tells you on Telegram what happened.

It runs on a Raspberry Pi as a daily systemd timer. It needs only Python 3.11+ and its standard library: no packages, no Docker.

## How a Run works

1. Looks up each watchlist coin's EUR pair on Kraken (`BTC` → `XBT/EUR`, `DOGE` → `XDG/EUR`). Coins Kraken doesn't list are skipped and mentioned in the message.
2. Sizes the **Minimum Order** for each coin: the larger of Kraken's `ordermin` volume and its `costmin` (minimum cost in €, plus 1% so a small price dip isn't rejected) divided by the current ask price, rounded up to the pair's volume precision.
3. Keeps the coins that are **Affordable**: Minimum Order × ask × 1.01 must fit within your whole EUR balance on Kraken. The extra 1% covers the fee and price movement.
4. **Picks** one Affordable coin at random, with equal chances, and places a market buy for its Minimum Order.
5. Sends exactly **one Telegram message**:

| Message | Meaning |
|---|---|
| ✅ Bought | Live Run: the order was placed. Shows volume, price, € spent and the Kraken order id. |
| 🧪 Practice run | Kraken validated the order, but nothing was bought. |
| ⚠️ Budget too low | No coin is Affordable. Shows your balance and what the cheapest one needs. |
| ❌ Run failed | Something went wrong; the reason is included. It tries again tomorrow. |

Price, balance and pair lookups are retried up to 3 times. **The order is never retried**, because the bot keeps no history and a retry after a timeout could buy twice ([ADR 0002](docs/adr/0002-no-purchase-history.md)).

**Practice Runs are the default.** No money is spent until you set `live = true` in `config.toml`.

## Setup

### 1. Create a Kraken API key

On Kraken: *Settings → API → Create API key*. Name it `yafb` and enable **only**:

- ✅ **Query Funds**
- ✅ **Create & Modify Orders**

Leave **everything else off**, especially *Withdraw Funds*. Don't set a key password (2FA on the key), because the bot can't enter one. With these permissions, a leaked key can buy coins but can never move money off Kraken.

### 2. Create a Telegram bot

Message [@BotFather](https://t.me/BotFather) and send `/newbot` to get a **token**. Send your new bot any message so it's allowed to message you back. Then get your **chat id**, for example from [@userinfobot](https://t.me/userinfobot).

### 3. Deploy to the Pi

On the Pi (Raspberry Pi OS Bookworm or newer), as your normal user:

```bash
curl -fsSL https://raw.githubusercontent.com/stysiok/YAFB/main/deploy.sh | bash
```

The first time, it clones the repo to `~/yafb`, creates `~/.config/yafb/config.toml` and `~/.config/yafb/secrets.env`, installs the systemd units, and stops so you can fill those files in. Fill them in, then run:

```bash
~/yafb/deploy.sh
```

This turns on the daily timer (09:00 Pi local time). To use another time: `YAFB_RUN_AT=07:30 ~/yafb/deploy.sh`. Later runs of `deploy.sh` keep the time you chose.

### 4. Try it, then go live

```bash
~/yafb/bin/yafb --practice
```

When the 🧪 message looks right, set `live = true` in `~/.config/yafb/config.toml`. The next scheduled Run spends real money. `--practice` always forces a Practice Run, whatever the config says.

## Day to day

| Task | Command |
|---|---|
| Update to the latest code | `~/yafb/deploy.sh` (pulls, keeps your config) |
| Change the watchlist | edit `~/.config/yafb/config.toml` (takes effect from the next Run) |
| When is the next Run? | `systemctl list-timers yafb.timer` |
| Logs of past Runs | `journalctl -u yafb.service` |
| Run now | `sudo systemctl start yafb.service` |
| Pause the daily Run | `sudo systemctl disable --now yafb.timer` (`deploy.sh` keeps it paused) |
| Resume | `sudo systemctl enable --now yafb.timer` |

Exit codes: `0` bought, practised or budget too low; `1` Run failed or the Telegram message couldn't be sent; `2` bad config (reported on Telegram too, if the Telegram settings themselves are valid).

If the Pi was off at 09:00, the Run happens once as soon as it's back on (`Persistent=true`).

## Configuration

`~/.config/yafb/config.toml`:

```toml
watchlist = ["BTC", "ETH", "DOGE"]
telegram_chat_id = 123456789
live = false
```

`~/.config/yafb/secrets.env` (permissions `600`): `KRAKEN_API_KEY`, `KRAKEN_API_SECRET`, `TELEGRAM_BOT_TOKEN`. Environment variables of the same name take precedence.

Both files live outside the repo, which is public, so `git pull` never touches them ([ADR 0003](docs/adr/0003-config-outside-repo.md)).

## Development

```bash
uv run pytest
```

- `src/yafb/run.py`: one Run: Minimum Order, Affordable, Pick, Outcome message. Everything outside it is reached through the `Exchange` and `Notifier` interfaces, so the tests use fakes.
- `src/yafb/kraken.py`: Kraken REST client (signing, pairs, ticker, balance, order).
- `src/yafb/telegram.py`, `src/yafb/config.py`, `src/yafb/__main__.py`: the notifier, config loading and the entry point.
- [`GLOSSARY.md`](GLOSSARY.md) defines the vocabulary; [`docs/adr/`](docs/adr/) explains the decisions.
