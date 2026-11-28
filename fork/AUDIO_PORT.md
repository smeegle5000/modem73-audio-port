# Audio port (modem73-audio-port)

A TCP port for programs that want modem73's raw audio, to send their own
audio clips, and to see what modem73 is transmitting. Default
`127.0.0.1:8074`; change it with `--audio-port PORT` (`0` turns it off)
and `--audio-bind ADDR`. If the port can't be opened, modem73 logs why and
runs on without it.

Any number of clients can connect. There is no handshake or registration:
events go to every connection, and a reply goes back to the connection that
sent the request.

Status column: **yes** = built, *planned* = described here but not built yet.

## Framing

Every message, both ways:

```
[length u32, big-endian][type u8][payload]
```

`length` counts the type byte plus the payload. Everything inside a payload
is **little-endian**. Audio is always **mono float32, -1.0 to 1.0, at
modem73's sample rate** (48000; `hello` reports it). A client skips message
types it doesn't know.

| Type | Name | Direction | Payload | Status |
|---|---|---|---|---|
| `0x01` | RX_AUDIO | modem73 -> client | `flags u8`, 3 zero bytes, `sample_index u64`, float32 samples | yes |
| `0x02` | TX_AUDIO | client -> modem73 | `header_len u32`, JSON header, float32 samples | *planned* |
| `0x03` | DATA_TX | client -> modem73 | `header_len u32`, JSON header, packet bytes | *planned* |
| `0x04` | DATA_RX | modem73 -> client | `header_len u32`, JSON info, packet bytes | *planned* |
| `0x05` | MSG | both | one UTF-8 JSON object: a command, reply or event | yes |

## RX audio

Sent as modem73 captures it, in chunks of about 1024 samples (~21 ms).
The samples sit at payload offset 12.

`sample_index` is the number of the chunk's first sample, counted from 0
when modem73 started. It runs on unbroken from chunk to chunk unless the gap
flag is set. TX events (*planned*) give positions on the same count, so a
client can tell which samples were its own transmission. Use it, not the
client's own clock, to line things up.

| Flag | Meaning |
|---|---|
| `0x01` | modem73 is transmitting (its decoders are blanked) |
| `0x02` | channel occupancy is high (over 50%) |
| `0x04` | gap: samples were skipped before this chunk |

A client that doesn't keep up is never waited for. Once it has about 1 s of
audio waiting, modem73 drops that backlog and carries on from the current
audio, setting the gap flag on the next chunk. A new connection starts with
live audio, not a backlog.

## Commands

A command is a MSG with a `"cmd"` key. It may carry `"id"` (any JSON value),
which the reply echoes. Every reply has `"reply"` (the command's name) and
`"ok"`. A failure has `"ok": false` and an `"error"` string.

| Command | Does | Reply | Status |
|---|---|---|---|
| `{"cmd": "hello"}` | optional; nothing depends on it | `fork_version`, `sample_rate`, `sample_index` (now), `features` (list) | yes |
| `{"cmd": "subscribe", "rx_audio": false}` | this connection stops (`true`: restarts) getting RX audio. Replies, events and data always come | `ok` | yes |

Errors: invalid JSON gets `{"reply": "error", "ok": false, "error": "bad json"}`,
and an unknown command gets the same with `"unknown command"`.

Messages (replies, events, data) are never dropped. A client that lets
8 MB of them pile up unread is disconnected.

## Example (Python, stdlib)

```python
import array, json, socket, struct

s = socket.create_connection(("127.0.0.1", 8074))

def send(mtype, payload):
    body = bytes([mtype]) + payload
    s.sendall(struct.pack(">I", len(body)) + body)

def recv_exact(n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("closed")
        buf += chunk
    return buf

def read():
    (length,) = struct.unpack(">I", recv_exact(4))
    body = recv_exact(length)
    return body[0], body[1:]

send(0x05, json.dumps({"cmd": "hello"}).encode())
while True:
    mtype, p = read()
    if mtype == 0x01:
        flags = p[0]
        (index,) = struct.unpack_from("<Q", p, 4)
        samples = array.array("f", p[12:])   # or numpy.frombuffer(p, "<f4", offset=12)
    elif mtype == 0x05:
        print(json.loads(p))
```

Tests: `fork/test/run_tests.sh` starts a throwaway modem73 (spare ports,
`--ptt none`, `fork/test/fake_audio.py` as its sound card) and runs
`fork/test/port_client.py` against it.
