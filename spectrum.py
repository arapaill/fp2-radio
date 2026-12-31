#!/usr/bin/env python3
"""Live spectrum on the phone: spectrum.py [MHZ]. Default: the channel Wi-Fi is on.

With MHZ (2412, 2437, ...) the driver scans that channel in a loop, so some captures still show the old one.
"""
import cmath, struct, subprocess, sys

import ptt

BINS, COUNT = 64, 25


def fft(z):
    if len(z) == 1:
        return z
    a, b = fft(z[::2]), fft(z[1::2])
    b = [cmath.exp(-2j * cmath.pi * k / len(z)) * x for k, x in enumerate(b)]
    return [x + y for x, y in zip(a, b)] + [x - y for x, y in zip(a, b)]


def power(raw):
    v = struct.unpack("<2048h", raw)
    z = list(map(complex, v[::2], v[1::2]))
    dc = sum(z) / len(z)
    window = [.5 - .5 * cmath.cos(2 * cmath.pi * n / BINS).real for n in range(BINS)]
    out = [0] * BINS
    for k in range(0, 1024, BINS):
        for n, x in enumerate(fft([(a - dc) * w for a, w in zip(z[k:k + BINS], window)])):
            out[(n + BINS // 2) % BINS] += abs(x) ** 2
    return out


def draw(total):
    db = [10 * cmath.log10(x + 1).real for x in total]
    low = min(db)
    return "\n".join("%+4d %5.1f dB %s" % (n - BINS // 2, x, "#" * round(x - low)) for n, x in enumerate(db))


def main():
    nl = ptt.Genl()
    if len(sys.argv) > 1:
        loop = "while iw dev wlan0 scan freq %d >/dev/null 2>&1 || sleep 0.1; do :; done" % int(sys.argv[1])
        scan = subprocess.Popen(["sh", "-c", loop])
    try:
        while True:
            got = [power(raw) for raw in (ptt.capture(nl) for _ in range(COUNT)) if raw]
            if got:
                print("\033[H\033[J" + draw([sum(x) for x in zip(*got)]), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        if len(sys.argv) > 1:
            scan.kill()


if __name__ == "__main__":
    main()
