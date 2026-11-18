# Raspberry Pi deployment design

## Target

Use a Raspberry Pi 4 Model B with 1 GB RAM as the supported baseline. The
service is headless, uses the Python standard library for HTTP and polling, and
has no database or runtime front-end build. Current runtime measurements were
made on a 4 GB Pi 4 Model B; its service process used about 28–29 MiB RSS while
polling both converters. The 1 GB configuration has not had a separate
memory-pressure run, but is the project's agreed base hardware. Pi Zero
compatibility is optional future work, not a release requirement.

## Process layout

```text
MD-HX + MD-LX
     │ USB through hub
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
  journald. The package default poll interval is two seconds. On the active Pi,
  both the device poll and browser snapshot refresh are set to 250 ms; this
  produced a 0.95-second median device snapshot interval during a live test.

## USB and power

Connect both converters through a USB hub; a powered hub is recommended so
they do not depend on the Pi's USB power budget. Use each device's USB serial
as its stable identity. On Linux, install the `libftdi` runtime library
required by `pylibftdi`. The supplied udev rule grants the service group
access to USB devices with vendor ID `215f` and product ID `6000`. Both
converters have been read on Linux as vendor-specific devices with no
`ftdi_sio` kernel driver attached.

## Network boundary

The service binds to loopback by default. Keep that default for local use. Run
`decimator-net-setup-access` to choose a listen address and set a network access
passphrase. The wizard asks for the passphrase twice and stores it in a
mode-0600 environment file; the service reads it at startup without putting it
in a command-line argument. It is base64-encoded in that file; encoding is not
encryption. The passphrase is user-chosen, with no minimum length or complexity
rule, and must use printable ASCII for HTTP header compatibility. Its strength
is the user's choice. The service checks it on every `/api/` read and write;
the static panel remains available so the operator can enter it. The panel
keeps it in the current browser tab session, and the Companion module stores
it in Companion's secret store.

Use the service only on a trusted network path. The passphrase is sent as an
HTTP bearer credential and HTTP does not encrypt it or API traffic. Use a
private VPN such as Tailscale or put the service behind a TLS proxy. Do not
expose the HTTP port directly to the public internet. Authenticated
cross-origin API requests are allowed for a remote Companion host; requests
still need the passphrase.

## Packaging and resource limits

- Install from pinned Python packages in a virtual environment; remove the
  development `PYTHONPATH` checkout from deployment instructions.
- Keep `pylibftdi` and the system `libftdi` ABI as the main native dependency;
  use the Python standard library for HTTP, JSON, threading, and static files.
- Avoid per-poll disk writes. Retain transient status in memory and let
  journald handle service logs.
- For deployment confidence, measure resident memory, cold-start time, USB
  reconnect time, and API latency with both converters attached. An overnight
  soak is optional follow-up, not a release gate.
- Build and document the Pi image from a clean 64-bit Raspberry Pi OS Lite
  installation on a Pi 4 Model B. Pi Zero testing is out of release scope.

## Validation gates

### Start the service at boot

The [systemd unit](../deploy/decimator-net.service) expects the service and
compatible `decimctl` to be installed in `/opt/decimator-net/venv`. Extract the release
bundle on the Pi. It contains the installer and a wheelhouse with the service,
the matching decimctl build, and the Python USB dependency. Stop any existing
user-owned service before starting the system service so only one process owns USB.
From the extracted directory, run:

```sh
sudo apt-get install python3-venv libftdi1-2
sudo ./deploy/install.sh ./wheelhouse
```

The installer creates the dedicated service account and virtual environment,
installs the USB rule and systemd unit, then enables and starts the service.
Reconnect the converters if their USB permissions do not update after the udev
rule is installed.

For remote Companion access, run
`sudo /opt/decimator-net/venv/bin/decimator-net-setup-access`. The wizard asks
for the listen address and a confirmed passphrase, then writes a mode-0600
`/etc/decimator-net/service.env`. There is no passphrase length or complexity
rule. Choose the Pi's Tailnet IP for direct private access, or keep loopback
and use a local tunnel or TLS proxy. Restart the service after setup with
`sudo systemctl restart decimator-net.service`.

### Checks on the Pi

1. Run `deploy/install.sh` from a clean Pi OS Lite image using a wheelhouse
   containing the chosen service and `decimctl` versions and all dependencies.
2. Verify both serials enumerate, read, and recover after USB disconnect/replug.
3. Confirm only one process owns the USB devices and writes still read back.
4. Exercise the web panel locally and Companion remotely over the authenticated
   private-network path, including wrong-token and missing-token rejection.
5. Measure memory, poll drift, endpoint latency, and behavior under repeated
   network and USB interruptions.

### Pi 4B smoke check (2026-11-17)

A Raspberry Pi 4 Model B Rev 1.2 running Debian 13 arm64 (Python 3.13.5,
approximately 3.7 GiB RAM) was reached over SSH without a monitor. Both
converters enumerated through a USB 2 hub as `215f:6000` vendor-specific USB
devices with no kernel driver attached. Their USB nodes initially had mode
`0644` and owner `root:root`; a temporary `plugdev` group/mode adjustment was
needed for libusb access.

The offline `decimator-net` 0.1.0, `decimctl` 0.4, and `pylibftdi` 0.24.2
wheels installed successfully into a temporary user-owned virtual environment.
`decimctl list` found MD-HX `CLD07151` and MD-LX `LXAEG554`. Read-only status
calls succeeded for both: HX firmware 2.0 with HDMI locked at
`3G-A 1920x1080p60`, and LX firmware 1.1 with HDMI locked at
`HD 1920x1080i59.94`. A Pi-hosted service write enabled HX Red 100% TPG
(pattern 22); fresh readback confirmed it and the LX HDMI input stayed locked.
TPG was then disabled and pattern 0 restored, with a final matching readback.
No settings were left changed.

The packaged web service then ran as the SSH user, bound to loopback on port
8765. Via an SSH tunnel, `/api/status` returned both devices online with no
discovery error for 10 consecutive polls over 18 seconds, and the web page
returned HTTP 200. A further 20 status requests all returned HTTP 200 with
both devices online and no discovery errors; median endpoint time was 11.16
ms, p95 21.81 ms, and maximum 42.28 ms. The service process used 27,524 KiB
resident memory (259,756 KiB peak virtual memory at the sample). This verifies
ARM64 wheel installation, Linux libusb discovery/read access, and basic
web-service operation on a Pi 4B.

Both existing Companion module 0.1.45 connections were temporarily pointed at
the Mac's `http://127.0.0.1:18765` SSH tunnel to the Pi service. The MD-HX and
MD-LX variable pages both reported `online=yes`, confirming Companion status
polling through the Pi-hosted service. No Companion control action was
triggered during this check. Restore the connections to the Mac service URL
when returning the USB connections to the Mac, or keep the tunnel active while
the Pi service is in use.

This was a smoke check on a 4 GB Pi 4 Model B. It does not directly measure
memory pressure on the 1 GB baseline. The systemd unit, persistent udev rule,
service account, boot startup, authenticated Tailnet access, Companion
connection to the Pi, USB reset recovery, control writes, and resource usage
have since been checked on the Pi 4B development setup. The temporary
user-owned environment and service are separate from the documented
`/opt/decimator-net` system installation.

On 2026-11-17, the current `decimctl` and `decimator-net` checkouts were copied
to temporary directories and their unit suites ran in the Pi's existing Python
environment: 39 `decimctl` tests and 29 `decimator-net` tests passed. They use
fake devices and local test servers; they did not send commands to the attached
converters. A read-only check afterward confirmed the service stayed active and
both converters remained online with no discovery error.

### Tailnet subnet-route check (2026-11-17)

After the Mac moved off the local network and onto Tailnet, SSH to the Pi's
subnet-routed address `192.168.42.168` succeeded. A read-only status request
from the Pi returned both converters online with no discovery error. The
service is listening only on `127.0.0.1:8765` (`ss` readback), so the same
service is not directly reachable at `192.168.42.168:8765`; an SSH local
forward was reopened at Mac `127.0.0.1:18765` to preserve that loopback-only
binding. Both Companion 0.1.45 connections reported OK through the tunnel;
their variable pages showed HX firmware 2.0 and LX firmware 1.1. The TBS
encoder at `192.168.42.125` also returned a frame from its SRT listener on
port 9000. The VLC reader was stopped after capture. No converter settings
were changed during this connection check.

### Pi 4B persistent development service (2026-11-17)

The two converter nodes initially had mode `0644` and owner `root:root`, which
prevented the SSH user's libusb client from opening them. A persistent udev
rule was installed for USB ID `215f:6000`, assigning mode `0660` and group
`plugdev`; the `jquyatt` account is already a member of that group. Both nodes
read back as `root:plugdev`, and `decimctl list` found HX `CLD07151` and LX
`LXAEG554`.

The Pi's existing user-owned virtual environment now runs `decimator-web`
under a systemd user unit at
`~/.config/systemd/user/decimator-net.service`. The unit is enabled and
active, and `loginctl` reports lingering enabled for `jquyatt`, so the user
manager starts it at boot and keeps it running after logout. This is a
development deployment under `/home/jquyatt`, not the dedicated
`decimator-net` system account and `/opt/decimator-net` installation described
above. `decimctl` is used inside the web service for USB access; it is not a
second long-running process.

The updated `decimator-net` wheel is installed in the Pi virtual environment.
The user unit reads the optional `~/.config/decimator-net/service.env` file,
which `decimator-net-setup-access` creates. No passphrase or remote bind has
been configured yet, so the service remains on loopback for now.

Read-only API checks over SSH and through Mac `127.0.0.1:18765` reported both
converters online at `HD 1920x1080i59.94`, with no discovery or device errors.
The panel returned HTTP 200 through the tunnel. The service remains bound to
Pi loopback. A macOS LaunchAgent at
`~/Library/LaunchAgents/net.jquyatt.decimator-net-pi-tunnel.plist` now starts
the SSH forward at user login and keeps it running; `launchctl` reported the
agent running, and the forwarded API returned both converters online. The
Mac has not been logged out or rebooted to verify automatic recovery.

Companion's development loader log reported `decimator-net@0.1.46` at the
configured development path, and Companion's module manager has since
successfully installed package `0.1.46`. Both existing connection records were
then upgraded in place from `0.1.45` to `0.1.46`, preserving their instance
IDs, labels, serials, API URL, poll interval, and enabled state. After the
upgrade, the HX `CLD07151` and LX `LXAEG554` cards remained healthy; each
variable page reported `online=yes` and the expected firmware (HX 2.0, LX 1.1).
No converter-setting action was triggered during package installation or
version migration.

Before the cold-boot check below, on 2026-11-17 at 15:28 CST, the user service
was restarted over SSH without sudo; it returned
`active`, and `loginctl` still reported `Linger=yes`. A subsequent read through
the persistent Mac tunnel returned no discovery error and both converters
online at `HD 1920x1080i59.94`, with no device errors. This confirms service
restart recovery and USB rediscovery before the separate cold-boot check below.

The user rebooted the Pi at 15:32 CST on 2026-11-17. SSH confirmed the new boot
time (`2026-11-17 15:32:11`), `Linger=yes`, and the user service enabled and
active with an execution start time of 15:32:09. The first post-boot API check
through the Mac tunnel returned both HX `CLD07151` and LX `LXAEG554` online at
`HD 1920x1080i59.94`, with no discovery or device errors. This verifies cold
startup and USB rediscovery on the Pi 4B development setup.

After a later user-reported reboot, a fresh status read through the existing
Mac forward at 15:48 CST on 2026-11-17 returned no discovery error and both
converters online. The HX and LX both reported SDI and HDMI locked at
`HD 1920x1080i59.94`; neither device had an error. The direct SSH probe for
this check was rejected by the Pi's public-key authentication, so its boot
timestamp was not independently confirmed in this pass.

The project-specific SSH key restored access on 2026-11-17. At 16:18 CST, the
Pi reported boot time `2026-11-17 15:32:11`, the user service enabled and
active, and `Linger=yes`. The service had restarted at 16:16:36 after package
installation. A fresh API status read showed HX `CLD07151` and LX `LXAEG554`
online with no discovery or device errors; both HDMI and SDI inputs were
locked at `HD 1920x1080i59.94`. The Mac SSH tunnel was active and returned the
same status. Together with the 15:32 post-boot start time recorded above, this
confirms cold startup and USB rediscovery on the Pi 4B setup.

The observed-defaults profile feature exposed a packaging gap: the Pi's
previous wheel returned HTTP 404 for `/md-hx-observed-defaults.json`. The
updated `decimator-net` 0.1.0 pure-Python wheel was built with the bundled JSON
asset and installed into the Pi development virtual environment. After
restarting the user service, the asset returned HTTP 200 with model MD-HX and
77 steps. The Companion 0.1.47 read-only profile-load action fetched it and
populated `observed_defaults_profile_result` with
`Loaded 77 mapped settings for CLD07151; no converter settings were changed`.
No converter settings changed during deployment or verification.

At 16:44 CST on 2026-11-17, after the user reported rebooting the Pi, SSH
confirmed the boot time remained `2026-11-17 15:32:11`, `Linger=yes`, and the
`decimator-net` user service enabled and active. Ten read-only `/api/status`
samples over 20 seconds reported both HX `CLD07151` and LX `LXAEG554` online,
with no discovery or per-device errors; both HDMI and SDI inputs remained
locked at `HD 1920x1080i59.94` in every sample. This is a fresh stability check
on the existing Pi 4B boot, not another reboot. Pi Zero 2 W validation is
outside the agreed release target.

At 17:00 CST, a further 20 read-only status requests over 40 seconds again
reported both converters online with no discovery or per-device errors. The
HX and LX HDMI and SDI inputs stayed locked at `HD 1920x1080i59.94` in every
sample. This adds a short sustained-poll check on the Pi 4B; physical USB
unplug/replug recovery remains optional follow-up. Pi Zero 2 W validation is
out of scope. The user-journal query returned `No journal files were found`, so
this check relies on live API status rather than historical service log entries.

At 17:02 CST, the same Pi 4B `decimator-web` process used 28,316 KiB RSS and
267,640 KiB virtual memory after 46 minutes of uptime. Twenty loopback
`/api/status` requests measured 2.60 ms median, 2.83 ms p95, and 45.36 ms
maximum; both converters were online and the API reported no discovery error.
This is another Pi 4B resource sample; the 1 GB baseline has not had a separate
memory-pressure run.

At 17:06 CST on 2026-11-17, after the user-reported reboot, SSH again
confirmed the `decimator-net` user service enabled and active. A live status
read reported HX `CLD07151` and LX `LXAEG554` online with no discovery or device
errors; HDMI and SDI inputs on both units were locked at
`HD 1920x1080i59.94`. A fresh HX profile export contained 77 ordered steps
with no warnings and matched the saved pre-reset backup exactly. It still
differed from the provisional observed-defaults profile in five steps: HDMI
output source, scaler source, overlay target, UMD enable, and UMD text. No
settings were changed. This is the before-state for the next manual UCP Load
Defaults audit; the profile should be replaced only after exporting and
reviewing the post-reset configuration.

At 17:20 CST, a fresh SSH check confirmed the user service remained enabled
and active and both converters were online with SDI and HDMI locked at
`HD 1920x1080i59.94`. The Pi has no Tailscale interface or `tailscale` command;
its Tailnet reachability is through the subnet router at `192.168.42.168`.
The service is still bound to `127.0.0.1:8765`, so Companion and the web panel
still need the SSH tunnel. The access wizard can bind specifically to the Pi's
Ethernet address after a user-chosen passphrase is entered, but that address
also accepts traffic from the local Ethernet network; use only on a trusted
network path. No converter settings were changed.

At 20:00 CST on 2026-11-17, the user chose to install Tailscale directly on
the Pi so the service can bind to its private Tailnet address instead of the
subnet-routed Ethernet address. The current Debian 13 host has no `tailscale`
command or Tailscale interface. The SSH key session can read the Pi but cannot
run sudo without the user's password, so the official Debian Trixie install
commands must be run from the user's terminal before Tailnet sign-in and
service binding can continue.

At 20:10 CST, SSH confirmed the Tailscale node is now joined as
`decimator-net-dev` at `100.92.216.70`, and direct SSH to that address succeeded
using the Pi's previously trusted host key. `tailscaled` is active and enabled.
The user then ran the setup wizard as `jquyatt`, chose a passphrase locally,
and restarted the service. A fresh SSH check found the unit active, the
mode-0600 `~/.config/decimator-net/service.env` present, and the listener at
`100.92.216.70:8765` only. A direct request from the Mac without credentials
returned HTTP 401. The direct web panel at `http://100.92.216.70:8765/` loads
and prompts for the passphrase. At 20:16 CST, the panel accepted the user's
re-entered passphrase, showed two available devices, and reported HX
`CLD07151` inputs locked at `HD 1920x1080i59.94`. This confirms authenticated
browser access over Tailnet. Companion 0.1.47 still returned HTTP 401 even
after the correct passphrase was configured. The module read `secret-text` from
ordinary config, but Companion supplies that field in the separate secrets
object. Version 0.1.48 now reads the credential from that object. Both the
MD-HX and MD-LX Companion connections report online over Tailnet.

At 17:28 CST, `/usr/bin/usbreset` reset the LX (`001/003`) and HX (`001/004`)
USB devices individually. Both reset commands returned `ok`. Twelve
consecutive one-second reads of `/api/status` after the HX reset reported no
discovery error, with both converters online and no per-device errors. This
result also came back through the Mac's existing `127.0.0.1:18765` SSH
tunnel. This confirms recovery after a USB device reset on the Pi 4B; it does
not yet prove recovery from physically unplugging and reconnecting a converter.

At 17:35 CST, after the Pi reboot and USB reset checks, a fresh SSH read again
reported the service enabled and active with `Linger=yes`. `/api/status`
reported both converters online, with both HDMI and SDI inputs locked at
`HD 1920x1080i59.94`; the web panel showed two available devices. The running
service process used 28,340 KiB RSS after about 81 minutes. Companion's
Connections page showed both enabled `decimator-net` 0.1.47 instances (MD-HX
and MD-LX) in `OK` state. This supports the Pi 4B boot and USB-reset checks
and provides a resource sample. Pi Zero 2 W validation is outside the agreed
release target.

At 17:49 CST, the Pi's installed `decimctl` 0.4 package was compared with the
locally built wheel. Its `protocol.py` already matched, but `__init__.py` was
missing the documented `LLD` → `CPA_HX_V2` serial-prefix entry. The wheel was
installed in the Pi's existing development virtual environment and the user
service restarted. The remote import now confirms that mapping, and SHA-256
hashes of both installed package modules match the wheel exactly. After the
restart, the API again reported both converters online with no discovery error
and both HDMI/SDI inputs locked at `HD 1920x1080i59.94`; Companion showed both
enabled 0.1.47 connections in `OK` state. No converter settings changed.

At 17:51 CST, 30 read-only `/api/status` requests at two-second intervals
after the package update all reported both converters online, both HDMI and
SDI inputs locked, and no discovery or device errors. Across the 58-second
window, median API latency was 5.40 ms and maximum latency was 45.52 ms. This
is a post-update Pi 4B stability check; an overnight soak is optional
follow-up.

At 18:04 CST, the Pi 4B user service was still active with zero systemd
restarts after about 15 minutes. The `decimator-web` process used 28,048 KiB
resident memory and 267,648 KiB virtual memory; cumulative CPU time was 48.3
seconds, about 5.3% of one core over that process lifetime. Both converters
were online with both inputs locked in the adjacent status check. This gives
another Pi 4B sizing sample under the current polling activity; it does not
measure the agreed 1 GB configuration directly.

At 18:06 CST, Companion 5.1.3 showed both enabled `decimator-net` 0.1.47
connections in `OK` state. Their variable pages reported `online=yes` for
HX `CLD07151` and LX `LXAEG554`. The temporary variable search filters were
cleared afterward; no Companion actions or converter settings were changed.
