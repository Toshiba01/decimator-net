# Device configuration profiles

The web panel keeps a separate profile draft for each converter while the
page stays open. Status refreshes and switching converters preserve each draft.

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
explicit button. For both MD-HX and MD-LX, Setup can load the bundled observed
defaults profile into the editor; applying it still requires the separate
explicit Apply profile button. The Companion module exposes a read-only
`Load observed defaults profile (JSON)` action for the selected model, which
places that model's profile in the
`observed_defaults_profile_json` variable. Its existing `Apply configuration
profile (JSON)` action is separate; use `%observed_defaults_profile_json%` as
the profile input after reviewing it. The module also exposes an explicit
`Export current configuration profile (JSON)` action, which places the JSON in
the `profile_export_json` variable without writing to the converter. Profiles
are never applied on startup or reconnect.

[`docs/profiles/`](profiles/README.md) includes profiles generated from the
mapped settings read after observed MD-HX and MD-LX Load Defaults operations.
They replay only mapped values; they do not call the native reset or assert
that every device setting is a factory default.

## Current status

Profile export is available in the web panel and Companion; import and apply
are available in the web panel and Companion using the existing per-control setters. Export
omits the UMD text when its stored bytes are outside the verified
printable-ASCII setter range; the profile includes a warning rather than
silently changing that text. Graticule presets are one-shot actions, so the
export stores their current resulting geometry values instead of replaying a
preset action. Raw register snapshots and unknown bytes are never exported.
Factory Load Defaults remains a separate, unavailable action until an
authorized public command source is identified.
