#!/bin/sh
# net.sh down|up: stop and start whatever manages wlan0. Adapt to your system.
case "$1" in
	down) a=stop ;;
	up) a=start ;;
	*) exit 1 ;;
esac
if command -v systemctl >/dev/null; then systemctl $a NetworkManager; else rc-service networkmanager $a; fi
