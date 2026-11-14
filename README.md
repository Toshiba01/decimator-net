# decimator-net

This project now includes a local web panel modeled on Decimator USB Control Panel.
It uses the same USB collector as the command-line status feed. The web view
shows live Status pages for MD-HX and MD-LX, their known Control settings, and
HX scaler, aspect, audio-pair, graticule, and setup values. HX V2 HDMI and SDI
audio-pair assignments are editable using the public `decimctl` register
setter and immediate readback. SD IN, SD OUT, IN IMAGE, and OUT IMAGE Aspect controls are
mapped from front-panel observations and use fresh register readback. The Control,
Scaling/TPG, Audio Meters, Text Overlays, and Setup pages include the mapped
editable controls below. MD-LX Output, HX output routing and type,
scaler source/reference/format, 3G-SDI level, Output 1 Loop, 1080i/PSF,
horizontal and vertical flip, TPG, test audio, overlay routing, input-format
status and palette, UMD enable, 16-character UMD text and palette, No Signal colours, Auto Save, LCD Off Time, and the
HX Audio Meters page are writable. Each uses a `decimctl` method with fresh register readback. Routing,
scaler, overlay, TPG, and flip writes have been exercised on CLD07151 with the
LX or capture card observing the signal where applicable; temporary values
were restored. Audio Meter Group 1 and its Scaler/TPG overlay path were checked
on the live HX; after reboot, the user reported the meter appeared to respond
through the HX → LX → ATEM chain. The other meter settings use mapped values and
fresh readback but have not each been visually evaluated. Safe Action and Safe
Title, Centre Cross, all graticule colors, all eight geometry bounds, and the
observed 16:9 LB on 4:3 and 4:3 PB on 16:9 aspect actions are editable. The
All three graticule aspect actions are mapped. Anamorphic restores the observed
default bounds. After the user changed the front-panel label from
`DECIMATOR DESIGN` to `EECIMATOR DESIGN`, a full read located its 16 ASCII
characters at `0xc0..0xcf`. The web and Companion controls now write that
fixed-width field and verify fresh readback. A front-panel test replaced the
fourth character's NUL with a double quote: the raw bytes after that position
were unchanged, and both QuickTime and Companion showed the remaining suffix.
This confirms that NUL stops overlay rendering without deleting later stored
characters. The complete character repertoire and shorter-label visual
behavior still need testing.

With the current HX → LX → ATEM capture chain, HDMI Output Source was changed
from Scaler/TPG to HDMI IN: the LX changed from 1080i59.94 to 3G-A 1080p60.
Restoring Scaler/TPG returned the LX to 1080i59.94 after a brief unlock. The HX
SMPTE HD Bars TPG pattern appeared on the capture feed and TPG Off restored the
Mac picture. A 1 kHz HDMI test tone produced green activity on the ATEM CAM2
stereo and master meters; tone Off was confirmed by readback. HDMI Output Type
was changed to YCbCr 4:2:2 with two channels while the LX stayed locked and the
capture picture remained visible, then restored to RGB 4:4:4 with two channels.

All four MD-LX output modes were also checked while only one input was locked.
With SDI absent, Auto Select and HDMI-to-both retained the HDMI picture; the
SDI-to-HDMI modes produced black. With HDMI absent, Auto Select and both
SDI-sourced modes retained the picture, while HDMI-to-both produced black.
After each case, the HX route, LX mode, both LX input locks, and capture picture
were restored.

The 3G-SDI A/B write was checked live at 1080p60: the LX SDI input reported
3G-A, then 3G-B. The prior Level A setting and 2048x1080p23.98 scaler format
were restored. The 1080i/PSF write retained both values, but the LX reported
the same 1080i59.94 label for each because this setting controls how 1080i
input is interpreted, not the output format. The prior PSF and scaler-format
settings were restored. The user later changed the scaler format to
1080i59.94; that is the current user-selected setting.

Output 1 Loop Enable was toggled off and back on through the panel's
serialized USB API. Both writes passed HX register readback. The LX is
connected to HX Output 2, so it cannot observe Output 1's loop behavior;
its SDI input remained locked during this test. The original On setting was
restored.

HDMI Output Type was changed from HDMI RGB 4:4:4 with two audio channels to
HDMI YCbCr 4:2:2 with two channels, then restored. Both writes passed HX
readback and the LX HDMI input stayed locked at 1080i59.94. The capture card
was still showing its no-signal fallback bars, so the picture and color
encoding were not independently verified.

Scaler Reference was changed from Source to Free Run and back through the
serialized USB API. Both HX reads retained the setting and the LX SDI input
stayed locked at 1080i59.94. This confirms register retention and continuity
with a live source; the free-run behavior without input remains untested.

Horizontal Filter (register `0x2a`, low three bits) and Motion Detect Level
(register `0x27`, low ten bits of the 16-bit value) are now editable with fresh
readback. High Filter was selected and restored to Auto. Motion Detect Level
was tested at 0 and 1023 during a moving HDMI clip, then restored to 32. All
writes passed readback and the input stayed locked. The capture showed changing
frames, but the sampled frames did not establish a clear threshold-specific
picture difference.

The Test Pattern Generator page shows the selected pattern name from the
MD-HX V2 manual's 58-entry menu using the low six bits of register `0x81`.
TPG enable and pattern selection now have fresh readback checks. Pattern code
21 displayed Black and code 22 displayed solid red on the capture card;
disabling TPG returned the Mac picture after each check. Other pattern names
follow the manual's menu order and have not been checked individually on
video. The SDI and HDMI test-audio selections are writable with readback;
audible output still needs an audio monitor.
Setup exposes Auto Save and LCD Off Time. Auto Save was toggled Off and back
On; LCD Off Time was changed to 30 minutes and restored to NEVER. Each
selection passed an immediate fresh register readback. The HX HDMI input and
LX HDMI output formats stayed locked throughout. UCP's embedded form confirms
the eight LCD timer labels; the `0x2f` Auto Save bit and `0x35` LCD timer field
match the live HX register layout.

Scaler Horizontal Flip (`0x2d` bit 0) and Vertical Flip (`0x2d` bit 1) are now
editable. Each was enabled independently: the capture showed a left-right
mirror for Horizontal Flip and an upside-down image for Vertical Flip. Both
were restored Off with fresh register readback, and the original picture
returned.

Text Overlays exposes Input Format Status (`0x40` low two bits), UMD enable
(`0x45` bit 0), foreground colour (`0x46` low five bits), and background colour
(`0x47` low five bits). Input-format foreground (`0x41`) and background
(`0x42`) palette controls are also exposed. Writes use fresh register readback.
Input Format Status
was set to Show Always: the capture showed the input/output format banner while
the HX HDMI input remained 3G-A 1080p60 and the scaler output remained 1080i59.94.
The original Show for 20 seconds setting and SDI Input overlay target were
restored. With the banner forced visible on the scaler, changing the input-format
foreground/background codes from 23/8 to 21/17 visibly changed its rendering.
Codes 23/8, Show for 20 seconds, and SDI Input were restored and the capture
returned to the clean Mac picture. The manual's 25-choice palette is listed in zero-based
register order. UMD foreground code 21 appeared pink over the stored White
(Transparent 50%) background. With foreground held at code 22, background code
17 (Black, Transparent 0%) visibly changed the rendering from the code 8
(White, Transparent 50%) baseline. Foreground code 22, background code 8, UMD
Off, and SDI Input target were restored. A full read after the front-panel
change located the 16-character label at `0xc0..0xcf`. The service then wrote
`DECIMATOR DESIGN` through the new setter and verified the restored text with a
fresh readback; UMD remained Off.

Run the web panel with the development `decimctl` checkout:

```sh
PYTHONPATH=/Users/jquyatt/Documents/Codex/decimctl:/Users/jquyatt/decimator-net/src \
  /Users/jquyatt/decimctl-test/bin/python -m decimator_net.web
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/) on the same Mac. The
server binds to loopback by default and polls USB every two seconds. For UI
development without devices, pass `--fixture tests/fixtures/status.json` from
this project directory. The fixture is a recorded example and does not update.

For a remote Companion host, bind to a trusted interface and configure a strong
API token. The server refuses non-loopback binds without a token of at least 32
characters. Use a private VPN or TLS proxy because the bearer token travels over
plain HTTP otherwise:

```sh
export DECIMATOR_NET_API_TOKEN="$(openssl rand -hex 32)"
decimator-web --host 0.0.0.0
```

The web panel asks for the token and keeps it only in the current browser tab
session. Configure the same token in Companion's secret field. API reads and
writes require `Authorization: Bearer …`; the static panel can still load
without a token. Do not expose this HTTP service directly to the public
internet.

On macOS, a Codex-sandboxed process can see an empty libusb device list even
while IORegistry shows the converters. If this happens, run `decimctl list`
outside the sandbox; when that sees both serials, restart the web service with
USB access. The Companion module talks to the HTTP service and does not need
direct USB access.

The HX V2 decoder previously conflicted with UCP because a 5-bit field used
an 8-bit ctypes storage type and shifted later registers by one byte. The
corrected 16-bit storage type now aligns routing, HDMI output type, loop, and
flip values with UCP. HDMI route and scaler output format writes were verified
against the LX input, including restoration of the original settings.

Step 1 is a timestamped USB status collector for MD-HX and MD-LX. The web
panel exposes 54 writable control endpoints, each with a matching Companion
action and immediate readback. It has no firmware-update command. Opening a
USB device still runs `decimctl`'s FTDI setup and reset sequence.

## Install and run

On the Mac with your working `decimctl-test` environment:

```sh
source /Users/jquyatt/decimctl-test/bin/activate
python -m pip install -e /Users/jquyatt/decimator-net
decimator-net --once
decimator-net --interval 2
```

Each line is a JSON snapshot. `Ctrl-C` stops polling. Both converters may be attached at once; each is addressed by USB serial. Input 1 is SDI and Input 2 is HDMI on these models. A lost device remains in later snapshots with `online: false` and its last successful observation. The CLD serial mapping for the MD-HX V2 is applied at runtime because `decimctl` 0.4 omits it.

When the local development checkout of `decimctl` is on `PYTHONPATH`, the
collector consumes its `status_snapshot` library API and reuses the same
register read for the detailed lock and raw fields. The compatibility path
keeps the released `decimctl` 0.4 package usable until the upstream changes
are published.

An input can be locked while its format is `null` with `decode: "unknown_format"`. That means `decimctl` could not name the format; it does not mean no signal. The accompanying `raw` fields preserve the decoded register bits for investigation and a later upstream fix.

The polling interval defaults to 2 seconds. This is a starting point for live stability testing; a 1-second target can be evaluated after observing both devices over time. Avoid opening Decimator USB Control Panel simultaneously, because it may contend for the same USB interface.

The [control coverage notes](docs/control-coverage.md) track evidence from public manuals, `decimctl`, and observed device behavior.

## Source documents

- [MD-HX V2 operating manual](docs/reference/MD-HX_HARDWARE_MANUAL_FV2.0.pdf): explicitly covers CLD, CLE and CLF serials, including this unit's CLD prefix. [Official source](https://decimator.com/specs/MD-HX_HARDWARE_MANUAL_FV2.0.pdf).
- [MD-LX brochure](docs/reference/MD-LX_brochure.pdf): the official MD-LX product page links this brochure and does not link a separate operating manual. [Official source](https://decimator.com/brochures/MD-LX_brochure.pdf).

Project tasks are tracked in [docs/todo.md](docs/todo.md).

The Setup page exports the selected converter's mapped settings and accepts
version 1 `decimator-net-profile` JSON files for application through the
existing read-back-verified setters. A profile must declare a matching model.
If a step fails, later steps stop and the response reports which earlier steps
already completed. Profile import/apply is also available as an explicit
Companion action. See
[the profile format](docs/config-profile-format.md).

These documents describe device functions and the front-panel/UCP vocabulary. They do not document the USB register protocol; `decimctl` and observed device output supply that evidence. On MD-LX, unused MD-HX register fields appear as `255` and should not be exposed as valid settings.

## Scope and next validation

The collector reports model, serial, firmware version, register header version, lock state, and current format for SDI and HDMI inputs. For MD-HX V2, it also reports configured output sources and scaler settings. For MD-LX, the local development `decimctl` checkout reports its output mode; released `decimctl` 0.4 leaves this value `null`. The service and `decimator-net` Companion module expose the current 54 writable control endpoints. Remaining coverage is tracked in `docs/control-coverage.md`.

To exercise the local upstream fix without changing the installed package, prefix the collector command with `PYTHONPATH=/Users/jquyatt/Documents/Codex/decimctl`. For example:

```sh
PYTHONPATH=/Users/jquyatt/Documents/Codex/decimctl decimator-net --once
```

On 2026-10-29, an earlier host-side run saw both units at once: MD-HX `CLD07151` with header version 1.0 and MD-LX `LXAEG554` with header version 1.1. Both reported SDI unlocked and HDMI locked to `3G-A 1920x1080p60`. Four consecutive 2-second polls kept both online. A later UCP inspection showed HX firmware 2.0 and LX firmware 1.1, and a fresh `decimctl` read of the HX also returned header version 2.0. The change from the earlier HX 1.0 observation has not been explained; the header currently agrees with UCP. UCP showed SDI unlocked and HDMI `3G-A 1920x1080p60` on both units. Disconnect/reconnect and input-format transitions remain to be tested.

A later snapshot on the same day reported the HX HDMI input as locked with an unmapped format (`standard=0`, `format=32`), while the LX still decoded `3G-A 1920x1080p60` (`standard=3`, `format=32`). The user confirmed the HX front panel still reads the same `1080p60` signal. Three further raw reads found the HX input-status bytes at offsets `0x10..0x13` as `00 00/08 20 1c`, with `0x1c` stable. The LX's corresponding status byte was `0x07`. The released `decimctl` 0.4 package does not decode this V2 status-byte pattern. The local development checkout now does: its live HX and LX reads both report `3G-A 1920x1080p60`, matching UCP. Its HX output-format code `13` also reports `HD 1920x1080i59.94`, matching UCP's Scaling/TPG page.
