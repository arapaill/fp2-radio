#!/bin/sh
# say.sh START TEXT: leave Wi-Fi for an open ad-hoc network on channel 1, send, come back.
cd "$(dirname "$0")" || exit 1
exec >say.log 2>&1
./net.sh down
# A fresh driver: after a WPA network the payload was unreadable on the air.
ip link set wlan0 down; modprobe -r wcn36xx; sleep 1; modprobe wcn36xx
for i in $(seq 20); do [ -e /sys/class/net/wlan0 ] && break; sleep 0.5; done
ip link set wlan0 down; iw dev wlan0 set type ibss; ip link set wlan0 up
iw dev wlan0 ibss join fp2-radio 2412 HT20 fixed-freq basic-rates 1 mcast-rate 1
ip addr add 10.99.0.1/24 broadcast 10.99.0.255 dev wlan0; sleep 2
python3 chat.py send "$1" "$2"
iw dev wlan0 ibss leave; ip addr flush dev wlan0
ip link set wlan0 down; iw dev wlan0 set type managed; ip link set wlan0 up
./net.sh up
echo DONE
