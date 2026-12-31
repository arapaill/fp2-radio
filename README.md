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

```mermaid
%%{init: {"flowchart": {"rankSpacing": 28, "nodeSpacing": 30, "wrappingWidth": 340}}}%%
flowchart LR
    subgraph TX["TX: phone A"]
        direction TB
        t1["text, up to 60 characters"] --> t2["blocks of 5 letters<br/>+ header: length, check"]
        t2 --> t3["14 pieces per block<br/>1 piece = one 9-bit pattern"]
        t3 --> t4["1 packet = 1 piece repeated<br/>blocks take shuffled 2 s turns"]
        t4 -->|UDP broadcast| t5["mac80211 + wcn36xx<br/>open ad-hoc network"]
        t5 --> t6["802.11b modem, 1 Mbit/s<br/>scrambler, DBPSK, Barker"]
        t6 --> t7["radio + antenna"]
    end
    subgraph RX["RX: phone B"]
        direction TB
        r1["antenna + radio<br/>tuned by a scan loop"] --> r2["ADC, 60 MHz I/Q<br/>1024 samples = 17 µs"]
        r2 -->|GRAB_RAM| r3["wcn36xx test mode<br/>nl80211"]
        r3 -->|30 per second| r4["software modem<br/>Barker, DBPSK, descrambler"]
        r4 --> r5["any 9 bits = 1 piece"]
        r5 --> r6["votes per block"]
        r6 --> r7["checks, then text"]
    end
    TX ==>|"2412 MHz"| RX
    classDef py fill:#dbeafe,stroke:#2563eb,color:#111
    classDef kern fill:#fef3c7,stroke:#d97706,color:#111
    classDef chip fill:#dcfce7,stroke:#16a34a,color:#111
    class t1,t2,t3,t4,r4,r5,r6,r7 py
    class t5,r3 kern
    class t6,t7,r1,r2 chip
    style TX fill:none,stroke:#888
    style RX fill:none,stroke:#888
```

Blue: Python. Yellow: kernel. Green: Wi-Fi chip, stock firmware. A phone sends or listens, not both at once.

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
