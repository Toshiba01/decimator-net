# Multiviewer support (experimental)

**Status on 2026-12-01: not verified on hardware.** This support has been
checked only with automated fake-device tests and a browser preview against
fixture data. It has not been run against a physical multiviewer from this
codebase, and no hardware model has been confirmed. Treat every control as
experimental until the checklist at the end of this page has been completed
on a real unit.

## What is supported

- Multiviewers are listed in the status snapshot and the web panel.
- Three settings can be read and written: the number of windows
  (`NumWindows`), the layout (`MVLayout`), and the input source of each window
  (`VS1` to `VS16`).
- The web panel shows a multiviewer with three tabs: Status, Multiview, and
  Setup. The Multiview tab has a layout picker with a drawing of each layout,
  a drawing of the selected layout on which inputs are assigned to windows,
  and a drag-and-resize layout designer.
- Profiles can be exported and applied for a multiviewer with those controls.
  There is no built-in defaults profile.

Not supported:

- **Sending a custom layout to the unit.** The designer saves designs in the
  browser only. See [Custom layouts](#custom-layouts).
- Multiviewer input status. It is not mapped and is not shown.
- Every other setting in the VFA register layout, including multiview format
  and reference, audio source, UMD text and tally, and borders.
- The [Companion module](https://github.com/jquyatt/companion-module-decimator-net)
  is a separate repository; it has not been updated and has no multiview
  actions.

## How devices are recognised

A device is treated as a multiviewer when `decimctl` maps its serial-number
prefix to its VFA device family. `decimctl` describes that register layout
(`VFA_Registers`) as "VFA devices (DMON-QUAD, etc.)". The model shown is
whatever the USB description string reports; model names are not hardcoded.

Each device in the status snapshot has a `family` field: `converter` for MD-HX
and MD-LX, and `multiviewer` for these devices.

## Controls

All three settings are read and written through `decimctl`'s public VFA
register layout.

| Setting | Register | Mask in `decimctl` | Accepted values | Endpoint |
| --- | --- | --- | --- | --- |
| `NumWindows` | `0x35` | `0x0f` | code 0–15 | `POST /api/mv/num-windows` |
| `MVLayout` | `0x36` | `0x1f` | code 0–31 | `POST /api/mv/layout` |
| `VS1`–`VS16` | `0x38`–`0x3f`, two windows per byte | `0x0f` each | window 1 to the variant's window count, code 0–15 | `POST /api/mv/window-source` |

The first two take a JSON body with the device serial and an integer `code`.
The window source also takes a 1-based `window`. Each returns the fresh device
status:

```sh
curl -X POST http://127.0.0.1:8765/api/mv/layout \
  -H 'Content-Type: application/json' \
  -d '{"serial": "YOUR-SERIAL", "code": 2}'

curl -X POST http://127.0.0.1:8765/api/mv/window-source \
  -H 'Content-Type: application/json' \
  -d '{"serial": "YOUR-SERIAL", "window": 2, "code": 0}'
```

If a network access passphrase is configured, the request needs the same
credential as every other API call.

## Write verification

Like every other write in this project, each request:

1. validates that the values are within the ranges above;
2. confirms that the opened USB device has the selected serial and the model
   reported at discovery, and that the register signature is as expected;
3. preserves the bits outside the field, including the neighbouring window
   that shares a byte with a window source;
4. re-reads the device and fails if the value was not retained.

## What the codes mean

The register layout in `decimctl` documents only the field masks. The names
shown in the web panel come from the menu order in Decimator's public manuals
and have not been confirmed on a unit:

- **Number of windows.** The manuals give 1 to N windows. The panel assumes
  code = count − 1.
- **Layout.** The manuals list 32 layouts for each window count and output
  format: 1 `100%`, 2 `100% with Border`, 3 `90%`, 4 `90% with Border`,
  5 `100% with Gap`, 6 `100% with Border + Gap`, 7 `90% with Gap`,
  8 `90% with Border + Gap`, 9–30 `Custom`, 31 `Top to Bottom`,
  32 `Left to Right`. The panel assumes code = menu number − 1. The status
  snapshot carries the names as `mv_layout_options`.
- **Window source.** The manuals list Input 1 to N for each window, with
  window k defaulting to input k. The panel assumes code = input − 1.

If any of these offsets is wrong on a real unit, the labels will be off by
one while the writes and readback stay correct. The accepted ranges come from
the masks alone; which codes a given model accepts is not known.

`decimctl` records a window count for each device variant, for example 4 for
the DMON-QUAD variant. The service reports it as `max_windows`, uses it to
limit which window a source can be set for, and the panel uses it to limit
the choices offered. It does not limit the `NumWindows` code.

The drawings in the layout picker are schematic. The default arrangement for
each window count is transcribed from the diagram in the DMON-16S USB Control
Panel manual; border, gap and 90% variants are drawn from their names.

## Custom layouts

The manuals describe layouts 9 to 30 as custom: each window has an X, Y,
width, height and border, edited in Decimator's USB Control Panel and written
into the unit's memory. Windows 2 and above may not overlap each other;
window 1 may sit behind the others for picture-in-picture.

This project cannot read or write that layout memory. `decimctl` reads and
writes only the 512-byte register space, which has no named window geometry
fields, and no public source consulted so far describes the command the
control panel uses. The project does not use the control panel's internals.

So the designer in the web panel:

- saves designs in the browser's local storage and can export and import them
  as JSON;
- applies the same rules as the manual (frame bounds, no overlap for windows
  2 and above);
- has a **Send to device** button that is always disabled.

Until a write method is established, a design can be entered by hand in the
USB Control Panel's Layouts tab. The layout picker cannot show what a custom
slot contains on the unit, because that cannot be read.

## Evidence and origin

The sources are:

- the open-source `decimctl` register layout;
- Decimator's public manuals: the
  [DMON-QUAD hardware manual](https://decimator.com/specs/DMON-QUAD_HARDWARE_MANUAL_FV1.0.pdf),
  the [DMON-16S hardware manual](https://decimator.com/specs/DMON-16S_HARDWARE_MANUAL_FV1.3.pdf),
  and the [DMON-16S USB Control Panel manual](https://decimator.com/specs/DMON-16S_UCP_2.0.7_FV1.3_MANUAL.pdf);
- an earlier small standalone tool by the repository owner, "Decimator
  Connect", which set `NumWindows` and `MVLayout` over the same FTDI protocol
  but wrote the whole byte without checking the model or reading the value
  back.

As with the rest of the project, the vendor control application's internals
are not used. See [control coverage](control-coverage.md) for the evidence
policy.

## Hardware verification checklist

None of these items has been done. Record the model, serial prefix, firmware
version, and date with each result.

- [ ] The device appears in the status snapshot and web panel with the
  correct model and `family` of `multiviewer`. MD-HX and MD-LX devices on the
  same host still report `converter`.
- [ ] `max_windows` matches the tested model.
- [ ] The window count, layout and window sources read back match the unit's
  current front-panel settings, and follow a change made from the front panel.
  This settles whether each code is the menu number minus one.
- [ ] Each value written produces the expected visible change on the multiview
  output and is retained on a fresh read. Restore the starting values
  afterwards.
- [ ] Setting one window's source leaves the window that shares its register
  byte unchanged.
- [ ] Bits outside each mask in registers `0x35` and `0x36` are unchanged
  after a write, and no other register changes.
- [ ] Record what the model does with codes inside the mask that it does not
  use, and whether the readback check reports a value that was not retained.
- [ ] Compare the layout picker's drawings with the real output for each
  window count and preset.
- [ ] Export a profile, change the settings, apply the profile, and confirm
  the original values return.
- [ ] Confirm the service, with Decimator's USB Control Panel closed, can open
  the multiviewer alongside any connected converters.
- [ ] Towards custom layouts: save the `raw_registers_hex` value from the
  status snapshot under two different layouts and window counts and compare
  them. Whether any window geometry is visible in the unnamed register bytes
  (`0x70`–`0xff`) is not known; this read-only comparison would show it.
