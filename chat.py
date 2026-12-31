#!/usr/bin/env python3
"""Runs on the phone. Text as 5-letter blocks, starting on a whole minute (NTP).

Block 0 = "!", number of blocks, 3-letter check of the text. Blocks take turns of 2 s, five rounds:
the signal drops out for 2 to 4 s about every 22 s, and a gap must not cost a whole block.
chat.py send START TEXT   transmit; say.sh sets up the radio
chat.py listen SECONDS    print the first message heard
"""
import functools, heapq, multiprocessing as mp, queue, random, socket, struct, subprocess, sys, time

import pieces as C
import ptt

TURN, ROUNDS, MAX = 2, 5, 60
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


@functools.lru_cache(500)
def order(minute, turn_round, count):
    """Shuffled, or regular gaps keep hitting the same block. By minute, or a wrong start can fit."""
    return random.Random(minute * 10 + turn_round).sample(range(count), count)


def on_air(t0, t, count):
    """Which of count blocks is sent at time t."""
    turn = int((t - t0) // TURN)
    return order(int(t0 // 60), turn // count, count)[turn % count]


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


def words(votes):
    """[(cost, text)], best first: every text that fits. Cost: votes it ignores, as 2 % of the pieces are misheard."""
    options = [(0, ())]
    for p in range(C.POS):
        seen = [votes.get(4 * p + x, 0) for x in range(4)]
        options = [(cost + max(seen) - s, v + (x,)) for cost, v in options for x, s in enumerate(seen)
                   if cost + max(seen) - s <= 2]
        if len(options) > 1000:  # too little heard
            return []
    fits = ((cost, *C.text(v)) for cost, v in options)
    return sorted((cost, w) for cost, w, ok in fits if ok)


def decode(heard, t0, n):
    """(text, intact) if a message of n blocks started at t0, else None. heard = [(time, piece)]."""
    votes = [{} for _ in range(n + 1)]
    for t, p in heard:
        if 0 <= t - t0 < TURN * ROUNDS * (n + 1) and (t - t0) % TURN > .15:  # the queue still holds the previous block
            v = votes[on_air(t0, t, n + 1)]
            v[p] = v.get(p, 0) + 1
    head = words(votes[0])
    tags = {w[2:] for _, w in head if w[:2] == "!" + C.ABC[n]}
    if not tags:
        return None
    body = [words(v) for v in votes[1:]]
    best = [(0, "")]
    for options in body:
        best = heapq.nsmallest(60, ((a + b, x + y) for a, x in best for b, y in options[:50]))
    for _, x in best:  # a wrong text passes the tag once in 32768
        if tag(x) in tags:
            return x.rstrip(), True
    sure = [w[0][1] if w and (len(w) == 1 or w[0][0] < w[1][0]) else "" for w in [head] + body]
    if sure[0][:2] != "!" + C.ABC[n] or sum(map(bool, sure)) * 2 < len(sure):
        return None  # a wrong start gives a header by luck, not the rest
    return "".join(x or "#####" for x in sure[1:]).rstrip(), False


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
    limit, heard, tried = time.time() + seconds, [], set()
    while time.time() < limit:
        time.sleep(.5)
        while not out.empty():
            heard.append(out.get())
        if not jobs[0].is_alive():
            sys.exit("capture stopped")
        now = time.time() - 1.5  # decoders may lag
        heard = [x for x in heard if x[0] > now - 240]
        for t0 in range(int(now) // 60 * 60 - 120, int(now) + 1, 60):
            for n in range(1, MAX // 5 + 1):
                if (t0, n) in tried or now < t0 + TURN * ROUNDS * (n + 1):
                    continue
                tried.add((t0, n))
                got = decode(heard, t0, n)
                if got:
                    print("%d snapshots, %d pieces" % (count.value, len(heard)), file=sys.stderr)
                    print(("MESSAGE " if got[1] else "DAMAGED ") + got[0], flush=True)
                    return
    print("%d snapshots, %d pieces" % (count.value, len(heard)), file=sys.stderr)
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
    while time.time() < start + TURN * ROUNDS * len(data):
        k = on_air(start, min(time.time(), start + TURN * ROUNDS * len(data) - .001), len(data))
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
