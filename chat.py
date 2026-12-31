#!/usr/bin/env python3
"""Runs on the phone. Text as 5-letter blocks in 10 s slots, starting on a whole minute (NTP).

Block 0 = "!", number of blocks, 3-letter check of the text.
chat.py send START TEXT   transmit; say.sh sets up the radio
chat.py listen SECONDS    print the first message heard
"""
import multiprocessing as mp, queue, socket, struct, subprocess, sys, time

import pieces as C
import ptt

SLOT, MAX = 10, 60


BARKER = (1, -1, 1, 1, -1, 1, 1, 1, -1, -1, -1)
# Sample index where each chip starts at 60 MHz; sign changes only, so a symbol costs 7 look-ups.
EDGE = [-(-60 * n // 11) for n in range(12)]
STEPS = [(EDGE[n], (BARKER[n - 1] if n else 0) - (BARKER[n] if n < 11 else 0)) for n in range(12)]
STEPS = [(e, w) for e, w in STEPS if w]


def tag(t):
    n = 7
    for c in t:
        n = (n * 33 + C.ABC.index(c)) % 32 ** 3
    return "".join(C.ABC[n >> k & 31] for k in (10, 5, 0))


def blocks(t):
    t = t.ljust(-(-len(t) // 5) * 5)
    b = [t[k:k + 5] for k in range(0, len(t), 5)]
    return ["!" + C.ABC[len(b)] + tag(t)] + b


def piece(raw):
    """One snapshot (1024 x int16 I, Q) -> piece number or None."""
    v = struct.unpack("<2048h", raw)
    z = list(map(complex, v[::2], v[1::2]))
    m = sum(z) / 1024
    z = [a - m for a in z]
    power = sum(a.real * a.real + a.imag * a.imag for a in z)
    if power < 1024 * 80 ** 2:
        return None
    P, s = [0j], 0j
    for a in z:
        s += a
        P.append(s)

    def corr(j):
        return sum([w * P[j + e] for e, w in STEPS])

    coarse = max(range(0, 60, 2), key=lambda ph: sum([abs(corr(j)) for j in range(ph, 965, 60)]))
    ph = max(((coarse + d) % 60 for d in (-1, 0, 1)), key=lambda ph: sum([abs(corr(j)) for j in range(ph, 965, 60)]))
    sym = [corr(j) for j in range(ph, 965, 60)]
    if sum([abs(a) for a in sym]) / len(sym) < .55 * (60 * power / 1024) ** .5 * 60 ** .5:
        return None
    end = ph + 60 * len(sym)

    def part(lo, hi, shift):
        return sum(z[n] * BARKER[(n - shift) * 11 // 60] for n in range(lo, hi))

    if ph >= 24:  # the cut symbols at both ends still count
        sym.insert(0, part(0, ph, ph - 60))
    if 1024 - end >= 24:
        sym.append(part(end, 1024, end))
    d = [b * a.conjugate() for a, b in zip(sym, sym[1:])]
    sq = sum((a / (abs(a) or 1)) ** 2 for a in d)
    half = (sq / (abs(sq) or 1)) ** .5
    b = [int((a * half.conjugate()).real < 0) for a in d]
    y = [b[n] ^ b[n - 4] ^ b[n - 7] for n in range(7, len(b))]
    ids = {C.WHICH.get(int("".join(map(str, y[k:k + 9])), 2)) for k in range(len(y) - 8)}
    return ids.pop() if len(ids) == 1 else None


def word(votes):
    best = [max(range(4), key=lambda x: votes.get(4 * p + x, 0)) for p in range(C.POS)]
    if not all(votes.get(4 * p + x, 0) for p, x in enumerate(best)):
        return None
    w, ok = C.text(best)
    return w if ok else None


def worker(q, out):
    while True:
        t, raw = q.get()
        p = piece(raw)
        if p is not None:
            out.put((t, p))


def capture(q, count):
    nl = ptt.Genl()
    while True:
        now, raw = time.time(), ptt.capture(nl)
        if raw:
            count.value += 1
            try:
                q.put_nowait((now, raw))
            except queue.Full:
                pass  # decoder behind: a lost snapshot is cheaper than an old one


def scan():
    while True:
        subprocess.run(["iw", "dev", "wlan0", "scan", "freq", "2412"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def listen(seconds):
    q, out, count = mp.Queue(100), mp.Queue(), mp.Value("i", 0)
    jobs = [mp.Process(target=f, args=a, daemon=True) for f, a in
            [(capture, (q, count)), (scan, ())] + [(worker, (q, out))] * 3]
    for j in jobs:
        j.start()
    limit, heard, start, n, head = time.time() + seconds, [], None, 0, ""

    def votes(t0, k):
        v = {}
        for t, p in heard:
            if t0 + SLOT * k + .3 <= t < t0 + SLOT * (k + 1) - .1:
                v[p] = v.get(p, 0) + 1
        return v

    done = 0
    while time.time() < limit or start:
        time.sleep(.5)
        while not out.empty():
            heard.append(out.get())
        if not jobs[0].is_alive():
            sys.exit("capture stopped")
        now = time.time() - 1.5
        if not start:
            t0 = now // 60 * 60
            if now - t0 >= SLOT and t0 != done:
                done = t0
                v = votes(t0, 0)
                head = word(v) or ""
                print("minute %d: %d snapshots so far, %d pieces heard, header %r" % (t0, count.value, sum(v.values()), head), file=sys.stderr, flush=True)
                if head[:1] == "!" and 1 <= C.ABC.index(head[1]) <= MAX // 5:
                    start, n = t0, C.ABC.index(head[1])
        elif now >= start + SLOT * (n + 1):
            v = [votes(start, k) for k in range(1, n + 1)]
            t = "".join(word(x) or "#####" for x in v)
            print("votes per block %s" % [sum(x.values()) for x in v], file=sys.stderr, flush=True)
            good = "#" not in t and tag(t) == head[2:]
            print(("MESSAGE " if good else "DAMAGED ") + t.rstrip(), flush=True)
            return
    print("NOTHING", flush=True)


def send(start, t):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 8192)
    s.settimeout(.2)
    data = [[C.payload(p) for p in C.pieces(b)] for b in blocks(t)]
    late = time.time() - start
    time.sleep(max(0, -late))
    n = bad = 0
    while time.time() < start + SLOT * len(data):
        k = int((time.time() - start) // SLOT)
        try:
            s.sendto(data[k][n % C.POS], ("10.99.0.255", 9999))
        except OSError:
            bad += 1
        n += 1
        time.sleep(.02)
    print("SENT %d packets, %d failed, %s" % (n, bad, "LATE" if late > 0 else "on time"), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["send"]:
        send(float(a[1]), a[2])
    elif a[:1] == ["listen"]:
        listen(int(a[1]))
    else:
        sys.exit(__doc__)
