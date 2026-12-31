#!/usr/bin/env python3
"""Decode a simulated 1 Mbit/s signal, then noise."""
import cmath, random, struct

import chat, pieces


def snapshot(piece, amp=200, noise=30):
    data, k0 = pieces.payload(piece), random.randrange(11000)
    bit = lambda n: data[n // 8] >> n % 8 & 1
    reg, sign, sym = [1] + [random.randrange(2) for _ in range(6)], 1, []
    for n in range(19):  # 802.11b: scrambler, DBPSK, Barker chips
        b = bit(k0 + n) ^ reg[3] ^ reg[6]
        reg = [b] + reg[:-1]
        sign = -sign if b else sign
        sym.append(sign)
    off, ph, out = random.randrange(60), random.uniform(0, 6.28), []
    for n in range(1024):
        s, c = divmod(n + off, 60)
        z = amp * sym[s] * chat.BARKER[c * 11 // 60] * cmath.exp(1j * (ph + .15 * n / 60))
        out += [round(z.real + random.gauss(0, noise)), round(z.imag + random.gauss(0, noise))]
    return struct.pack("<2048h", *out)


random.seed(1)
text, heard = "hello bench. can you hear me? i am the other phone", []
data = [pieces.pieces(b) for b in chat.blocks(text)]
for n in range(10 * 10 * len(data)):  # 10 usable snapshots per second, 4 s of silence every 22 s
    t = n / 10
    if (t + 9) % 22 > 4:
        block = data[chat.on_air(120, 120 + t, len(data))]
        n = random.choice(block) if random.random() > .02 else random.randrange(56)  # some are misheard
        heard.append((120 + t, chat.piece(snapshot(n))))
fits = [(t0, n) for t0 in (0, 60, 120, 180) for n in range(1, 13) if chat.decode(heard, t0, n)]
assert fits == [(120, len(data) - 1)]
assert chat.decode(heard, *fits[0]) == (text, True)
assert not any(chat.piece(snapshot(0, amp=0, noise=90)) for _ in range(200))
print("ok")
