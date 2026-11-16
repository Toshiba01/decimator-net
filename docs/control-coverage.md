# MD-HX and MD-LX control coverage

This matrix tracks the web panel and Companion module against the public
hardware documentation and the controls currently implemented in `decimctl`.
It does not use UCP application internals as an evidence source.

Controls whose write format is not documented publicly remain unmapped. UMD
text is mapped from a front-panel observation and the public `decimctl` read
path; no UCP binary internals are used for this mapping.

| Device menu | Current implementation | Remaining work |
| --- | --- | --- |
| MD-HX Input Status | Reads SDI/HDMI lock and signal format through `decimctl`; the web panel and Companion expose status. Current live HX and LX readings are recorded below. | Check additional input formats and lock transitions with more sources. |
| MD-HX Control | Output source, HDMI output type, scaler source/reference, overlay target, 3G level, Output 1 loop, and No Signal colours have service endpoints and Companion actions. | Exercise the untested choices on hardware and restore the starting values. |
| MD-HX Scaling/TPG | Output format, PSF, horizontal filter, motion detect, flips, TPG enable/pattern, and test audio are exposed. User capture checks confirmed Black and Red TPG output; other options need individual checks. | Verify the remaining menu choices and readbacks on hardware. |
| MD-HX Aspect | All four Aspect menus have labeled web selects, Companion actions, and fresh register readback. The web Aspect page also has an illustrative input-to-output framing diagram driven by the detected input mode, scaler output mode, and selected image-aspect options. UCP calls OUT IMAGE ASPECT code 0 “Fit (Letter/Pillar Box or Anamorphic)”; the web select now uses that wording for the same code. IN/OUT IMAGE share one byte with independent bit masks. | Verify the remaining IN/OUT IMAGE menu choices beyond the first transition; compare the illustration against additional UCP Aspect selections. The other UCP display labels were not read in this pass. |
| MD-HX Audio | All four HDMI and eight SDI output audio-pair assignments are exposed as selects and Companion actions. | Verify additional pair values on hardware. |
| MD-HX Audio Meters | Group enables, style, combination, transparency, scale, ballistics, reference level, thresholds, bar thickness, and margin are exposed. User confirmed the meter appeared with the test tone enabled. | Verify each displayed style and numeric boundary against the manual and output. |
| MD-HX Graticules | Safe Action, Safe Title, Centre Cross, all colors, all eight geometry fields, and all three observed aspect actions have web controls and Companion actions. | Confirm the actions under additional signal/aspect combinations. |
| MD-HX Text Overlays | Input-format banner, UMD enable, up-to-16-character UMD text, palette, and No Signal foreground/background controls are exposed in the web panel and Companion. User confirmed an overlay appeared on capture. A host-USB write/readback confirmed shorter labels are stored in the fixed 16-byte field with trailing spaces. A front-panel test containing a NUL byte was reflected by both the service and Companion; QuickTime showed only the visible prefix. Replacing that NUL with a double quote left all later bytes in place and revealed the suffix in QuickTime and Companion. | Map the full character repertoire and verify shorter text visibly on output. |
| MD-HX Setup | Auto Save, LCD Off Time, and Back to Status Time are exposed. A visible UCP 3.0.6 Load Defaults operation was tested on the HX; its observed effects are recorded below. | The factory-reset trigger is not mapped: `decimctl` has no reset method, and UCP internals/USB command capture are outside the evidence used here. Find a public or otherwise authorized command source before exposing a destructive reset action. Design custom configuration-file apply separately from factory reset. |
| MD-LX | Output mode and status are exposed in the web panel and Companion; all four modes were verified with live readback and capture output under both single-input-loss conditions. | Test simultaneous input loss; routing both HX outputs from its unlocked SDI input did not unlock the LX inputs. Verify recovery after reconnect. |

Genlock is out of scope for the tested MD-HX V2. The official V2 manual's
menu list and Control submenu do not include Genlock, and the public
`CPA_HX_V2_Registers` layout in `decimctl` has no Genlock field. Its
similarly named enum belongs to the separate KPA register layout.

## UMD character observation

On 2026-11-14, the user edited the HX UMD field from its front panel. The
service and Companion both read the resulting 16 bytes as
`30 5f 60 00 20 27 60 2a 2c 35 44 45 53 49 47 4e`. Companion's variable
contained the NUL at byte 4, which appeared blank in its rendered value. With
the HX routed through its scaler and UMD temporarily enabled, QuickTime showed
the Mac desktop and only the visible prefix before the NUL. This is consistent
with NUL terminating the displayed text; it does not establish that NUL is a
printable glyph. The original routes and UMD-off state were restored, while the
user's edited text was preserved.

In a follow-up front-panel check, the user advanced the first character from
`0` to `1`. The stored UMD bytes changed only at offset `0xc0`, from `0x30` to
`0x31`; the other 15 bytes matched the earlier readback. QuickTime showed the
yellow `1` over the Mac desktop, with the existing video route and UMD enable
left intact. This confirms storage and visible rendering for these two digit
choices.

The next one-step change advanced that same character from `1` to `2`. Byte
`0xc0` changed from `0x31` to `0x32`; the remaining 15 text bytes and output
routing stayed the same. QuickTime showed the yellow `2` over the Mac picture.
Companion's live `umd_text`, `umd_text_bytes_hex`, and `umd_text_escaped`
variables updated together. Its raw-byte variable showed
`32 5F 60 00 20 27 60 2A 2C 35 44 45 53 49 47 4E`, and the escaped-text
variable exposed the NUL as `\x00`.

The user then advanced the same first character from `2` to `3`. Only byte
`0xc0` changed, from `0x32` to `0x33`; the remaining bytes and routing stayed
unchanged, and QuickTime showed the yellow `3`. This third digit check confirms
the same mapping but adds no new encoding rule, so the digit sequence is no
longer being checked one step at a time.

The user then advanced the fourth character from NUL to the next visible
character, a double quote. The 16-byte field stayed fixed-length: only offset
`0xc3` changed (`0x00` → `0x22`), while the following bytes remained in place.
QuickTime then showed the double quote and the remaining suffix through
`5DESIGN`. This confirms the NUL had terminated display rendering; it had not
deleted the later characters from storage.

The public MD-HX V2 operating manual (printed p. 17) explains the front-panel
text editor but does not include a character repertoire table. It therefore
cannot fill the remaining glyph-coverage gap; further mapping requires visible
front-panel/output observations or another authorized public reference.

The `decimctl` setter accepts printable ASCII. A direct write/readback of
`[\\]^` matched the requested bytes; this confirms storage only, not each
glyph's appearance. A bullet (`•`) is rejected by the setter before any write,
so its device rendering remains unverified. The web panel and Companion
currently expose printable ASCII input; the full front-panel character set
still needs mapping.

## Companion parity

All 54 writable service endpoints currently have matching controls in the web
UI and Companion module. A source-level comparison found 54 route paths and 54
module references, with no missing or extra paths; that check establishes
path parity, not live behavior for every action. `/api/status` is read-only.
The existing module is running from the local Dev path; its live OUT IMAGE
variable follows the service snapshot. SD IN, SD OUT, both image-aspect
actions, and all eight graticule geometry controls use current service values.

## Hardware availability

After launching the web service with USB access, both converters enumerate
and poll successfully: HX `CLD07151` reports HDMI `3G-A 1920x1080p60` and SDI
`Unlocked`; LX `LXAEG554` reports SDI and HDMI `HD 1920x1080i59.94`. A
sandboxed scan returned an empty list while macOS IORegistry still showed both
serials. The same `decimctl.list_devices()` call outside the sandbox returned
both devices. Companion's module worker processes had no USB handles; the
service was the only process that needed device access.

On 2026-11-14, the user disconnected HDMI/capture hardware and both converters'
USB connections. The live web panel continued listing HX `CLD07151` and LX
`LXAEG554`, marked both Offline, showed `0 of 2 devices online`, and reported
`USB device not found` for the selected HX. Its prior last-seen time remained
visible. This confirms offline retention and reporting during simultaneous USB
removal; reconnect recovery is still pending.

On 2026-11-16, the service discovered both converters over USB and read their
status without a discovery error. Ten status polls spaced two seconds apart
reported both devices online each time. The HX (`CLD07151`, firmware 2.0)
reported SDI Unlocked and HDMI `HD 1280x720p50`; its configured routes were
SDI output from SDI IN, HDMI output from the scaler, HDMI IN as the scaler
source, Source reference, and Scaler/TPG as the overlay target. Its scaler
format was `HD 1920x1080i59.94`. The LX (`LXAEG554`, firmware 1.1) reported
SDI Unlocked and HDMI `HD 1920x1080i59.94`, with output mode `HDMI to HDMI and
SDI`. This verifies current two-device discovery and status decoding, and a
short period of stable polling. It does not verify recovery across a live USB
unplug/replug or a sustained run; those checks remain open.

## Load Defaults observation

On 2026-11-14, with the web service stopped to avoid USB contention, UCP 3.0.6
ARM selected HX `CLD07151` and invoked its visible **Load Defaults** button.
Before the reset, the test changed audio-meter style, combination,
transparency, bar ballistics, and the stored UMD text. After the reset, visible
UCP pages showed the tested values back at Vertical Bars, Bar and Float, 0%
transparency, VU bar ballistics, and `DECIMATOR DESIGN`. Meter groups remained
off. The Control page showed SDI IN for both output sources, SDI IN as the
scaler source with Source reference, and SDI IN as overlay target.

After closing UCP, a host-level read found both converters online. Comparing
the HX's 208-byte raw register snapshot with the pre-test baseline showed four
changed bytes, at offsets `0x31` through `0x34`. The baseline had both outputs
and overlay target routed to Scaler, with HDMI IN as scaler source; the
post-reset values matched the visible SDI-input defaults. The meter and UMD
values already matched their post-reset values in the pre-test baseline, so
their reset writes cannot be isolated by this before/after byte diff. The full
snapshots and decoded settings are preserved in
[`docs/evidence/hx-load-defaults-2026-11-14.json`](evidence/hx-load-defaults-2026-11-14.json).

This experiment maps observable reset effects, not the reset command. No UCP
application internals or USB traffic were inspected. Keep the factory-reset
action unavailable until its trigger has a public/authorized implementation
path. A configuration file can later apply individually mapped settings, but
that is distinct from the device's factory Load Defaults operation.

Before the first front-panel Aspect test, the HX snapshot was
`sdi_to_sdi=0`, `sdi_to_hdmi=0`, `hdmi_to_sdi=0`, and `hdmi_to_hdmi=31`. The
final byte was previously shown as `255`; masking its reserved upper three
bits according to the upstream `decimctl` register comment produces the
5-bit value `31`.

## Public references

- `reference/MD-HX_HARDWARE_MANUAL_FV2.0.pdf` — MD-HX V2 operating manual,
  including Aspect (p. 10), Graticules (pp. 14–16), Text Overlays (pp. 17–18),
  and Setup (p. 19).
- `reference/MD-LX_brochure.pdf` — MD-LX supported conversion modes and
  product specifications. The official MD-LX product page currently links the
  brochure and control-panel download, rather than a separate operating manual.

## Aspect mapping by front-panel observation

All four V2 aspect menus are now mapped to raw register fields:

1. Open the web panel's Aspect page and record its four raw codes. The status
   API also carries the current `raw_registers_hex` snapshot for byte-level
   comparisons when a menu change does not affect a named field.
2. Use the MD-HX front panel to advance exactly one value in one Aspect menu
   listed on manual page 10.
3. Wait for the status poll and record which route-specific code or raw byte
   changes.
4. Record which raw code or raw byte changes and restore the original
   front-panel value.
5. Add the corresponding masked web and Companion writes after the bit field is
   identified and verify with fresh readback.

### Observed mapping

- Advancing SD IN ASPECT once changed only `sdi_to_sdi` from `0` to `1`;
  `sdi_to_hdmi`, `hdmi_to_sdi`, and `hdmi_to_hdmi` stayed `0`, `0`, and `31`.
  This maps SD IN ASPECT to `DUC_S2S_Aspect` for this test. The manual lists
  the choices in order as 4:3, 14:9, 16:9. The service then wrote 14:9 and
  read back code `1`, and restored the original 4:3 with readback code `0`.
  The other three aspect bytes stayed unchanged throughout.
- Advancing SD OUT ASPECT from 4:3 to 14:9 changed only `sdi_to_hdmi` from `0`
  to `1`; `sdi_to_sdi` stayed at `0`. The manual lists 4:3, 14:9, and 16:9 in
  that order. This maps SD OUT ASPECT to `DUC_S2H_Aspect`. The service wrote
  code `0` and read it back; the four codes returned to `0`, `0`, `0`, and `31`.
- Advancing IN IMAGE ASPECT from `Input` to `4:3 (1.333)` changed only
  `hdmi_to_sdi` from `0` to `1`; SD IN stayed at `0`. This maps IN IMAGE
  ASPECT to `DUC_H2S_Aspect`. The manual lists 28 choices in menu order. The
  service setter uses that list. It restored code `0` (`Input`) with fresh
  readback; SD IN, SD OUT, and HDMI to HDMI codes remained `0`, `0`, and `31`.
- Advancing OUT IMAGE ASPECT from `AN or LB or PB` to `AN or CC` changed raw
  byte `0x25` from `0x00` to `0x20`; the low five IN IMAGE bits stayed `0` and
  the four low-five-bit aspect codes were unchanged. Returning to the first
  choice restored byte `0x25` to `0x00`. OUT IMAGE occupies the upper three
  bits of `DUC_H2S_Aspect`; its six documented values follow menu order. The
  new service setter then wrote code `1` and verified `0x20` while preserving
  IN IMAGE code `0`, then restored code `0` and verified `0x00`.

### Graticule mapping

The manual lists three action selections (Anamorphic, 16:9 LB on 4:3, and
4:3 PB on 16:9) and eight geometry values: SA Horz Start/End, SA Vert Start/End,
and ST Horz Start/End, ST Vert Start/End. All eight geometry fields have been
changed in isolated front-panel observations and their original values were
restored through the web service. Anamorphic was tested from both alternate
presets and restored all eight bounds to the observed defaults.

- An initial Anamorphic selection on the already-default geometry changed no
  bytes. In a controlled follow-up, the user selected it after 4:3 PB on 16:9;
  the four altered vertical bounds returned to default. After selecting
  Anamorphic following 16:9 LB on 4:3, the four altered horizontal bounds also
  returned to default. The final defaults are SA 5/95% and ST 10/90%. Bytes
  `0x24..0x26`, colors, and enable bits did not change. Safe Action was returned
  Off and all original bounds were verified.
- Pressing ENTER on 16:9 LB on 4:3 with Safe Action enabled changed four
  horizontal bounds: byte `0x51` (`5.0%` → `17.5%`), `0x53` (`95.0%` → `82.5%`),
  `0x56` (`10.0%` → `22.5%`), and `0x58` (`90.0%` → `77.5%`). Vertical bounds,
  aspect bytes, and colors did not change. The user saw a visible change. The
  service restored all four original horizontal values and Safe Action Off,
  with fresh readback. The new `decimctl` method and service endpoint then
  applied those same four values, verified them against fresh hardware reads,
  and restored the original geometry again.

- Pressing ENTER on 4:3 PB on 16:9 with Safe Action enabled changed four
  vertical bounds: byte `0x52` (SA Vert Start, `5.0%` → `17.5%`), `0x54`
  (SA Vert End, `95.0%` → `82.5%`), `0x57` (ST Vert Start, `10.0%` → `22.5%`),
  and `0x59` (ST Vert End, `90.0%` → `77.5%`). Horizontal bounds, colors, and
  aspect bytes did not change. After capturing the preset, the web service
  restored all four original vertical values and Safe Action Off, with fresh
  readback. The mapped `decimctl` setter, service endpoint, web button, and
  Companion action apply these four values and verify them after writing.

- Turning Graticules → Safe Action from Off to On changed only bit 0 at byte
  `0x50`, from `0x2e` to `0x2f`. The setter masks that bit and preserves the
  remaining byte. The manual lists Off/On. The service wrote Off and verified
  the original `0x2e` value.
- Turning Graticules → Safe Title from Off to On changed only bit 0 at byte
  `0x55`, from `0x2e` to `0x2f`; neighboring graticule bytes and the Safe
  Action byte were unchanged. A transient change at input-status byte `0x11`
  returned to baseline on the next poll. The masked Safe Title setter writes
  Off and verifies the original `0x2e` value.
- Turning Graticules → Centre Cross from Off to On changed only bit 0 at byte
  `0x5a`, from `0x2e` to `0x2f`; the Safe Action and Safe Title bytes remained
  `0x2e`. A transient input-status change at byte `0x11` returned to baseline.
  The masked Centre Cross setter writes Off and verifies the original `0x2e`.
- Advancing Graticules → SA Color from White (Transparent 25%) to Black
  (Transparent 0%) changed byte `0x50` from `0x2e` to `0x30`; Safe Action's
  enable bit 0 remained Off. Bits 1–5 advanced from encoded code 23 to 24,
  matching menu indices 16→17 with an observed code base of 7. The service
  restores menu index 16 and verifies the code.
- Advancing Graticules → ST Color from White (Transparent 25%) to Black
  (Transparent 0%) changed byte `0x55` from `0x2e` to `0x30`. Safe Title's
  enable bit 0 stayed Off. Bits 1–5 advanced from code 23 to 24, using the same
  menu code base 7 as SA Color; the service restores menu index 16 and verifies.
- Advancing Graticules → CC Color from White (Transparent 25%) to Black
  (Transparent 0%) changed byte `0x5a` from `0x2e` to `0x30`. Centre Cross's
  enable bit 0 stayed Off. This matches the same bits 1–5 code transition,
  23→24; the service restores menu index 16 and verifies.
- Advancing Graticules → Outside SA Color from None to Black (Transparent
  50%) changed byte `0x5b` from `0x00` to `0x08`. The color is encoded in bits
  3–7 as the menu index; the setter preserves bits 0–2 and restores None.
- Advancing Graticules → SA Vert Start once changed byte `0x52` from `0x0a` to
  `0x0b`, matching 5.0% → 5.5%. This establishes 0.5% units for this field.
  The web and Companion setters accept 0–100% in 0.5% steps. The service
  restored 5.0% and verified fresh readback `0x0a`.
- Advancing Graticules → SA Horz Start once changed byte `0x51` from `0x0a` to
  `0x0b`, matching 5.0% → 5.5%. The web and Companion setters accept 0–100%
  in 0.5% steps. The service restored 5.0% and verified fresh readback `0x0a`.
- Advancing Graticules → SA Horz End once changed byte `0x53` from `0xbe` to
  `0xbf`, matching 95.0% → 95.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 95.0% and verified fresh readback
  `0xbe`.
- Advancing Graticules → SA Vert End once changed byte `0x54` from `0xbe` to
  `0xbf`, matching 95.0% → 95.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 95.0% and verified fresh readback
  `0xbe`.
- Advancing Graticules → ST Horz Start once changed byte `0x56` from `0x14` to
  `0x15`, matching 10.0% → 10.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 10.0% and verified fresh readback
  `0x14`.
- Advancing Graticules → ST Horz End once changed byte `0x58` from `0xb4` to
  `0xb5`, matching 90.0% → 90.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 90.0% and verified fresh readback
  `0xb4`.
- Advancing Graticules → ST Vert Start once changed byte `0x57` from `0x14` to
  `0x15`, matching 10.0% → 10.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 10.0% and verified fresh readback
  `0x14`.
- Advancing Graticules → ST Vert End once changed byte `0x59` from `0xb4` to
  `0xb5`, matching 90.0% → 90.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 90.0% and verified fresh readback
  `0xb4`.

### MD-LX output mode verification

With the HX feeding both LX inputs and the LX HDMI output feeding the Mac
capture chain, each mode write returned a fresh matching mode label and the
capture preview continued to show the Mac image:

- `Auto Select`
- `SDI to HDMI / HDMI to SDI`
- `SDI to HDMI and SDI`
- `HDMI to HDMI and SDI`

The original `HDMI to HDMI and SDI` mode was restored and read back. Both inputs
were then confirmed locked again at the LX (HDMI `HD 1920x1080i59.94`), with
the service online and USB discovery clear.

### MD-LX behavior with SDI unlocked

With a valid Mac HDMI signal feeding the LX and no signal on its SDI input, the
capture chain showed:

- `Auto Select`: HDMI picture remained visible.
- `SDI to HDMI / HDMI to SDI`: HDMI capture went black.
- `SDI to HDMI and SDI`: HDMI capture went black.
- `HDMI to HDMI and SDI`: HDMI picture recovered after a brief black interval.

The original `HDMI to HDMI and SDI` mode was restored. The HX SDI output was
returned to its scaler source; after relock, the LX reported both HDMI and SDI
inputs locked. This records observed output behavior, not a guarantee about
every device firmware revision or lock-transition timing.

### MD-LX behavior with HDMI unlocked

With the HX SDI output continuing to feed a locked LX SDI input, the HX HDMI
output was temporarily routed from its unlocked SDI input. The LX then reported
SDI locked and HDMI `Unlocked`. QuickTime capture showed:

- `Auto Select`: Mac picture remained visible.
- `SDI to HDMI / HDMI to SDI`: Mac picture remained visible.
- `SDI to HDMI and SDI`: Mac picture remained visible.
- `HDMI to HDMI and SDI`: capture went black.

The HX HDMI output was restored to Scaler/TPG while the LX remained in its
original `HDMI to HDMI and SDI` mode. The LX HDMI input relocked at
`HD 1920x1080i59.94`; capture returned to the Mac picture after a brief black
interval. The HX route, LX mode, and both locked LX inputs are confirmed
restored.
