<p align="center"><img src="src/decimator_net/static/squashed-spider.svg" width="240" alt="The decimator-net squashed spider mascot"></p>

# decimator-net

**decimator-net is an unofficial web control panel for Decimator MD-HX V2 and
MD-LX converters.** It connects to the converters over USB, shows their status
in a browser, and lets you change supported settings. It is not made by or
affiliated with Decimator Design.

It also recognises Decimator multiviewers and has experimental controls for
them. As of 2026-12-01 these have been checked only with automated tests, not
on a physical multiviewer. See [multiviewer support](docs/multiview.md).

## How it works

```text
MD-HX / MD-LX ───────────USB──> decimator-net ──HTTP──> Web panel
Multiviewer (experimental) ─┘                  └──────> Companion module
```

Run one decimator-net service on the computer connected to the devices.
The service is the only part that talks to them over USB; the web panel and
Companion module use its HTTP API. The Companion module does not have
multiviewer actions.

## Supported features

- Show connected devices, input lock, and video formats.
- Control mapped MD-HX V2 routing, scaler, aspect, test pattern, audio,
  graticules, and text overlay settings.
- Set the MD-LX output mode.
- Save and apply JSON profiles for supported settings.
- Experimental, not yet verified on hardware: list multiviewers, set their
  window count and layout from a visual picker, and assign inputs to windows.
  Names follow the public manuals' menu order and are not confirmed on a unit.
  A drag-and-resize layout designer saves designs in the browser; sending a
  custom layout to the unit is not supported. Multiviewer input status is not
  shown. See [multiviewer support](docs/multiview.md).

Firmware updates and the MD-HX Load Defaults command are not supported. Some
controls still need hardware validation. See [control coverage](docs/control-coverage.md)
for the current list.

## Run locally

On the computer connected to the converters, install Python 3.10 or later
and the native FTDI library (on Raspberry Pi OS, install `libftdi1-2` and
`python3-venv`). Close Decimator's USB Control Panel so the service can open
the converters.

Extract the decimator-net release bundle and open a terminal in the directory
containing `wheelhouse/`. The bundle includes the tested decimctl build.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --find-links ./wheelhouse decimator-net==0.1.2
decimator-web
```

Open [the web panel](http://127.0.0.1:8765). A connected converter appears in
the device selector with its serial number. If the list is empty, check its
power and USB cable, close other USB control software, and refresh.

To install from source, run the following in the decimator-net checkout with
your virtual environment active:

```sh
python -m pip install 'decimctl @ git+https://github.com/jquyatt/decimctl.git@a3a7949623af918f990a042514429d83ff7d4250' .
```

## Connect Companion from another computer

Keep the default loopback address when Companion runs on the service host.
For remote access, use a private VPN address or a TLS proxy. Plain HTTP
sends the passphrase without encryption.

For the installed Pi system service, follow the [Pi setup and restart steps](docs/pi-zero-design.md#start-the-service-at-boot).
For a manually launched service, stop it with Ctrl-C and run the following
from your activated virtual environment. Choose the host's private address
and a network access passphrase when prompted.

```sh
decimator-net-setup-access --env-file .venv/service.env
decimator-web --env-file .venv/service.env
```

Enter the same **Network access passphrase** in the remote web panel and
Companion connection.

## Project documents

- [Control coverage and known gaps](docs/control-coverage.md)
- [Multiviewer support (experimental)](docs/multiview.md)
- [JSON profile format](docs/config-profile-format.md)
- [Unofficial Companion module](https://github.com/jquyatt/companion-module-decimator-net)

## License

The decimator-net service code is licensed under [Apache License 2.0](LICENSE).
Third-party software and manufacturer reference documents retain their own terms.
