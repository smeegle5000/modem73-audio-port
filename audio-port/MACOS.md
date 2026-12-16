# modem73 (with audio port) on macOS

Test builds, two downloads:

- `modem73_<version>_macos-arm64.tar.gz`: Apple Silicon (M1 and later)
- `modem73_<version>_macos-x86_64.tar.gz`: Intel

Built by `.github/workflows/macos.yml`, each on a Mac of that kind, with
Hamlib and CM108 PTT included (their libraries are in `libs/`: keep that
folder next to `modem73`). Not signed by Apple. The minimum macOS version
is in the release notes (it follows the Homebrew libraries bundled).

## First run

1. Double-click the tarball (or `tar xzf` it), then in Terminal, in the
   `modem73` folder:

       xattr -dr com.apple.quarantine .
       ./modem73 --list-audio

   (Without the `xattr` line macOS says the program "cannot be opened"
   or "is damaged": that's Gatekeeper, because the build isn't signed.)

2. The first time modem73 opens the input device, macOS asks whether
   Terminal may use the microphone. Allow it. If you said no:
   System Settings > Privacy & Security > Microphone > Terminal.

3. Run it with the radio's sound card, e.g.

       ./modem73 --input-device "USB Audio CODEC" --output-device "USB Audio CODEC"

   (names as `--list-audio` printed them). Headless: add `-h`.

## PTT

- **CM108** (USB sound-card interfaces with a PTT pin):
  `./modem73 --list-cm108`, then `--ptt cm108`.
- **Hamlib**: `--ptt hamlib --hamlib-model N --hamlib-device /dev/cu.usbserial-XXXX`.
- **rigctl**: run `rigctld` yourself, then `--ptt rigctl`.
- **Serial (DTR/RTS)**: `--ptt com --com-port /dev/cu.usbserial-XXXX`
  (`ls /dev/cu.*` lists them; use `cu.`, not `tty.`).
- **VOX** or **none**.

## Ports

KISS 8001, control 8073, audio port 8074 (all localhost), same as Linux.
The example scripts in `examples/` need Python 3 (`python3`, which macOS
offers to install the first time you run it).

## What's been tested

Each build runs the audio-port test suite (fake audio over TCP) on a
macOS runner of its own kind. Real CoreAudio devices, PTT and on-air
use: only what testers report. Send problems (with the terminal output)
to whoever sent you this build.
