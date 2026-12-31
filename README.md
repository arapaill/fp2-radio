# fp2-radio

Two Fairphone 2 talk over raw radio, received with their own Wi-Fi chip. No router, no extra hardware.

First words, 2026-12-31:

    bench  loud and clear. who are you?
    716    i am box 'seven one six'. hello bench!

## How it works

- **Receive:** a factory test command (`GRAB_RAM`) returns raw I/Q from the Wi-Fi chip. The mainline `wcn36xx` driver
  passes it through. 1024 samples at 60 MHz: 17 µs, about 30 times per second. Decoding is done in Python, on the phone.
- **Send:** ordinary 1 Mbit/s broadcast packets with chosen contents, on an open ad-hoc network, channel 1.
- **Protocol:** a snapshot shows 9 bits at a random place in a packet. Each packet repeats one 9-bit pattern, so any
  9 bits are enough. 56 patterns = 14 positions x 4 values = 5 letters and a check. Blocks last 10 s.

About 2.5 bit/s, up to 60 characters per message.

## Use

Needs two phones with root SSH, Python 3, `iw`, NTP time, and a kernel with `CONFIG_NL80211_TESTMODE=y`.
Adapt `net.sh` to your system.

    FP2=root@phone1 ./radio.py listen
    FP2=root@phone2 ./radio.py say "hello. can you hear me?"

`test.py` checks the decoder without a phone.

## Status

- Tested on two Fairphone 2, linux-next 20261221 plus local patches, Buildroot. Not yet on postmarketOS.
- `say.sh` and `net.sh` are simplified from the tested scripts and not yet run on a phone.
- The sender drops off its Wi-Fi network while it talks.
- Receiving is passive. `ptt.py` refuses every other factory command: some transmit or erase calibration.

## Files

| File | Runs on | Role |
|---|---|---|
| `ptt.py` | phone | raw I/Q capture |
| `pieces.py` | phone | text to patterns and back |
| `chat.py` | phone | decoder, send, listen |
| `say.sh`, `net.sh` | phone | switch between Wi-Fi and radio |
| `radio.py` | PC | `say` and `listen` over SSH |

## License

MIT
