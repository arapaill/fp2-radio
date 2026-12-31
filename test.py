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
text, got = "hello bench. can you hear me?", ""
for block in chat.blocks(text):
    votes = {}
    for n in range(140):
        p = chat.piece(snapshot(pieces.pieces(block)[n % 14]))
        votes[p] = votes.get(p, 0) + 1
    votes.pop(None, None)
    got += chat.word(votes) or "#####"
assert got[5:].rstrip() == text and got[2:5] == chat.tag(got[5:]), got
assert not any(chat.piece(snapshot(0, amp=0, noise=90)) for _ in range(200))
print("ok")
