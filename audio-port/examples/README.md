# Audio port examples

Small, standard-library-only Python clients for modem73's audio port
(`../AUDIO_PORT.md`). Run them against a modem73 with the audio port on
(default `127.0.0.1:8074`). **`send_test_tone.py` and `bell103.py send` /
`loopback` key the radio**, after normal CSMA, like any queued packet.

| Script | Does |
|---|---|
| `send_test_tone.py [host:port] [--freq HZ] [--seconds S] [--level L] [--answer]` | queues a tone and prints its events: CSMA wait, on air, done |
| `record_audio_port.py [host:port] [--seconds S] [--out FILE] [--float]` | records RX audio to a WAV; reports gaps, TX/busy flags, peak level, `sample_index` continuity |
| `bell103.py send [host:port] "TEXT" [--answer]` | Bell 103 (300 baud FSK) out as a TX_AUDIO clip, followed to `tx_done` |
| `bell103.py receive [host:port] [--seconds S] [--answer] [--no-lease] [--hear-own]` | decodes Bell 103 from RX audio as it streams in, holding a busy lease while it hears a carrier |
| `bell103.py loopback [host:port] "TEXT" [--answer]` | send, then decode it back from RX audio (needs the TX played back: another station, or the test kit's `fake_audio.py --echo`) |
| `port.py` | the shared client: framing, commands, `tx_audio()`, `job_events()` |

Bell 103: originate tones mark 1270 / space 1070 Hz (default), answer
2225 / 2025 Hz (`--answer`); async framing (start bit, 8 data bits LSB
first, stop bit), 300 ms of mark lead-in. The receiver correlates each tone
over one bit at 9600 Hz and detects the carrier against two noise
reference bins 500 Hz outside the pair, so loud flat FM noise doesn't
fool it. It ignores audio flagged as modem73's own TX (`--hear-own` to
keep it) and restarts on a gap.

Two stations, by hand: on B `bell103.py receive :8074 --seconds 60`, on A
`bell103.py send :8074 "CQ CQ DE VK6SME"`. Swap `--answer` on both to use
the other tone pair.

The automated tests (`../test/run_tests.sh`) run all three against a
throwaway modem73; `bell103_lease` shows the busy lease keeping another
client's TX off a Bell transmission in sync-only CSMA (and that without
the lease it keys over it).
