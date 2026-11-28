#!/usr/bin/env python3
"""Test client for the modem73-audio-port audio port (stdlib only).

    port_client.py [--host H] [--port P] [test ...]

With no test names, runs them all. Run against a modem73 that is NOT on a
real radio: use run_tests.sh, which starts one on spare ports with
`--ptt none` and fake_audio.py as its sound card.
"""
import argparse
import array
import json
import socket
import struct
import sys
import time

T_RX_AUDIO, T_TX_AUDIO, T_DATA_TX, T_DATA_RX, T_MSG = 1, 2, 3, 4, 5
F_BLANK, F_BUSY, F_GAP = 1, 2, 4


class Client:
    def __init__(self, host, port, rcvbuf=None):
        self.s = socket.socket()
        if rcvbuf:
            self.s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)
        self.s.settimeout(10)
        self.s.connect((host, port))
        self.buf = b""
        self.msgs = []  # MSG objects read while waiting for something else

    def send(self, mtype, payload=b""):
        body = bytes([mtype]) + payload
        self.s.sendall(struct.pack(">I", len(body)) + body)

    def cmd(self, obj):
        self.send(T_MSG, json.dumps(obj).encode())

    def send_with_header(self, mtype, header, data):
        h = json.dumps(header).encode()
        self.send(mtype, struct.pack("<I", len(h)) + h + data)

    def _recv_exact(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(1 << 20)
            if not chunk:
                raise ConnectionError("closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def read(self):
        (length,) = struct.unpack(">I", self._recv_exact(4))
        body = self._recv_exact(length)
        return body[0], body[1:]

    def read_msg(self, pred, timeout=10):
        """Next MSG object matching pred (earlier MSGs are kept in self.msgs)."""
        for i, m in enumerate(self.msgs):
            if pred(m):
                return self.msgs.pop(i)
        end = time.time() + timeout
        while time.time() < end:
            t, p = self.read()
            if t == T_MSG:
                m = json.loads(p)
                if pred(m):
                    return m
                self.msgs.append(m)
        raise TimeoutError("no matching message")

    def reply(self, name, timeout=10):
        return self.read_msg(lambda m: m.get("reply") in (name, "error"), timeout)


def rx_audio(payload):
    flags = payload[0]
    (index,) = struct.unpack_from("<Q", payload, 4)
    samples = array.array("f")
    samples.frombytes(payload[12:])
    return flags, index, samples


def check(cond, what):
    if not cond:
        raise AssertionError(what)


# ---- tests ---------------------------------------------------------------

def test_hello(a):
    c = Client(*a)
    c.cmd({"cmd": "hello", "id": 7})
    r = c.reply("hello")
    check(r.get("ok") is True and r.get("id") == 7, f"hello reply {r}")
    check(r["sample_rate"] == 48000, "sample_rate")
    check("rx_audio" in r["features"], "features")
    return f"fork_version {r['fork_version']}, features {r['features']}"


def test_errors(a):
    c = Client(*a)
    c.send(T_MSG, b"{not json")
    r = c.reply("error")
    check(r["error"] == "bad json", f"bad json -> {r}")
    c.cmd({"cmd": "nope", "id": "x"})
    r = c.reply("error")
    check(r["error"] == "unknown command" and r["id"] == "x", f"unknown -> {r}")
    c.send(0x7F, b"whatever")  # unknown type: skipped, connection stays up
    c.cmd({"cmd": "hello"})
    c.reply("hello")
    return "bad json, unknown command, unknown type all handled"


def test_rx_continuity(a, seconds=2.0):
    c = Client(*a)
    last = None
    total = 0
    end = time.time() + seconds
    while time.time() < end:
        t, p = c.read()
        if t != T_RX_AUDIO:
            continue
        flags, index, s = rx_audio(p)
        check((len(p) - 12) % 4 == 0, "payload not whole float32s")
        if last is not None and not flags & F_GAP:
            check(index == last, f"sample_index jumped {last} -> {index} with no gap flag")
        last = index + len(s)
        total += len(s)
        check(all(-1.0 <= x <= 1.0 for x in s[:64]), "samples out of range")
    rate = total / seconds
    check(40000 < rate < 56000, f"rate {rate:.0f}/s")
    return f"{total} samples in {seconds}s (~{rate:.0f}/s), index continuous"


def test_subscribe(a):
    c = Client(*a)
    c.cmd({"cmd": "subscribe", "rx_audio": False})
    c.reply("subscribe")  # audio before the reply is fine; none may follow it
    c.s.settimeout(1.0)
    try:
        t, _ = c.read()
        check(t != T_RX_AUDIO, "RX audio after subscribe off")
    except socket.timeout:
        pass
    c.s.settimeout(10)
    c.cmd({"cmd": "subscribe", "rx_audio": True})
    while True:
        t, p = c.read()
        if t == T_RX_AUDIO:
            check(rx_audio(p)[0] & F_GAP, "first chunk after resubscribe should be flagged as a gap")
            break
    return "off stops audio, on restarts it with the gap flag"


def test_slow_client_gap(a):
    c = Client(*a, rcvbuf=4096)
    time.sleep(5)  # stop reading; the port must skip ahead, not block
    saw_gap = False
    end = time.time() + 3
    while time.time() < end and not saw_gap:
        t, p = c.read()
        if t == T_RX_AUDIO:
            saw_gap = bool(rx_audio(p)[0] & F_GAP)
    check(saw_gap, "no gap flag after falling behind")
    c2 = Client(*a)  # the port is still serving others
    c2.cmd({"cmd": "hello"})
    c2.reply("hello")
    return "slow client skipped ahead with gap flag; others unaffected"


TESTS = {name[5:]: f for name, f in globals().items() if name.startswith("test_")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9774)
    ap.add_argument("tests", nargs="*")
    a = ap.parse_args()
    names = a.tests or list(TESTS)
    failed = 0
    for n in names:
        try:
            print(f"PASS {n}: {TESTS[n]((a.host, a.port))}")
        except Exception as e:  # noqa: BLE001 - report every test
            failed += 1
            print(f"FAIL {n}: {type(e).__name__}: {e}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
