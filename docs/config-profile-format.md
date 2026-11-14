# Device configuration profiles

Profiles are project-owned, portable collections of mapped settings. They do
not represent factory defaults and must never include raw register snapshots or
unknown bytes. Applying a profile uses the same validated, read-back-confirmed
control setters as the web panel and Companion module.

## Format

```json
{
  "format": "decimator-net-profile",
  "version": 1,
  "model": "MD-HX",
  "name": "Mac HDMI scaler",
  "steps": [
    { "control": "/api/hx/hdmi-output-source", "payload": { "source": 2 } },
    { "control": "/api/hx/scaler-source", "payload": { "source": 1 } },
    { "control": "/api/hx/overlay-target", "payload": { "target": 2 } }
  ]
}
```

`model` is `MD-HX` or `MD-LX`; `name` is an optional display label. `steps`
is an ordered list of existing write endpoints and their normal JSON payloads,
omitting `serial`. A partial profile is valid: omitted settings are left as
they are. Applying a profile to a device with a different model must fail
before the first write. The selected serial is supplied separately by the web
panel or Companion connection.

`POST /api/profile/apply` accepts a profile and serial. It rejects unknown
format versions, unknown controls, duplicate controls, model mismatches, and
profiles larger than 128 steps before writing. Values are validated by the
existing setter when their step runs. The operation stops at the first invalid
value, hardware error, or failed readback and returns the completed steps and
failure, so a partial application is visible. Profile application must not
include Load Defaults, firmware update, USB commands, or arbitrary register
writes.

The web panel's Setup page can export the selected device's mapped settings to
a JSON download, accept a profile file or pasted JSON, and apply it with an
explicit button. Companion exposes an explicit `Apply configuration profile
(JSON)` action; it never applies a profile on startup or reconnect.

[`docs/profiles/`](profiles/README.md) includes a profile generated from the
mapped settings read after one observed MD-HX Load Defaults operation. It
replays those mapped values only; it does not call the native reset or assert
that every value is a factory default.

## Current status

Profile export is available in the web panel; import and apply are available
in the web panel and Companion using the existing per-control setters. Export
omits the UMD text when its stored bytes are outside the verified
printable-ASCII setter range; the profile includes a warning rather than
silently changing that text. Graticule presets are one-shot actions, so the
export stores their current resulting geometry values instead of replaying a
preset action. Raw register snapshots and unknown bytes are never exported.
Factory Load Defaults remains a separate, unavailable action until an
authorized public command source is identified.
