# A single standard-library Python script, not services

The predecessor (LooseFunds) split one daily purchase across planner, investor, processor and notifier services with RabbitMQ, Postgres/Marten and an outbox. YAFB does the same job as one Python package that uses only the standard library at runtime, triggered once a day by a systemd timer on a Raspberry Pi. Kraken request signing and a Telegram message are a few lines each with `urllib`/`hmac`, so there is nothing to install, containerise or keep updated on the Pi.

## Considered Options

- **C#/.NET worker**: fine, but needs the .NET runtime on the Pi and a long-running process for one action per day.
- **Docker (as in Cthulhu)**: adds image builds for ARM and a daemon for no benefit at this size.
- **Third-party clients (`krakenex`, `pyTelegramBotAPI`)**: would require a virtualenv on the Pi; the API surface we use is four endpoints.
