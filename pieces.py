"""5 letters as 14 numbered pieces, readable from any 9 consecutive bits.

A piece is one 9-bit pattern repeated over a whole packet. 56 patterns differ under rotation:
14 positions x 4 values = 28 bits = 5 letters + 3 check bits.
"""
P, POS = 9, 14
ABC = "abcdefghijklmnopqrstuvwxyz ?!.'-"


def rot(v):
    return [((v << k) | (v >> (P - k))) & (1 << P) - 1 for k in range(P)]


BOOK = [v for v in range(1 << P) if v == min(rot(v)) and len(set(rot(v))) == P]
WHICH = {r: n for n, v in enumerate(BOOK) for r in rot(v)}


def check(v):
    return (v * 0x9E3779B1 >> 13) & 7


def pieces(text):
    v = 0
    for c in text:
        v = v << 5 | ABC.index(c)
    v = v << 3 | check(v)
    return [4 * n + (v >> 2 * n & 3) for n in range(POS)]


def text(values):
    v = sum(x << 2 * n for n, x in enumerate(values))
    return "".join(ABC[v >> 3 + 5 * k & 31] for k in (4, 3, 2, 1, 0)), v & 7 == check(v >> 3)


def payload(piece, size=1400):
    bits = [BOOK[piece] >> (P - 1 - k) & 1 for k in range(P)]
    s = [bits[n % P] for n in range(size * 8)]
    return bytes(sum(s[8 * b + k] << k for k in range(8)) for b in range(size))  # 802.11 sends the low bit first
