#!/bin/bash
# Run from the Pi checkout in an interactive SSH terminal.
set -eu
cd "$(dirname "$0")/.."
state=$(systemctl show -p ActiveState --value thunderbird2.service)
case "$state" in
  active|activating|reloading)
    sudo systemctl stop thunderbird2.service
    trap 'sudo systemctl start --no-block thunderbird2.service' EXIT
    ;;
esac
python3 -B src/main.py
