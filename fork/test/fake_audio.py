#!/usr/bin/env python3
"""Fake sound card for modem73's `-d tcp:HOST:PORT`.

Listens on PORT; modem73 connects out to it. Sends modem73 low noise as
capture audio in real time (s16le mono 48 kHz) and records everything
modem73 plays back (its TX) to a raw s16le file, so a test can check what
went on air and when.

    fake_audio.py PORT [--record FILE]
"""
import argparse
import os
import random
import select
import socket
import struct
import sys
import time

RATE = 48000
CHUNK = 480  # 10 ms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port", type=int)
    ap.add_argument("--record", help="write modem73's playback (s16le) here")
    a = ap.parse_args()

    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", a.port))
    srv.listen(1)
    out = open(a.record, "wb") if a.record else None
    noise = struct.pack("<%dh" % CHUNK, *(random.randint(-30, 30) for _ in range(CHUNK)))
    while True:
        c, _ = srv.accept()
        t0 = time.monotonic()
        sent = 0
        try:
            while True:
                due = int((time.monotonic() - t0) * RATE / CHUNK)
                while sent < due:
                    c.sendall(noise)
                    sent += 1
                r, _, _ = select.select([c], [], [], 0.005)
                if r:
                    data = c.recv(65536)
                    if not data:
                        break
                    if out:
                        out.write(data)
                        out.flush()
        except (ConnectionError, OSError):
            pass
        c.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
