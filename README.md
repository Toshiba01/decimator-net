# decimator-net

**decimator-net is an unofficial web control panel and local service for
Decimator MD-HX V2 and MD-LX converters.** It connects to the converters over
USB, shows their status in a browser, and lets you change mapped settings. The
same service provides an HTTP API for the project's Companion module.

It is not made by or affiliated with Decimator Design.

## How it fits together

```text
MD-HX / MD-LX ──USB──> decimator-net service ──> Web panel
                                             └──> Companion module
```

The service owns USB access and talks to the converters through
[`decimctl`](https://github.com/quentinmit/decimctl). The web panel and
Companion module both use the service; neither talks to the converter over USB
directly. Run one service per computer that has the converters connected.

## What it can do

- Show discovered converters, serial numbers, input lock, and video formats.
- Control the settings currently mapped for the MD-HX V2, including routing,
  scaler, aspect conversion, test pattern, audio, graticules, and text overlay.
- Set the MD-LX output mode.
- Export and apply JSON profiles made from mapped settings.
- Confirm control changes by reading the setting back from the converter.

The project does not update firmware or issue the MD-HX's native Load Defaults
command. Some settings and text characters still need mapping or hardware
validation. See [control coverage](docs/control-coverage.md) for specifics.

## Run it

Use Python 3.10 or later on macOS or Linux. The computer running the service
must have USB access to the converters. Linux also needs the `libftdi` runtime
library.

The service currently needs the project's `decimctl` source checkout with
MD-HX V2 support; the released `decimctl` 0.4 package does not include those
APIs yet. Create a Python environment, install that checkout and this project,
then start the web panel:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e /path/to/decimctl -e .
decimator-web
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). The service finds and
polls connected converters every two seconds. To print a single status snapshot
in the terminal instead, run `decimator-net --once`.

Only one program can use a converter's USB connection at a time. Quit
Decimator's USB Control Panel before starting decimator-net.

## Use Companion on another computer

By default, the service listens only on the computer where it is running. If
Companion is on another computer, bind the service to a private-network address
and set an API token of at least 32 characters:

```sh
export DECIMATOR_NET_API_TOKEN="$(openssl rand -hex 32)"
decimator-web --host 192.168.1.20
```

Use the same token in the Companion connection. Replace the example address
with the service computer's private or VPN address. Keep the connection on a
trusted network or VPN; plain HTTP does not encrypt the token.

## More information

- [Control coverage and known gaps](docs/control-coverage.md)
- [JSON profile format](docs/config-profile-format.md)
- [Raspberry Pi Zero 2 W deployment design](docs/pi-zero-design.md)
- [Project TODOs](docs/todo.md)
- [Unofficial Companion module](https://github.com/jquyatt/companion-module-decimator-net)
