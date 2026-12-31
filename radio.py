#!/usr/bin/env python3
"""Text between two Fairphone 2 over their own Wi-Fi radio. SSH only drives your own phone.

FP2=<root@address> radio.py say "text"        up to 60 characters: a to z, space, ? ! . ' -
FP2=<root@address> radio.py listen [seconds]  wait for one message (default 300)
"""
import os, shlex, subprocess, sys, time

D, R = os.path.dirname(os.path.abspath(__file__)), "/root/fp2-radio/"
FILES = ["chat.py", "pieces.py", "ptt.py", "say.sh", "net.sh"]
ABC = "abcdefghijklmnopqrstuvwxyz ?!.'-"
PHONE = os.environ.get("FP2", "")


def sh(cmd, timeout=20):
    try:
        r = subprocess.run(["ssh", "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", PHONE, cmd],
                           timeout=timeout, capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None
    except subprocess.TimeoutExpired:
        return None


def note(line):
    """FP2_LOG: a time-stamped record of what went over the radio."""
    print(line, flush=True)
    if os.environ.get("FP2_LOG"):
        with open(os.environ["FP2_LOG"], "a") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), line))


def setup():
    have = sh("mkdir -p %s; cd %s; md5sum %s 2>/dev/null; true" % (R, R, " ".join(FILES)))
    if have is None:
        sys.exit("phone not reachable")
    want = subprocess.run(["md5sum"] + FILES, cwd=D, capture_output=True, text=True).stdout
    if have != want:
        subprocess.run(["scp", "-O", "-q", "-o", "BatchMode=yes"] + [os.path.join(D, f) for f in FILES] + [PHONE + ":" + R], check=True, timeout=60)


def say(t):
    t = " ".join("".join(c if c in ABC else " " for c in t.lower()).split())
    if not 0 < len(t) <= 60:
        sys.exit("1 to 60 characters, yours has %d" % len(t))
    setup()
    start = (int(time.time()) + 60 + 59) // 60 * 60
    end = start + 10 * (1 + -(-len(t) // 5))
    sh("rm -f %ssay.log; setsid sh %ssay.sh %d %s </dev/null >/dev/null 2>&1 &" % (R, R, start, shlex.quote(t)))
    note("sending %r at %s, done at %s" % (t, *(time.strftime("%H:%M:%S", time.localtime(x)) for x in (start, end))))
    time.sleep(max(0, end + 12 - time.time()))
    while time.time() < end + 420:
        log = sh("grep -q DONE %ssay.log && cat %ssay.log" % (R, R))
        if log:
            note(next((x for x in log.splitlines() if x.startswith("SENT")), "NOT SENT, see %ssay.log" % R))
            return
        time.sleep(4)
    sys.exit("phone did not come back")


def listen(seconds):
    setup()
    sh("rm -f %srx.txt; cd %s; setsid sh -c 'python3 chat.py listen %d >rx.tmp 2>rx.log; mv rx.tmp rx.txt' </dev/null >/dev/null 2>&1 &" % (R, R, seconds))
    end = time.time() + seconds + 180
    while time.time() < end:
        t = sh("cat %srx.txt 2>/dev/null" % R)
        if t:
            note(t.strip())
            return
        time.sleep(3)
    sys.exit("listener did not finish")


if __name__ == "__main__":
    if not PHONE or len(sys.argv) < 2 or sys.argv[1] not in ("say", "listen"):
        sys.exit(__doc__)
    if sys.argv[1] == "say":
        say(sys.argv[2])
    else:
        listen(int(sys.argv[2]) if len(sys.argv) > 2 else 300)
