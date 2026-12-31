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
  9 bits are enough. 56 patterns = 14 positions x 4 values = 5 letters and a check. The signal drops out for 2 to 4 s
  now and then, so each block gets five turns of 2 s.

About 2.5 bit/s, up to 60 characters per message.

## 1. Kernel

No patch needed. The mainline driver has the code, distributions leave it off. One option turns it on:

    CONFIG_NL80211_TESTMODE=y

On postmarketOS, after `pmbootstrap init` for `fairphone-fp2`:

    cd "$(pmbootstrap config aports)/device/testing/linux-postmarketos-qcom-msm8974"
    sed -i 's/# CONFIG_NL80211_TESTMODE is not set/CONFIG_NL80211_TESTMODE=y/' config-*.armv7
    pmbootstrap checksum linux-postmarketos-qcom-msm8974
    pmbootstrap build --force linux-postmarketos-qcom-msm8974
    pmbootstrap install

Then flash as usual. The phone needs `python3` and `iw`.

## 2. SDR

As root on the phone:

    ./ptt.py version              # prints numbers: the kernel is right
    ./spectrum.py                 # live spectrum of the current Wi-Fi channel
    ./spectrum.py 2437            # another channel
    ./ptt.py many out.iq 1000     # raw samples

`out.iq` is a row of 1024-sample captures, 16-bit I and Q, little endian. In numpy:

    x = numpy.fromfile("out.iq", "<i2").reshape(-1, 1024, 2)

| Channel | Sample rate | One capture |
|---|---|---|
| 20 MHz wide (2.4 GHz) | 60 MHz | 17 µs |
| 80 MHz wide (5 GHz) | 240 MHz | 4.3 µs |

Captures are snapshots, not a continuous stream. Only Wi-Fi channels can be tuned.

## 3. Talk

Needs two phones with root SSH and NTP time. Adapt `net.sh` to your system.

    FP2=root@phone1 ./radio.py listen
    FP2=root@phone2 ./radio.py say "hello. can you hear me?"

`test.py` checks the decoder without a phone.

## Status

- Works on two Fairphone 2 with linux-next 20261221, Buildroot and unrelated local fixes.
- postmarketOS: its 6.16.12 kernel has the same driver code and builds with the option. Not yet run on a phone.
- Last test: 4 of 4 messages of 11 blocks intact, two each way. `net.sh` was our own version, the one here is untested.
- The sender drops off its Wi-Fi network while it talks.
- `ptt.py` refuses every other factory command: some transmit or erase calibration.

## Files

| File | Runs on | Role |
|---|---|---|
| `ptt.py` | phone | raw I/Q capture |
| `spectrum.py` | phone | live spectrum |
| `pieces.py` | phone | text to patterns and back |
| `chat.py` | phone | decoder, send, listen |
| `say.sh`, `net.sh` | phone | switch between Wi-Fi and radio |
| `radio.py` | PC | `say` and `listen` over SSH |

## Related work

Wi-Fi chips as raw radios are not new. We found no earlier example on Qualcomm phone chips.

| Project | Chip | Raw receive | How |
|---|---|---|---|
| this one | Qualcomm WCN3680 | snapshots | stock firmware, mainline driver |
| [Pair-Fi](https://github.com/seemoo-lab/pair-fi) | Broadcom, Pixel 7 | yes, phone to phone | patched firmware |
| [Nexmon SDR](https://github.com/seemoo-lab/mobisys2018_nexmon_software_defined_radio) | Broadcom, Nexus 5 | no, transmit | patched firmware |
| [ESP-SDR](https://espargos.net/espsdr/) | ESP32 | yes | own firmware |
| [esp8266-iq](https://github.com/jeffersonpimenta/esp8266-iq) | ESP8266 | bursts | own firmware |
| [waybeam-sdr](https://github.com/snokvist/waybeam-sdr) | Realtek, MediaTek | continuous | USB and PCIe cards |
| [BirriaSDR](https://github.com/luigifcruz/BirriaSDR) | MediaTek | yes | USB dongle |

## License

MIT
