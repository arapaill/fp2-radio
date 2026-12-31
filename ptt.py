#!/usr/bin/env python3
"""Raw I/Q from the Fairphone 2 Wi-Fi chip (wcn36xx), over nl80211 test mode. Root, CONFIG_NL80211_TESTMODE=y.

ptt.py version           driver reply, no firmware involved
ptt.py many FILE COUNT   COUNT captures of 1024 samples (int16 I, Q) in FILE, times in FILE.t
"""
import glob, os, socket, struct, sys, time

# Receive and read only: the same interface can erase calibration (0x3019) and transmit.
GET_BUILD, GRAB_RAM = 0x32A2, 0x30F0
ALLOWED = {GET_BUILD, GRAB_RAM}
CTRL_GETFAMILY, NL80211_CMD_TESTMODE = 3, 45
ATTR_WIPHY, ATTR_TESTDATA = 1, 69
CMD_PTT, PER_REQ, DEPTH = 3, 256, 1024


def nla(t, data):
    return struct.pack("=HH", 4 + len(data), t) + data + b"\0" * (-len(data) % 4)


def attrs(buf):
    out, i = {}, 0
    while i + 4 <= len(buf):
        n, t = struct.unpack_from("=HH", buf, i)
        if n < 4:
            break
        out[t & 0x3FFF] = buf[i + 4:i + n]
        i += (n + 3) & ~3
    return out


class Genl:
    def __init__(self):
        self.s = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 16)
        self.s.bind((0, 0))
        self.s.settimeout(15)
        self.seq = 0
        self.nl80211 = struct.unpack("=H", self.call(16, CTRL_GETFAMILY, nla(2, b"nl80211\0"))[1])[0]

    def call(self, family, cmd, payload):
        self.seq += 1
        body = struct.pack("=BBH", cmd, 1, 0) + payload
        self.s.send(struct.pack("=IHHII", 16 + len(body), family, 5, self.seq, 0) + body)
        reply = {}
        while True:
            buf, i = self.s.recv(65536), 0
            while i + 16 <= len(buf):
                n, t, _, seq, _ = struct.unpack_from("=IHHII", buf, i)
                if seq == self.seq and t == 2:
                    err = -struct.unpack_from("=i", buf, i + 16)[0]
                    if err:
                        raise OSError(err, os.strerror(err))
                    return reply
                if seq == self.seq:
                    reply = attrs(buf[i + 20:i + n])
                i += (n + 3) & ~3


def ptt(nl, msg_id, body):
    if msg_id not in ALLOWED:
        raise ValueError("message 0x%04x not allowed" % msg_id)
    msg = struct.pack("<HHI", msg_id, 8 + len(body), 0) + body
    phy = open(glob.glob("/sys/class/ieee80211/phy*/index")[0]).read()
    test = nla(1, struct.pack("=H", CMD_PTT)) + nla(2, msg)
    r = nl.call(nl.nl80211, NL80211_CMD_TESTMODE,
                nla(ATTR_WIPHY, struct.pack("=I", int(phy))) + nla(ATTR_TESTDATA, test))
    data = attrs(r[ATTR_TESTDATA])[2]
    rid, rlen, status = struct.unpack_from("<HHI", data)
    return status, data[8:]


def capture(nl):
    """One capture: 4096 bytes, or None if the firmware refused."""
    out = b""
    for start in range(0, DEPTH, PER_REQ):  # start 0 triggers a new capture
        status, data = ptt(nl, GRAB_RAM, struct.pack("<III", start, PER_REQ, 0) + bytes(4 * PER_REQ))
        if status or len(data) < 12 + 4 * PER_REQ:
            return None
        out += data[12:12 + 4 * PER_REQ]
    return out


def main():
    a = sys.argv[1:]
    if a == ["version"]:
        print(struct.unpack_from("<7H", ptt(Genl(), GET_BUILD, bytes(14))[1]))
    elif len(a) == 3 and a[0] == "many":
        nl = Genl()
        with open(a[1], "wb") as f, open(a[1] + ".t", "w") as ft:
            for _ in range(int(a[2])):
                now, raw = time.time(), capture(nl)
                if raw:
                    f.write(raw)
                    ft.write("%.4f\n" % now)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
