# Configuration and secrets live outside the repository

The repository is public and is deployed to the Pi by `git clone`/`git pull`. Configuration (`config.toml`: Watchlist, Telegram chat id, `live`) and secrets (`secrets.env`: Kraken key/secret, Telegram token) therefore live in `~/.config/yafb/`, created once from the example files by `deploy.sh` and never overwritten. A pull can never clobber settings, and nothing personal can be committed by accident.
