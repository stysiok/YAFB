#!/usr/bin/env bash
# Installs or updates YAFB on a Raspberry Pi. Safe to run any number of times.
#
#   First time:  curl -fsSL https://raw.githubusercontent.com/stysiok/YAFB/main/deploy.sh | bash
#   Afterwards:  ~/yafb/deploy.sh
#
# Clones (or pulls) the repo into ~/yafb, creates ~/.config/yafb/ from the examples on first run,
# and installs the systemd service + daily timer. Runs as your user; sudo is used only for systemd.
#
# Overrides: YAFB_DIR (default ~/yafb), YAFB_RUN_AT (default: keep the current time, or 09:00 on first install).
#
# The timer is switched on only once, after the config is filled in. If you later pause it with
# `sudo systemctl disable --now yafb.timer`, re-running this script to update the code keeps it paused.

set -euo pipefail

main() {
    local repo_url="https://github.com/stysiok/YAFB.git"
    local app_dir="${YAFB_DIR:-$HOME/yafb}"
    local config_dir="$HOME/.config/yafb"
    local timer_file=/etc/systemd/system/yafb.timer
    local enabled_marker="$config_dir/.timer-was-enabled"
    local run_at="${YAFB_RUN_AT:-}"
    if [[ -z "$run_at" && -f "$timer_file" ]]; then
        run_at="$(sed -n 's/^OnCalendar=\*-\*-\* \([0-9][0-9]:[0-9][0-9]\):00$/\1/p' "$timer_file")"
    fi
    run_at="${run_at:-09:00}"
    local user
    user="$(id -un)"

    if [[ "$(id -u)" -eq 0 ]]; then
        fail "Run this as your normal user, not root. It asks for sudo only for the systemd step."
    fi
    [[ "$run_at" =~ ^([01][0-9]|2[0-3]):[0-5][0-9]$ ]] || fail "YAFB_RUN_AT must look like 09:00, got '$run_at'."
    command -v git >/dev/null || fail "git is missing: sudo apt install git"
    command -v python3 >/dev/null || fail "python3 is missing: sudo apt install python3"
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
        || fail "Python 3.11 or newer is needed (found $(python3 --version)). Raspberry Pi OS Bookworm has it."

    step "Getting the code into $app_dir"
    if [[ -d "$app_dir/.git" ]]; then
        git -C "$app_dir" pull --ff-only
    else
        git clone "$repo_url" "$app_dir"
    fi

    step "Checking configuration in $config_dir"
    local needs_setup=0
    mkdir -p "$config_dir"
    chmod 700 "$config_dir"
    if [[ ! -f "$config_dir/config.toml" ]]; then
        cp "$app_dir/examples/config.example.toml" "$config_dir/config.toml"
        echo "Created $config_dir/config.toml"
        needs_setup=1
    fi
    if [[ ! -f "$config_dir/secrets.env" ]]; then
        (umask 077 && cp "$app_dir/examples/secrets.example.env" "$config_dir/secrets.env")
        echo "Created $config_dir/secrets.env"
        needs_setup=1
    fi
    chmod 600 "$config_dir/secrets.env"

    step "Installing systemd service and timer (daily at $run_at)"
    render "$app_dir/systemd/yafb.service" | sudo tee /etc/systemd/system/yafb.service >/dev/null
    render "$app_dir/systemd/yafb.timer" | sudo tee "$timer_file" >/dev/null
    # A Pi has no hardware clock: make time-sync.target really wait for NTP before a Run (Kraken nonces, TLS).
    sudo systemctl enable systemd-time-wait-sync.service >/dev/null 2>&1 \
        || echo "Note: could not enable systemd-time-wait-sync.service; Runs right after boot may fail until the clock syncs."
    sudo systemctl daemon-reload

    if [[ "$needs_setup" -eq 1 ]]; then
        cat <<EOF

Almost done. Fill in these two files, then run $app_dir/deploy.sh again to switch on the daily timer:
  $config_dir/config.toml   (watchlist, telegram_chat_id; leave live = false to start with Practice Runs)
  $config_dir/secrets.env   (Kraken key/secret and Telegram token; see README for key permissions)
EOF
        return
    fi

    if [[ ! -f "$enabled_marker" ]]; then
        sudo systemctl enable --now yafb.timer
        touch "$enabled_marker"
    elif ! systemctl is-enabled --quiet yafb.timer; then
        step "Code updated; the daily timer stays paused"
        echo "Resume it with: sudo systemctl enable --now yafb.timer"
        return
    else
        sudo systemctl restart yafb.timer  # pick up a changed run time
    fi
    step "Done"
    systemctl list-timers yafb.timer --no-pager
    echo
    echo "Try a Practice Run now:   $app_dir/bin/yafb --practice"
    echo "Logs of scheduled Runs:   journalctl -u yafb.service"
}

render() {
    sed -e "s|__USER__|$user|g" \
        -e "s|__APP_DIR__|$app_dir|g" \
        -e "s|__CONFIG_DIR__|$config_dir|g" \
        -e "s|__RUN_AT__|$run_at|g" "$1"
}

step() { printf '\n==> %s\n' "$1"; }
fail() { printf 'Error: %s\n' "$1" >&2; exit 1; }

# Everything is inside main() so bash has read the whole script before `git pull` can change it.
main "$@"
