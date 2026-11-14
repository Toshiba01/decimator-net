# decimator-net

**decimator-net** is an unofficial USB status and control service for Decimator
MD-HX V2 and MD-LX converters. It provides a local web panel and an HTTP API
used by the project’s Companion module. It is a separate project and is not
affiliated with Decimator Design.

## What it does

- Finds converters over USB and reports their model, serial, input lock, video
  format, and online state.
- Provides web controls for mapped MD-HX routing, scaling, test patterns,
  aspect conversion, audio, meters, graticules, text overlays, and setup
  options, plus MD-LX output mode.
- Reads settings back after control writes to confirm the device accepted them.
- Exports and applies versioned configuration profiles through those same
  mapped controls.
- Exposes status and controls to the unofficial
  [Companion module](https://github.com/jquyatt/companion-module-decimator-net).

Firmware updates and the MD-HX **Load Defaults** command are not implemented.
Some settings and display options still need mapping. See
[control coverage](docs/control-coverage.md) for the current limits and
evidence.

## Run on a Mac or Linux host

Requirements: Python 3.10 or later, USB access to the converter, and a
`decimctl` version with MD-HX V2 support. Linux hosts also need the `libftdi`
runtime library.

With the project and its dependencies installed in a Python environment, start
the service with:

```sh
decimator-web
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). The service polls every
two seconds by default and binds to loopback, so the panel is available only
from the same computer. To print one JSON status snapshot instead of opening the
web server, run `decimator-net --once`.

Only one program can use a converter’s USB interface at a time. Close Decimator
USB Control Panel before starting this service.

## Remote Companion access

Keep the default loopback binding when Companion runs on the same computer.
For a Companion host elsewhere, bind the service to its private or VPN address
and set a strong API token:

```sh
export DECIMATOR_NET_API_TOKEN="$(openssl rand -hex 32)"
decimator-web --host 192.168.1.20
```

Replace the example address with the service host's private or VPN address.

Configure the same token in Companion and enter it in the web panel when
accessing the service remotely. Use a private VPN or TLS proxy: bearer tokens
sent over plain HTTP can be observed on the network. Do not expose the service
directly to the public internet.

## Configuration profiles and project notes

The Setup page can export a converter’s mapped settings to JSON and apply a
matching profile. A profile applies settings in order; if a step fails,
previous successful changes remain applied. See the
[profile format](docs/config-profile-format.md).

The [Pi Zero 2 W deployment design](docs/pi-zero-design.md) describes the
intended small-node setup. The [project TODOs](docs/todo.md) track work that
still needs hardware or platform validation.
