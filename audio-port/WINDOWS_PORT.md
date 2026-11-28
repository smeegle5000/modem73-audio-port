# Porting the audio port to Windows (MODEM73-WIN)

Notes for building the audio port into MODEM73-WIN 2.5.0, for station B.
Written 2026-11-28, from the working Linux branch `audio-port` (commit
`cb26c36`). Port it only once Linux has passed on the radios, so any fixes
from bench testing go in first.

## Where things are

| Path (from `modem73-fork/`) | What |
|---|---|
| `modem73-audio-port/` | This repo, the Linux audio port. Branch `audio-port`. |
| `win/modem73-win-2.5.0/` | Stock MODEM73-WIN 2.5.0, the starting point. Not a git checkout. Read its `CLAUDE.md` first: build, Winsock, PDCurses, `%APPDATA%`, restart. |
| `../modem73-win-master/modem73-win-master/` | What station B runs today, with our *old* audio port (`audio_port.hh` already in Winsock). Use it as a Winsock example only. Don't edit it. |
| `reference/old_audio_port/audio_port.win-master.hh` | A copy of that old Winsock audio port. |

## Suggested setup

1. Put the Windows tree under git before changing it: copy
   `win/modem73-win-2.5.0/` to a new folder, for example
   `modem73-fork/modem73-win-audio-port/`. Make the first commit stock
   2.5.0, untouched. Ask the user where it should live and whether it gets
   its own GitHub repo. Nothing has been decided yet.
2. Build stock first, so you know the toolchain works.
   **This machine has no mingw:** `x86_64-w64-mingw32-g++` isn't on
   PATH and wine isn't installed. On Fedora that's
   `sudo dnf install mingw64-gcc-c++ wine`. Check with the user before
   installing; or build natively in MSYS2 on station B
   (`make CXX=g++ CC=gcc`).
3. Copy `audio-port/` across whole (the `.hh` files, the docs, `test/`,
   `examples/`).
4. Apply the hooks (next section), then make the Winsock changes in
   `audio-port/audio_port.hh`.
5. Commit the same way as Linux: one commit per feature, or one "hooks"
   commit plus one "Winsock" commit. Every hook line in modem73's own files
   is marked `// modem73-audio-port`.

## The hooks: what applies as-is

I dry-ran the Linux hooks patch on a copy of the stock Windows tree:

    cd modem73-audio-port
    git diff v2.5.0 -- ':!audio-port' > hooks.patch
    cd <copy of win tree> && patch -p1 --dry-run < hooks.patch

All hunks apply, some with line offsets, except these three. Fix them by
hand:

| File | Hunk | Why it fails | What to do |
|---|---|---|---|
| `Makefile` | `HDRS += $(wildcard audio-port/*.hh)` | Windows `HDRS` is a different line (has `serial_ptt.hh cm108_ptt.hh`) and sits after the Hamlib block | Add the same line just after Windows' `HDRS = ...` line. |
| `kiss_tnc.cc` | `help_text()` in `print_help` | The last line says `%APPDATA%\\modem73\\settings`, not `~/.config/...` | Put `<< audio_port::help_text()  // modem73-audio-port` just before the `"\nSettings are saved to %APPDATA%..."` line (about line 464). |
| `kiss_tnc_impl.hh` | The members `tx_hooks`, `rx_frame_hook`, `friend class audio_port::Harness` | **Windows has no `rx_tap` and no `external_ptt` member.** The hunk's context lines are missing. | See below: add `rx_tap` too. |

### The extra Windows hook: `rx_tap`

Upstream Linux 2.5.0 already has an unused `rx_tap` member, plus a call in
the RX loop. The harness uses it, so on Linux it needed no hook. The
Windows tree has neither, so add both, marked as hooks:

- In `class KISSTNC`, right after
  `std::function<void(const RxFrameInfo&)> rx_frame_callback;` (about
  line 218), add:

      std::function<void(const float* samples, int n)> rx_tap;  // modem73-audio-port
      audio_port::TxHooks tx_hooks;  // modem73-audio-port
      std::function<void(const std::vector<uint8_t>&, const RxFrameInfo&)> rx_frame_hook;  // modem73-audio-port
      friend class audio_port::Harness;  // modem73-audio-port

- In the RX loop, right after `int n = audio_->read(buffer.data(), buffer.size());`
  and `if (n > 0) {` (about line 1725), add:

      if (rx_tap) rx_tap(buffer.data(), n);  // modem73-audio-port

  Put it first in the block, before `tx_blanking_active_` is read, the same
  as on Linux. The harness reads `is_transmitting()` itself for the TX flag.

Don't add `external_ptt`. The harness doesn't use it.

### Hooks that applied but need a look

- **`kiss_tnc_impl.hh`, `transmit()` raw branch:** it applied with fuzz 1.
  Read the result and check that the `else if (raw)` branch sits just
  before the encode block, and that the `transmit()` call in the burst
  loop passes `cur.job_tag.raw.get()`. The `begin`/`end` hooks sit on
  either side of that call.
- **`tnc_ui.hh`:** all 10 hunks applied, with offsets up to 73 lines.
  Check by eye that:
  - the `FIELD_AUDIO_PORT_*` ids come after `FIELD_RESTART`;
  - `config_field_row` rows 10–11 match what `draw_audio_port_section`
    draws under the NETWORK tab's Restart.

  On PDCurses, **never OR `A_DIM` with a `COLOR_PAIR`** (the Windows tree
  maps `A_DIM` to pair 7). Check `draw_audio_port_section` for this. It
  draws the same way the other NETWORK rows do, so it's probably fine.
- **`tnc_ui_state.hh`:** it applied. The settings file is under
  `%APPDATA%\modem73\settings`, and the keys (`audio_port_enabled`,
  `audio_port`, `audio_bind_address`) are the same.
- **`kiss_tnc.cc` `take_setting`:** it applied to the headless settings
  parser (`apply_settings_file`).
- **`miniaudio_audio.hh`:** it applied. `write()` is at line 168 in both
  trees. The `g_tx_abort` check flushes the ring buffer and returns 0.
  Check that the Windows backends (wasapi, dsound, winmm) handle a short
  write the way ALSA/Pulse do: PTT off, then the tail. Do this on the
  bench with `tx_stop`.
- **Restart:** Windows restarts with `CreateProcess`, and the parent
  *keeps running* until the child exits. `audio_port_server` is a local
  inside main's `try` block, so its destructor closes the listening socket
  before the relaunch. Keep it in that scope, or the child can't bind
  8074. The `CreateProcess` call passes `bInheritHandles=FALSE`, so sockets
  don't leak into the child. Test the restart from the TUI with the port
  on.

## Winsock changes, all in `audio-port/audio_port.hh`

This is the only harness file with OS calls. `jobs.hh`, `hooks.hh`,
`options.hh` and `start.hh` are plain C++, so they should build unchanged.

Do it with a small `#ifdef _WIN32` shim at the top of `audio_port.hh`.
Avoid a second copy of the file, so later fixes go into both platforms.
Each POSIX call it uses, and its Windows replacement:

| Linux (now) | Windows |
|---|---|
| `<arpa/inet.h> <netinet/in.h> <netinet/tcp.h> <poll.h> <sys/socket.h> <unistd.h> <fcntl.h>` | `<winsock2.h> <ws2tcpip.h>`. `kiss_tnc_impl.hh` already pulls them in and `#undef`s `IN`/`OUT`. Include `../kiss_tnc_impl.hh` first, as now. |
| `int` fds, `-1` | `SOCKET`, `INVALID_SOCKET`. Add a `using sock_t = ...` and keep `conns_` keyed by it. |
| `socket(..., SOCK_STREAM \| SOCK_CLOEXEC, 0)` | `socket(AF_INET, SOCK_STREAM, 0)`. There's no CLOEXEC; handles aren't inherited because restart passes `FALSE`. |
| `SO_REUSEADDR` | `SO_EXCLUSIVEADDRUSE`, as `control_port.hh` does. On Windows, REUSEADDR lets two processes share the port. |
| `setsockopt(..., &one, ...)` | Needs `(const char*)&one`. |
| `pipe2(wake_, O_CLOEXEC \| O_NONBLOCK)` + `write(wake_[1])` to wake `poll` | Winsock can't `poll` a pipe. Use a loopback UDP socket pair: bind one to 127.0.0.1:0, `connect` the other to it, send 1 byte to wake, and drain it on POLLIN. Or drop the wake and lower the `poll` timeout (it's 500 ms now). That adds up to that much latency to events, so use the socket pair. |
| `fcntl(fd, F_SETFL, O_NONBLOCK)` | `u_long one = 1; ioctlsocket(fd, FIONBIO, &one);` |
| `accept4(..., SOCK_CLOEXEC \| SOCK_NONBLOCK)` | `accept()`, then set FIONBIO. |
| `::send(..., MSG_NOSIGNAL \| MSG_DONTWAIT)` | `::send(fd, (const char*)p, (int)n, 0)` on a non-blocking socket. Windows has no SIGPIPE. |
| `::recv(..., MSG_DONTWAIT)` | `::recv(fd, (char*)buf, sizeof buf, 0)`. |
| `errno == EAGAIN / EWOULDBLOCK / EINTR` | `WSAGetLastError() == WSAEWOULDBLOCK` (no EINTR). |
| `poll(pfds, n, 500)`, `pollfd`, `POLLIN/POLLOUT` | `WSAPoll(pfds, n, 500)`, `WSAPOLLFD`. Same flags. Watch for `POLLHUP`/`POLLERR` in `revents`; WSAPoll reports a closed peer that way. |
| `::close(fd)` | `closesocket(fd)` |
| `ssize_t` | `int` |
| `strerror(errno)` in the bind-failure message | `WSAGetLastError()` number. |
| `inet_pton` / `inet_ntop` | Available in ws2tcpip.h on Vista and later. Fine with mingw. |

`WSAStartup` already runs at the top of `main()`, before
`audio_port::start`.

`SO_SNDBUF` 256 KB and `TCP_NODELAY` work the same on Windows. The
slow-client logic doesn't depend on how the OS handles the send buffer:
about 1 s of audio backlog, then skip with the gap flag; messages up to
8 MB, then disconnect.

## Testing the Windows build

- **On Linux under wine**, if the user OKs installing it:
  `run_tests.sh` starts `$top/modem73` with `-d tcp:` and `--ptt none`.
  So change that one line to `wine "$top/modem73.exe"` (or add an env var
  for it), and the whole suite runs against the Windows build with no
  sound card. `fake_audio.py` and `port_client.py` are plain Python and
  only use TCP. This is the quickest way to catch Winsock mistakes.
- **On station B:** copy `modem73.exe` across by hand (`BACKGROUND.md`).
  Use a test config with PTT none and spare ports first, then the real
  bench. Station B's Python can run `examples/*.py` against
  `127.0.0.1:<port>` directly.
- **Things worth checking on Windows in particular:**
  - the wake socket: events arrive at once, not up to 500 ms late. The
    `tx_*` event timestamps in `port_client.py`'s `tx_audio` test show it.
  - a client that disconnects mid-audio (WSAPoll HUP handling);
  - `tx_stop` during TX on wasapi;
  - restart with the port on;
  - the TUI section under PDCurses;
  - the port refusing to bind while another modem73 has it
    (`SO_EXCLUSIVEADDRUSE`).

## Afterwards

- Add a "Windows" section to `UPSTREAM.md` covering the extra `rx_tap`
  hook. The Windows tree's own parity process (a 3-way merge per file
  against upstream) carries the hooks along with everything else.
- Update `modem73-fork/CLAUDE.md` Status.
