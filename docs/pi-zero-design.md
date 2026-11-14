# Raspberry Pi Zero class deployment design

## Target

Use a Raspberry Pi Zero 2 W as the first deployment target. It has a 1 GHz
quad-core Cortex-A53 and 512 MB RAM, which provides room for the Python USB
service while staying in the Zero form factor. Keep the service free of a GUI,
database, and runtime front-end build. Treat original single-core Zero W
compatibility as a later measured constraint, not an assumption.

## Process layout

```text
MD-HX + MD-LX
     │ USB through powered OTG hub
     ▼
decimctl / pylibftdi ── single-owner USB access
     │
     ▼
decimator-net Python service ── static web UI + local HTTP API
     ▲
     │ authenticated LAN / private VPN
Companion host running the decimator-net module
```

- Run one `decimator-net` process on the Pi. Its existing polling thread reads
  both converters serially, and its USB lock serializes reads and writes.
- Keep Companion on the existing Companion host. The module already uses the
  HTTP API, so it does not need USB libraries or Node.js on the Pi.
- Package the static HTML, CSS, and JavaScript with the Python distribution.
  Do not add a database; current status is an in-memory snapshot.
- Start the service with `systemd`, restart it after failures, and send logs to
  journald. The poll interval remains configurable; begin at two seconds.

## USB and power

The Zero exposes one USB 2.0 OTG data port. Connect both converters through a
powered USB hub and a micro-USB OTG adapter; power the Pi and hub independently
so the converters do not depend on the Pi's USB power budget. Use each device's
USB serial as its stable identity. On Linux, install the `libftdi` runtime
library required by `pylibftdi` and add a narrowly scoped udev rule for the
Decimator VID/PID so the service account can open the devices without running
as root. Confirm how the host's `ftdi_sio` driver interacts with these units
before finalizing the rule.

## Network boundary

The service binds to loopback by default. Keep that default for local use. A
non-loopback bind requires `DECIMATOR_NET_API_TOKEN` with at least 32
characters; generate one with `openssl rand -hex 32` and provide it through a
root-readable systemd environment file. Do not put the token in a command-line
argument. The service checks a bearer token on every `/api/` read and write;
the static panel remains available so the operator can enter the token. The
panel keeps it in the current browser tab session, and the Companion module
stores it in Companion's secret store.

Use the service only on a trusted network path. Plain HTTP bearer tokens can
be observed by anyone who can sniff the connection, so connect over a private
VPN such as Tailscale or put the service behind a TLS proxy. Do not expose the
HTTP port directly to the public internet. Authenticated cross-origin API
requests are allowed for a remote Companion host; requests still need the
secret bearer token.

## Packaging and resource limits

- Install from pinned Python packages in a virtual environment; remove the
  development `PYTHONPATH` checkout from deployment instructions.
- Keep `pylibftdi` and the system `libftdi` ABI as the main native dependency;
  use the Python standard library for HTTP, JSON, threading, and static files.
- Avoid per-poll disk writes. Retain transient status in memory and let
  journald handle service logs.
- Measure resident memory, cold-start time, USB reconnect time, and API latency
  with both converters attached. Run an overnight soak before claiming support.
- Build and document the Pi image from a clean 64-bit Raspberry Pi OS Lite
  installation on a Zero 2 W. Test original Zero W only if it remains a goal.

## Validation gates

1. Install the released `decimctl` and service packages on a clean Pi image.
2. Verify both serials enumerate, read, and recover after USB disconnect/replug.
3. Confirm only one process owns the USB devices and writes still read back.
4. Exercise the web panel locally and Companion remotely over the authenticated
   private-network path, including wrong-token and missing-token rejection.
5. Measure memory, poll drift, endpoint latency, and behavior under repeated
   network and USB interruptions.

No Pi hardware validation has been performed yet. The design is based on the
current source structure: `decimctl` uses `pylibftdi`, the web service uses
Python's standard-library HTTP server and threads, and Companion communicates
through the service API.
