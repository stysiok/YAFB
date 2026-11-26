from pathlib import Path

import pytest

from yafb.config import ConfigError, load_config

SECRETS = {"KRAKEN_API_KEY": "key", "KRAKEN_API_SECRET": "secret", "TELEGRAM_BOT_TOKEN": "123:token-AB_c"}


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.toml"
    path.write_text(text)
    return path


def test_config_and_secrets_are_loaded_and_live_defaults_to_practice(tmp_path):
    path = write(tmp_path, 'watchlist = ["BTC", "eth"]\ntelegram_chat_id = 123456789\n')

    config = load_config(path, SECRETS)

    assert config.watchlist == ["BTC", "ETH"]
    assert config.telegram_chat_id == 123456789
    assert config.live is False
    assert (config.kraken_api_key, config.kraken_api_secret, config.telegram_bot_token) == ("key", "secret", "123:token-AB_c")


def test_missing_secrets_are_all_named(tmp_path):
    path = write(tmp_path, 'watchlist = ["BTC"]\ntelegram_chat_id = 1\n')

    with pytest.raises(ConfigError, match="KRAKEN_API_SECRET, TELEGRAM_BOT_TOKEN"):
        load_config(path, {"KRAKEN_API_KEY": "key", "TELEGRAM_BOT_TOKEN": ""})


@pytest.mark.parametrize("toml, field", [
    ('telegram_chat_id = 1\n', "watchlist"),
    ('watchlist = []\ntelegram_chat_id = 1\n', "watchlist"),
    ('watchlist = "BTC"\ntelegram_chat_id = 1\n', "watchlist"),
    ('watchlist = ["BTC"]\n', "telegram_chat_id"),
    ('watchlist = ["BTC"]\ntelegram_chat_id = "abc"\n', "telegram_chat_id"),
    # Spending real money must be an explicit boolean, never a string that merely looks truthy.
    ('watchlist = ["BTC"]\ntelegram_chat_id = 1\nlive = "true"\n', "live"),
    ('watchlist = ["BTC"\n', "not valid TOML"),
])
def test_invalid_config_names_the_problem(tmp_path, toml, field):
    with pytest.raises(ConfigError, match=field):
        load_config(write(tmp_path, toml), SECRETS)


def test_missing_config_file_says_where_it_was_expected(tmp_path):
    with pytest.raises(ConfigError, match="config.toml"):
        load_config(tmp_path / "config.toml", SECRETS)


def test_secrets_file_is_read_and_environment_variables_take_precedence(tmp_path):
    from yafb.config import read_secrets

    secrets = tmp_path / "secrets.env"
    secrets.write_text(
        "# Kraken\n"
        "KRAKEN_API_KEY=file-key\n"
        "KRAKEN_API_SECRET='abc+/def=='\n"
        "\n"
        'TELEGRAM_BOT_TOKEN="123:XYZ"\n'
    )

    env = read_secrets(secrets, {"KRAKEN_API_KEY": "env-key"})

    assert env["KRAKEN_API_KEY"] == "env-key"
    assert env["KRAKEN_API_SECRET"] == "abc+/def=="
    assert env["TELEGRAM_BOT_TOKEN"] == "123:XYZ"


def test_missing_secrets_file_falls_back_to_the_environment(tmp_path):
    from yafb.config import read_secrets

    assert read_secrets(tmp_path / "secrets.env", {"A": "1"}) == {"A": "1"}


def test_watchlist_duplicates_are_removed_so_the_pick_stays_uniform(tmp_path):
    path = write(tmp_path, 'watchlist = ["BTC", "btc", "ETH"]\ntelegram_chat_id = 1\n')

    assert load_config(path, SECRETS).watchlist == ["BTC", "ETH"]


def test_malformed_telegram_token_is_rejected_without_echoing_it(tmp_path):
    path = write(tmp_path, 'watchlist = ["BTC"]\ntelegram_chat_id = 1\n')

    with pytest.raises(ConfigError, match="TELEGRAM_BOT_TOKEN") as raised:
        load_config(path, {**SECRETS, "TELEGRAM_BOT_TOKEN": "123:secret # comment"})
    assert "secret" not in str(raised.value)


def test_unreadable_secrets_file_is_a_config_error(tmp_path):
    from yafb.config import read_secrets

    secrets = tmp_path / "secrets.env"
    secrets.write_text("KRAKEN_API_KEY=x\n")
    secrets.chmod(0)
    try:
        with pytest.raises(ConfigError, match="secrets.env"):
            read_secrets(secrets, {})
    finally:
        secrets.chmod(0o600)
